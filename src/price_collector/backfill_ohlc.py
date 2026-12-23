"""Fetch recent 1m OHLCV candles and backfill [-35m, +65m] news windows from Kraken public REST API.

Matches the verified Kraken source (no API key needed):
1) Pulls latest 720 closed 1m candles (~12h) via public/OHLC for continuous Dashboard charts.
2) With --news-windows: pulls exact historical Kraken trades via public/Trades covering
   [t0 - 35m, t0 + 65m] around every scored news article (30m pre + 60m post + 5m baseline buffer)
   so both Event Study [-30m, +60m] CAR curves and paired 15m Volume Ratio have full coverage.
3) Writes before/after coverage audit to docs/evidence/backfill_coverage_before_after.md.

Run from the repo root:
    .venv\\Scripts\\python src/price_collector/backfill_ohlc.py --news-windows
"""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "sqlite_writer"))
sys.path.insert(0, str(ROOT / "src"))
import writer
from analytics.alignment import align_event_metrics, load_candle_index_from_conn

PAIRS = [
    ("BTC", "BTC/USD"),
    ("ETH", "ETH/USD"),
    ("SOL", "SOL/USD"),
    ("XRP", "XRP/USD"),
    ("HYPE", "HYPE/USD"),
]
PAIR_BY_SYM = dict(PAIRS)

# Window around each news published_at: 30m pre + 5m buffer = 35m before; 60m post + 5m buffer = 65m after
PRE_BUFFER_MIN = 35
POST_BUFFER_MIN = 65


def _clean_dec(val):
    d = Decimal(str(val))
    s = format(d, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def _get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "crypto-sentiment-analysis/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"), parse_float=str)


def fetch_pair_ohlc(symbol, pair, interval=1, include_open=False):
    """Fetch closed candles with trade_count > 0 from Kraken REST OHLC; `include_open` adds the one still forming."""
    qs = urllib.parse.urlencode({"pair": pair, "interval": interval})
    payload = _get_json(f"https://api.kraken.com/0/public/OHLC?{qs}")
    if payload.get("error"):
        raise RuntimeError(f"Kraken error for {pair}: {payload['error']}")

    result = payload["result"]
    last_closed_ts = int(result.get("last", 0))
    rows_key = [k for k in result.keys() if k != "last"][0]
    records = []
    for row in result[rows_key]:
        ts_sec = int(row[0])
        if last_closed_ts and ts_sec > last_closed_ts and not include_open:
            continue
        count = int(row[7])
        if count <= 0:
            continue
        vol = _clean_dec(row[6])
        if Decimal(vol) <= 0:
            continue
        minute_utc = datetime.fromtimestamp(ts_sec, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:00.000000Z")
        records.append({
            "schema_version": 1,
            "symbol": symbol,
            "minute_start_utc": minute_utc,
            "open": _clean_dec(row[1]),
            "high": _clean_dec(row[2]),
            "low": _clean_dec(row[3]),
            "close": _clean_dec(row[4]),
            "volume": vol,
            "trade_count": count,
        })
    return records


def fetch_window_candles_from_trades(symbol, start_dt, end_dt, max_pages=30):
    """Fetch real Kraken trades in [start_dt, end_dt] via public/Trades and aggregate to 1m candles."""
    pair = PAIR_BY_SYM[symbol]
    since_ns = str(int(start_dt.timestamp() * 1_000_000_000))
    end_ts = end_dt.timestamp()
    start_ts = start_dt.timestamp()

    by_minute = defaultdict(list)
    pages = 0
    while pages < max_pages:
        pages += 1
        qs = urllib.parse.urlencode({"pair": pair, "since": since_ns, "count": 1000})
        payload = _get_json(f"https://api.kraken.com/0/public/Trades?{qs}")
        if payload.get("error"):
            if any("Too many requests" in str(e) for e in payload["error"]):
                time.sleep(3.0)
                continue
            raise RuntimeError(f"Kraken Trades error for {pair}: {payload['error']}")
        result = payload["result"]
        next_since = str(result.get("last", ""))
        rows_key = [k for k in result.keys() if k != "last"][0]
        rows = result[rows_key]
        if not rows:
            break

        last_trade_ts = 0.0
        for idx, t in enumerate(rows):
            t_ts = float(t[2])
            last_trade_ts = max(last_trade_ts, t_ts)
            if t_ts < start_ts or t_ts > end_ts:
                continue
            price_d = Decimal(str(t[0]))
            vol_d = Decimal(str(t[1]))
            if price_d <= 0 or vol_d <= 0:
                continue
            tid = int(t[6]) if len(t) > 6 else idx
            min_utc = datetime.fromtimestamp(int(t_ts // 60) * 60, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:00.000000Z")
            by_minute[min_utc].append((t_ts, tid, price_d, vol_d))

        if last_trade_ts >= end_ts or not next_since or next_since == since_ns or len(rows) < 1000:
            break
        since_ns = next_since
        time.sleep(0.35)

    candles = []
    for min_utc, items in sorted(by_minute.items()):
        uniq = {item[1]: item for item in items}
        ordered = sorted(uniq.values(), key=lambda x: (x[0], x[1]))
        prices = [x[2] for x in ordered]
        vol = sum(x[3] for x in ordered)
        candles.append({
            "schema_version": 1,
            "symbol": symbol,
            "minute_start_utc": min_utc,
            "open": _clean_dec(prices[0]),
            "high": _clean_dec(max(prices)),
            "low": _clean_dec(min(prices)),
            "close": _clean_dec(prices[-1]),
            "volume": _clean_dec(vol),
            "trade_count": len(ordered),
        })
    return candles


def merge_intervals(intervals):
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda x: x[0])
    merged = [list(ordered[0])]
    for s, e in ordered[1:]:
        if s <= merged[-1][1] + timedelta(minutes=15):
            if e > merged[-1][1]:
                merged[-1][1] = e
        else:
            merged.append([s, e])
    return merged


def snapshot_coverage(conn):
    """Measure exact zero-look-ahead Event Study & Volume Ratio coverage per coin before/after backfill."""
    c_idx = load_candle_index_from_conn(conn)
    rows = conn.execute(
        "SELECT ns.symbol, n.published_at FROM news n JOIN news_symbols ns USING (news_key)"
    ).fetchall()
    stats = {
        sym: {"pairs": 0, "candles_1m": len(c_idx[sym]["starts"]), "ok_5m": 0, "ok_15m": 0, "ok_30m": 0, "ok_60m": 0, "ok_vol": 0}
        for sym, _ in PAIRS
    }
    for sym, pub in rows:
        if sym not in stats:
            continue
        stats[sym]["pairs"] += 1
        ev = align_event_metrics(c_idx, sym, pub, horizons=(5, 15, 30, 60), max_lag_seconds=300, vol_window_min=15, min_vol_bars=5)
        for h in (5, 15, 30, 60):
            if ev[f"ret_{h}m_pct"] is not None:
                stats[sym][f"ok_{h}m"] += 1
        if ev["vol_ratio_15m"] is not None:
            stats[sym]["ok_vol"] += 1
    return stats


def write_coverage_report(before, after, out_path=ROOT / "docs" / "evidence" / "backfill_coverage_before_after.md"):
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "# Báo cáo độ phủ dữ liệu trước và sau khi mở rộng cửa sổ Backfill (`[-35m, +65m]`)",
        "",
        f"- **Thời điểm chạy**: `{ts}`",
        f"- **Cửa sổ thu thập mới**: `{PRE_BUFFER_MIN}` phút trước và `{POST_BUFFER_MIN}` phút sau mỗi mốc `published_at` (phủ trọn `[-30m, +60m]` cho CAR + đệm 5 phút cho nến gốc đóng cửa và `[-15m, +15m]` cho Volume Ratio).",
        "- **Quy tắc khớp**: Zero-look-ahead (`candle_end <= t`, `max_lag <= 300s`), loại bỏ nến vắt qua `published_at` khỏi cả hai phía của Volume Ratio (`min_bars >= 5` mỗi phía).",
        "",
        "| Coin | Cặp tin–coin | Nến 1m (Trước -> Sau) | Đủ `+15m` (Trước -> Sau) | Đủ `+60m` (Trước -> Sau) | Đủ `Volume Ratio 15m` (Trước -> Sau) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    tot_b_vol = sum(v["ok_vol"] for v in before.values())
    tot_a_vol = sum(v["ok_vol"] for v in after.values())
    tot_b_15 = sum(v["ok_15m"] for v in before.values())
    tot_a_15 = sum(v["ok_15m"] for v in after.values())
    for sym, _ in PAIRS:
        b, a = before[sym], after[sym]
        lines.append(
            f"| `{sym}` | {a['pairs']} | {b['candles_1m']:,} -> **{a['candles_1m']:,}** | "
            f"{b['ok_15m']} -> **{a['ok_15m']}** | {b['ok_60m']} -> **{a['ok_60m']}** | "
            f"{b['ok_vol']} -> **{a['ok_vol']}** |"
        )
    lines.extend([
        "",
        f"- **Tổng hợp toàn 5 coin**: Mẫu hợp lệ `+15m` tăng từ `{tot_b_15}` -> **`{tot_a_15}`**; mẫu hợp lệ `Volume Ratio (±15m)` tăng từ `{tot_b_vol}` -> **`{tot_a_vol}`**.",
    ])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[backfill] Saved coverage before/after -> {out_path}")


def backfill_news_windows(conn, max_age_days=10, max_windows_per_coin=20):
    """Backfill [t0 - 35m, t0 + 65m] 1m candles from Kraken public/Trades (including BTC for altcoin AR_i)."""
    now_utc = datetime.now(timezone.utc)
    cutoff_iso = (now_utc - timedelta(days=max_age_days)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    latest_safe_iso = (now_utc - timedelta(minutes=POST_BUFFER_MIN)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    # Collect all timestamps needed per coin; also ensure BTC covers altcoin news timestamps for RQ5 (AR_i = R_i - R_BTC)
    needed_by_coin = {sym: [] for sym, _ in PAIRS}
    existing_by_coin = {
        sym: {r[0] for r in conn.execute("SELECT minute_start_utc FROM candles WHERE symbol=?", (sym,)).fetchall()}
        for sym, _ in PAIRS
    }

    pub_rows = conn.execute(
        """
        SELECT ns.symbol, n.published_at
        FROM news n JOIN news_symbols ns USING (news_key)
        WHERE n.published_at >= ? AND n.published_at <= ?
        ORDER BY n.published_at DESC
        """,
        (cutoff_iso, latest_safe_iso),
    ).fetchall()

    for sym, pub_str in pub_rows:
        if sym not in needed_by_coin:
            continue
        t0 = datetime.fromisoformat(pub_str.replace("Z", "+00:00")).astimezone(timezone.utc).replace(second=0, microsecond=0)
        check_pre = (t0 - timedelta(minutes=25)).strftime("%Y-%m-%dT%H:%M:00.000000Z")
        check_post = (t0 + timedelta(minutes=55)).strftime("%Y-%m-%dT%H:%M:00.000000Z")
        if check_pre not in existing_by_coin[sym] or check_post not in existing_by_coin[sym]:
            needed_by_coin[sym].append((t0 - timedelta(minutes=PRE_BUFFER_MIN), t0 + timedelta(minutes=POST_BUFFER_MIN)))
        if sym != "BTC" and (check_pre not in existing_by_coin["BTC"] or check_post not in existing_by_coin["BTC"]):
            needed_by_coin["BTC"].append((t0 - timedelta(minutes=PRE_BUFFER_MIN), t0 + timedelta(minutes=POST_BUFFER_MIN)))

    summary = {}
    # Process fast-paginating altcoins first, then BTC own windows + altcoin cross-windows
    ordered_syms = [s for s in ("HYPE", "XRP", "SOL", "ETH", "BTC") if s in needed_by_coin]
    for sym in ordered_syms:
        merged = merge_intervals(needed_by_coin[sym])
        if max_windows_per_coin:
            merged = merged[-max_windows_per_coin:]  # prioritize most recent windows
        added = 0
        for idx_w, (s_dt, e_dt) in enumerate(merged, 1):
            try:
                recs = fetch_window_candles_from_trades(sym, s_dt, e_dt)
                for rec in recs:
                    writer.upsert_candle(conn, "candles_1m", rec)
                    existing_by_coin[sym].add(rec["minute_start_utc"])
                added += len(recs)
                if idx_w % 10 == 0 or idx_w == len(merged):
                    print(f"[trades-backfill] {sym}: {idx_w}/{len(merged)} windows (+{added} 1m candles)", flush=True)
            except Exception as exc:
                print(f"[trades-backfill] {sym} {s_dt.isoformat()}: {exc}", file=sys.stderr, flush=True)
            time.sleep(0.35)
        summary[sym] = (len(merged), added)
        print(f"[trades-backfill] {sym}: DONE {len(merged)} windows ([-{PRE_BUFFER_MIN}m, +{POST_BUFFER_MIN}m]) -> +{added} 1m candles", flush=True)
    return summary


def backfill_to_sqlite(db_path=writer.DEFAULT_DB, include_news_windows=False, max_age_days=10, max_windows_per_coin=18):
    conn = writer.open_db(db_path)
    totals = {}
    try:
        before = snapshot_coverage(conn)
        for sym, pair in PAIRS:
            recs = fetch_pair_ohlc(sym, pair, interval=1)
            for rec in recs:
                writer.upsert_candle(conn, "candles_1m", rec)
            totals[sym] = len(recs)
            print(f"[backfill] {sym} ({pair}): upserted {len(recs)} closed 1m candles with trades > 0", flush=True)
        if include_news_windows:
            backfill_news_windows(conn, max_age_days=max_age_days, max_windows_per_coin=max_windows_per_coin)
        after = snapshot_coverage(conn)
        write_coverage_report(before, after)
    finally:
        conn.close()
    return totals


if __name__ == "__main__":
    all_hist = "--all-history" in sys.argv
    backfill_to_sqlite(
        include_news_windows=("--news-windows" in sys.argv) or all_hist,
        max_age_days=240 if all_hist else 10,
        max_windows_per_coin=None if all_hist else 18,
    )
