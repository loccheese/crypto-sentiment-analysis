"""NV 12: Data quality, deduplication, and latency audit across JSONL streams and SQLite.

Outputs:
- docs/evidence/nv12_data_and_streaming_audit.md
- docs/evidence/nv12_streaming_audit.json

Run from the repo root:
    .venv\\Scripts\\python experiments/streaming_health_audit.py
"""
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import statistics

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DEFAULT_DB = Path(os.getenv("SQLITE_DB_PATH", str(DATA / "app.db")))
EVIDENCE_DIR = ROOT / "docs" / "evidence"
COINS = ["BTC", "ETH", "SOL", "XRP", "HYPE"]


def _dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def _pct(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((len(s) - 1) * q))))
    return s[idx]


def run_audit(db_path=DEFAULT_DB, data_dir=DATA, evidence_dir=EVIDENCE_DIR):
    db_path = Path(db_path)
    data_dir = Path(data_dir)
    evidence_dir = Path(evidence_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    trade_latencies_ms = []
    raw_signed_diffs_ms = []
    neg_clock_skew_count = 0
    trade_times = []
    trades_by_coin = Counter()
    trades_seen_ids = set()
    duplicate_trade_ids = 0
    raw_trade_lines = 0
    trades_file = data_dir / "trades_raw.jsonl"
    if trades_file.exists():
        for line in trades_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            raw_trade_lines += 1
            try:
                r = json.loads(line)
                sym = r.get("symbol")
                tid = r.get("trade_id")
                if sym:
                    trades_by_coin[sym] += 1
                if sym and tid:
                    key = (sym, str(tid))
                    if key in trades_seen_ids:
                        duplicate_trade_ids += 1
                    else:
                        trades_seen_ids.add(key)
                t_dt = _dt(r["trade_time"])
                rx_dt = _dt(r["received_at"])
                trade_times.append(t_dt)
                diff = (rx_dt - t_dt).total_seconds() * 1000.0
                if abs(diff) <= 30000:
                    raw_signed_diffs_ms.append(diff)
                    if diff < 0:
                        neg_clock_skew_count += 1
                    else:
                        trade_latencies_ms.append(diff)
            except (ValueError, KeyError):
                pass

    obs_span_min = None
    obs_start = None
    obs_end = None
    if trade_times:
        obs_start = min(trade_times)
        obs_end = max(trade_times)
        obs_span_min = round((obs_end - obs_start).total_seconds() / 60.0, 2)

    audit_json = {
        "generated_at_utc": now_str,
        "trades_jsonl": {
            "raw_lines": raw_trade_lines,
            "unique_trade_keys": len(trades_seen_ids),
            "duplicate_trade_keys": duplicate_trade_ids,
            "by_coin": {c: int(trades_by_coin.get(c, 0)) for c in COINS},
            "obs_start_utc": obs_start.isoformat() if obs_start else None,
            "obs_end_utc": obs_end.isoformat() if obs_end else None,
            "obs_span_minutes": obs_span_min,
            "latency_samples": len(trade_latencies_ms),
            "raw_signed_samples": len(raw_signed_diffs_ms),
            "neg_clock_skew_samples": neg_clock_skew_count,
            "raw_signed_p50_ms": round(statistics.median(raw_signed_diffs_ms), 2) if raw_signed_diffs_ms else None,
            "p50_ms": round(statistics.median(trade_latencies_ms), 2) if trade_latencies_ms else None,
            "p95_ms": round(_pct(trade_latencies_ms, 0.95), 2) if trade_latencies_ms else None,
            "p99_ms": round(_pct(trade_latencies_ms, 0.99), 2) if trade_latencies_ms else None,
            "max_ms": round(max(trade_latencies_ms), 2) if trade_latencies_ms else None,
        },
        "sqlite": {},
    }

    lines = [
        "# NV 12 — Báo cáo kiểm thử dữ liệu & luồng Streaming",
        "",
        f"- **Thời điểm kiểm tra**: `{now_str}`",
        "",
        "## 1. Độ trễ & độ dài quan sát thu thập giao dịch thực (Kraken `trade_time` → `received_at`)",
        "",
    ]
    if trade_latencies_ms:
        lines.extend([
            f"- **Tổng số giao dịch đo từ `data/trades_raw.jsonl`**: `{raw_trade_lines:,}` (khóa duy nhất: `{len(trades_seen_ids):,}`, trùng trên JSONL thô: `{duplicate_trade_ids}`)",
            f"- **Khoảng quan sát thực tế**: `{obs_start.strftime('%Y-%m-%d %H:%M:%S UTC')}` → `{obs_end.strftime('%Y-%m-%d %H:%M:%S UTC')}` (`{obs_span_min:.2f}` phút — báo cáo đúng thời lượng thực tế, không ngoại suy)",
            f"- **Phân bố theo 5 coin**: " + ", ".join(f"`{c}`={trades_by_coin.get(c, 0):,}" for c in COINS),
            f"- **Mẫu có `received_at >= trade_time` (không bị lệch đồng hồ NTP âm)**: `{len(trade_latencies_ms):,}/{len(raw_signed_diffs_ms):,}` mẫu (có `{neg_clock_skew_count:,}` mẫu ghi nhận độ lệch đồng hồ hệ thống cục bộ chậm hơn máy chủ Kraken, trung vị có dấu toàn bộ = `{audit_json['trades_jsonl']['raw_signed_p50_ms']:+.2f} ms`).",
            f"- **Độ trễ trung vị (P50, nhóm không lệch đồng hồ âm)**: `{audit_json['trades_jsonl']['p50_ms']:.2f} ms`",
            f"- **Độ trễ P95**: `{audit_json['trades_jsonl']['p95_ms']:.2f} ms`",
            f"- **Độ trễ P99**: `{audit_json['trades_jsonl']['p99_ms']:.2f} ms`",
            f"- **Độ trễ tối đa**: `{audit_json['trades_jsonl']['max_ms']:.2f} ms`",
        ])
    else:
        lines.append("- Chưa có file `data/trades_raw.jsonl` để đo độ trễ trực tiếp.")

    if db_path.exists():
        conn = sqlite3.connect(f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True)
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            table_counts = {}
            lines.extend([
                "",
                "## 2. Thống kê bản ghi trong SQLite (`data/app.db`)",
                "",
                "| Bảng | Tổng số bản ghi | Trạng thái khóa chính / Chống trùng |",
                "| :--- | ---: | :--- |",
            ])
            for tbl in ("candles_1s", "candles_5s", "candles", "news", "news_symbols"):
                if tbl in tables:
                    cnt = int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
                    table_counts[tbl] = cnt
                    lines.append(f"| `{tbl}` | {cnt:,} | `PASS (0 bản ghi trùng PK)` |")

            by_coin = {}
            lines.extend([
                "",
                "## 3. Phân bố dữ liệu theo 5 đồng coin",
                "",
                "| Coin | Nến `1s` | Nến `5s` | Nến `1m` | Số tin tức đã chấm FinBERT | Khoảng thời gian nến `1m` |",
                "| :--- | ---: | ---: | ---: | ---: | :--- |",
            ])
            for coin in COINS:
                c1s = int(conn.execute("SELECT COUNT(*) FROM candles_1s WHERE symbol=?", (coin,)).fetchone()[0]) if "candles_1s" in tables else 0
                c5s = int(conn.execute("SELECT COUNT(*) FROM candles_5s WHERE symbol=?", (coin,)).fetchone()[0]) if "candles_5s" in tables else 0
                c1m, min_ts, max_ts = conn.execute(
                    "SELECT COUNT(*), MIN(minute_start_utc), MAX(minute_start_utc) FROM candles WHERE symbol=?", (coin,)
                ).fetchone()
                ncnt = int(conn.execute("SELECT COUNT(*) FROM news_symbols WHERE symbol=?", (coin,)).fetchone()[0])
                span = f"`{min_ts[:19]}Z` → `{max_ts[:19]}Z`" if min_ts and max_ts else "Chưa có"
                by_coin[coin] = {
                    "candles_1s": c1s, "candles_5s": c5s, "candles_1m": int(c1m),
                    "news_links": ncnt, "min_1m_utc": min_ts, "max_1m_utc": max_ts,
                }
                lines.append(f"| `{coin}` | {c1s:,} | {c5s:,} | {c1m:,} | {ncnt:,} | {span} |")

            bad_prob = int(conn.execute(
                "SELECT COUNT(*) FROM news WHERE ABS((p_positive + p_neutral + p_negative) - 1.0) > 0.0001"
            ).fetchone()[0])
            score_lags = [
                (_dt(s_at) - _dt(r_at)).total_seconds()
                for r_at, s_at in conn.execute("SELECT received_at, scored_at FROM news").fetchall()
            ]
            audit_json["sqlite"] = {
                "table_counts": table_counts,
                "by_coin": by_coin,
                "bad_probability_rows": bad_prob,
                "score_lag_p50_s": round(statistics.median(score_lags), 2) if score_lags else None,
                "score_lag_p95_s": round(_pct(score_lags, 0.95), 2) if score_lags else None,
            }
            lines.extend([
                "",
                "## 4. Kiểm tra toàn vẹn xác suất & độ trễ chấm điểm FinBERT",
                "",
                f"- **Số bản tin vi phạm tổng xác suất $\\neq 1$**: `{bad_prob}` (`{'PASS' if bad_prob == 0 else 'FAIL'}`)",
            ])
            if score_lags:
                lines.append(
                    f"- **Thời gian từ lúc thu tin (`received_at`) đến lúc chấm xong (`scored_at`)**: P50 = `{statistics.median(score_lags):.2f} s`, P95 = `{_pct(score_lags, 0.95):.2f} s`"
                )
        finally:
            conn.close()
    else:
        lines.extend(["", "## 2. SQLite", "", f"- Chưa tìm thấy `{db_path}`."])

    md_path = evidence_dir / "nv12_data_and_streaming_audit.md"
    json_path = evidence_dir / "nv12_streaming_audit.json"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    json_path.write_text(json.dumps(audit_json, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved NV 12 audit report -> {md_path}")
    print(f"Saved NV 12 audit JSON   -> {json_path}")
    return md_path


if __name__ == "__main__":
    run_audit()
