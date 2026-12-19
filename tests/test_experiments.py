"""Unit tests for NV 12, NV 13, and NV 14 scripts. Run: python tests/test_experiments.py"""
from datetime import datetime, timedelta, timezone
import json
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src" / "sqlite_writer"))
sys.path.insert(0, str(root / "experiments"))
import writer
import eval_sentiment
import price_impact
import streaming_health_audit


class DeterministicScorer:
    model_id = "ProsusAI/finbert@testrev"
    def predict(self, text):
        t = text.lower()
        if any(w in t for w in ("inflow", "surges", "high", "climbs", "rallies", "adds", "launches", "boosts", "expands", "surpasses")):
            return "positive", {"positive": 0.85, "neutral": 0.10, "negative": 0.05}
        if any(w in t for w in ("drops", "exploit", "outage", "slides", "liquidations", "outflows", "falls", "phishing", "sell-off", "retreat")):
            return "negative", {"positive": 0.05, "neutral": 0.10, "negative": 0.85}
        return "neutral", {"positive": 0.10, "neutral": 0.80, "negative": 0.10}


with tempfile.TemporaryDirectory() as tmp:
    tmp_path = Path(tmp)
    ev_dir = tmp_path / "evidence"
    db_path = tmp_path / "app.db"

    # 1. NV 13 evaluation script produces Markdown + Confusion Matrix PNG on 50 real RSS items
    res13 = eval_sentiment.run_evaluation(evidence_dir=ev_dir, scorer=DeterministicScorer())
    assert res13["total"] == 50 and "high_conf_accuracy" in res13
    assert (ev_dir / "nv13_finbert_evaluation.md").exists()
    assert (ev_dir / "finbert_confusion_matrix.png").exists()
    print("PASS NV 13 50-article RSS sentiment evaluation report and confidence calibration")

    # 2. Seed synthetic timeline of 40 minutes of 1m BTC candles + 1 positive news at t0
    conn = writer.open_db(db_path)
    try:
        base = datetime(2026, 12, 19, 4, 0, tzinfo=timezone.utc)
        for m in range(40):
            ts = (base + timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:00.000000Z")
            price = str(100000 + m * 10)  # +10 USD/min -> +5m=+0.05%, +15m=+0.15%, +30m=+0.30%
            writer.upsert_candle(conn, "candles_1m", {
                "schema_version": 1, "symbol": "BTC", "minute_start_utc": ts,
                "open": price, "high": price, "low": price, "close": price,
                "volume": "1.5", "trade_count": 5,
            })
        writer.upsert_news(conn, {
            "schema_version": 1, "source": "coindesk", "news_key": "coindesk:1",
            "symbols": ["BTC"], "headline": "Bitcoin ETF inflows rise", "summary": None,
            "url": "https://example.org/1",
            "published_at": "2026-12-19T04:00:15.000000Z",
            "updated_at": "2026-12-19T04:00:15.000000Z",
            "received_at": "2026-12-19T04:01:00.000000Z",
            "label": "positive", "p_positive": 0.9, "p_neutral": 0.06, "p_negative": 0.04,
            "model_id": "ProsusAI/finbert@testrev",
            "scored_at": "2026-12-19T04:01:02.000000Z",
        })
    finally:
        conn.close()

    # 3. NV 14 price impact calculation (+5m, +15m, +30m) + plot
    res14 = price_impact.analyze_price_impact(db_path=db_path, evidence_dir=ev_dir)
    assert res14["matched_rows"] == 3
    md14 = (ev_dir / "nv14_price_impact.md").read_text(encoding="utf-8")
    assert "+0.0500%" in md14 and "+0.1500%" in md14 and "+0.3000%" in md14
    assert "không kết luận quan hệ nhân quả" in md14
    assert (ev_dir / "price_impact_boxplot.png").exists()
    print("PASS NV 14 5m/15m/30m price impact returns and boxplot")

    # 4. NV 12 streaming health audit
    md12 = streaming_health_audit.run_audit(db_path=db_path, data_dir=tmp_path, evidence_dir=ev_dir)
    assert md12.exists() and "PASS (0 bản ghi trùng PK)" in md12.read_text(encoding="utf-8")
    print("PASS NV 12 data and streaming health audit")
