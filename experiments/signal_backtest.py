"""Check the dashboard's reference signal on stored data: was the price higher/lower one hour later?

One reading per coin per hour, so outcomes of the same coin do not overlap. Rules are fixed in queries.compute_signal.

Run from repo root:
    .venv\\Scripts\\python experiments/signal_backtest.py
"""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "src" / "dashboard"), str(ROOT / "experiments")]
import queries as q
from analytics.alignment import load_candle_index_from_conn, match_closed_candle, parse_utc
from sentiment_stats_audit import wilson_ci


def run_backtest(db_path=q.DEFAULT_DB, out_path=q.EVIDENCE_DIR / "signal_backtest.json"):
    conn = q.open_readonly_db(db_path)
    if conn is None:
        raise SystemExit(f"Missing {db_path}")
    readings = []
    try:
        index = load_candle_index_from_conn(conn)
        for coin in q.COINS:
            lo, hi = conn.execute("SELECT MIN(minute_start_utc), MAX(minute_start_utc) FROM candles WHERE symbol=?", (coin,)).fetchone()
            if lo is None:
                continue
            t = parse_utc(lo).replace(minute=0, second=0, microsecond=0)
            while t <= parse_utc(hi):
                p0 = match_closed_candle(index[coin], t, max_lag_seconds=300).close
                p1 = match_closed_candle(index[coin], t + timedelta(hours=1), max_lag_seconds=300).close
                if p0 and p1 and p0 != p1:
                    _, signal = q.fetch_signal(conn, coin, as_of=t)
                    if signal:
                        readings.append((coin, signal["direction"], 1 if p1 > p0 else -1))
                t += timedelta(hours=1)
    finally:
        conn.close()

    calls = [(d, move) for _, d, move in readings if d]
    correct = sum(d == move for d, move in calls)
    result = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "horizon_minutes": 60,
        "readings": len(readings),
        "price_up_share": round(sum(m == 1 for *_, m in readings) / len(readings), 4) if readings else None,
        "directional_signals": len(calls),
        "up_signals": sum(d == 1 for d, _ in calls),
        "up_correct": sum(d == move == 1 for d, move in calls),
        "down_signals": sum(d == -1 for d, _ in calls),
        "down_correct": sum(d == move == -1 for d, move in calls),
        "correct": correct,
        "hit_rate": round(correct / len(calls), 4) if calls else 0.0,
        "hit_rate_ci95_wilson": wilson_ci(correct, len(calls)) if calls else None,
        "note": "Coins move together and the sample covers a few days, so the real uncertainty is wider than the interval.",
    }
    Path(out_path).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


if __name__ == "__main__":
    run_backtest()
