"""Fetch recent 1m OHLCV candles and backfill news windows from Kraken public REST Trades API.

Matches the verified Kraken source from NV 2 & NV 5 (no API key needed):
1) Pulls latest 720 closed 1m candles (12 hours) via public/OHLC for continuous Dashboard charts.
2) Optionally (--news-windows) pulls exact historical Kraken trades via public/Trades around each
   scored news article's [t0 - 1m, t0 + 31m] window so NV 14 has real multi-day matched samples.

Run from the repo root:
    python src/price_collector/backfill_ohlc.py --news-windows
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
import writer

PAIRS = [
    ("BTC", "BTC/USD"),
    ("ETH", "ETH/USD"),
    ("SOL", "SOL/USD"),
    ("XRP", "XRP/USD"),
    ("HYPE", "HYPE/USD"),
]
PAIR_BY_SYM = dict(PAIRS)


def _clean_dec(val):
    d = Decimal(str(val))
    s = format(d, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def _get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "crypto-sentiment-analysis/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"), parse_float=str)


def fetch_pair_ohlc(symbol, pair, interval=1):
    """Fetch closed 1m candles with trade_count > 0 from Kraken REST OHLC."""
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
        if last_closed_ts and ts_sec > last_closed_ts:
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


def fetch_window_candles_from_trades(symbol, start_dt, end_dt):
    """Fetch real Kraken trades in [start_dt, end_dt] via public/Trades and aggregate to 1m candles."""
    pair = PAIR_BY_SYM[symbol]
    since_ns = str(int(start_dt.timestamp() * 1_000_000_000))
    end_ts = end_dt.timestamp()
    start_ts = start_dt.timestamp()

    by_minute = defaultdict(list)
    while True:  # pages until the window end; BTC needs ~8 pages of 1000 trades per 34 min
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
            # Kraken Trades format: [price, volume, time, buy/sell, market/limit, misc, trade_id]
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
        time.sleep(0.75)

    candles = []
    for min_utc, items in sorted(by_minute.items()):
        uniq = {}
        for item in items:
            uniq[item[1]] = item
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


def backfill_news_windows(conn, max_age_days=14):
    """Backfill [t0 - 2m, t0 + 32m] 1m candles from Kraken public/Trades for recent news articles."""
    now_utc = datetime.now(timezone.utc)
    cutoff_iso = (now_utc - timedelta(days=max_age_days)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    latest_safe_iso = (now_utc - timedelta(minutes=32)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    summary = {}
    for sym, _ in PAIRS:
        existing = {
            r[0] for r in conn.execute("SELECT minute_start_utc FROM candles WHERE symbol=?", (sym,)).fetchall()
        }
        pub_rows = conn.execute(
            """
            SELECT n.published_at
            FROM news n JOIN news_symbols ns USING (news_key)
            WHERE ns.symbol = ? AND n.published_at >= ? AND n.published_at <= ?
            ORDER BY n.published_at DESC
            """,
            (sym, cutoff_iso, latest_safe_iso),
        ).fetchall()

        needed = []
        for (pub_str,) in pub_rows:
            t0 = datetime.fromisoformat(pub_str.replace("Z", "+00:00")).astimezone(timezone.utc).replace(second=0, microsecond=0)
            t0_iso = t0.strftime("%Y-%m-%dT%H:%M:00.000000Z")
            t30_iso = (t0 + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:00.000000Z")
            if t0_iso in existing and t30_iso in existing:
                continue
            needed.append((t0 - timedelta(minutes=2), t0 + timedelta(minutes=32)))

        merged = merge_intervals(needed)
        added = 0
        for s_dt, e_dt in merged:
            try:
                recs = fetch_window_candles_from_trades(sym, s_dt, e_dt)
                for rec in recs:
                    writer.upsert_candle(conn, "candles_1m", rec)
                    existing.add(rec["minute_start_utc"])
                added += len(recs)
            except Exception as exc:
                print(f"[trades-backfill] {sym} {s_dt.isoformat()}: {exc}", file=sys.stderr)
            time.sleep(0.8)
        summary[sym] = (len(merged), added)
        print(f"[trades-backfill] {sym}: fetched {len(merged)} news windows -> +{added} 1m candles")
    return summary


def backfill_to_sqlite(db_path=writer.DEFAULT_DB, include_news_windows=False):
    conn = writer.open_db(db_path)
    totals = {}
    try:
        for sym, pair in PAIRS:
            recs = fetch_pair_ohlc(sym, pair, interval=1)
            for rec in recs:
                writer.upsert_candle(conn, "candles_1m", rec)
            totals[sym] = len(recs)
            print(f"[backfill] {sym} ({pair}): upserted {len(recs)} closed 1m candles with trades > 0")
        if include_news_windows:
            backfill_news_windows(conn)
    finally:
        conn.close()
    return totals


if __name__ == "__main__":
    backfill_to_sqlite(include_news_windows="--news-windows" in sys.argv)
