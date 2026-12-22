"""Unit tests for NV 12, NV 13, NV 14, Forecast Control, and Dual-Annotation Import scripts.

Run: .venv\\Scripts\\python tests/test_experiments.py
"""
import csv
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
import forecast_control
import streaming_health_audit
import import_annotations


class DeterministicScorer:
    model_id = "ProsusAI/finbert@testrev"
    device = "cpu"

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

    # 1. NV 13 evaluation script produces JSON + CSV + Markdown + PNGs on 50 real RSS items
    res13 = eval_sentiment.run_evaluation(evidence_dir=ev_dir, scorer=DeterministicScorer(), full_4model=False)
    assert res13["total"] == 50 and "high_conf_accuracy" in res13
    assert (ev_dir / "nv13_finbert_evaluation.md").exists()
    assert (ev_dir / "nv13_sentiment_benchmark.json").exists()
    assert (ev_dir / "nv13_predictions_per_article.csv").exists()
    assert (ev_dir / "finbert_confusion_matrix.png").exists()
    assert (ev_dir / "sentiment_model_comparison.png").exists()
    print("PASS NV 13 50-article RSS sentiment evaluation (JSON + CSV + MD + PNGs)")

    # 2. Seed synthetic timeline covering [-30m, +70m] around t0 = 04:00:15 UTC (zero-look-ahead)
    conn = writer.open_db(db_path)
    try:
        base = datetime(2026, 12, 19, 3, 30, tzinfo=timezone.utc)
        for m in range(105):  # 03:30 .. 05:14 UTC
            ts = (base + timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:00.000000Z")
            # At m=29 (03:59, closes 04:00:00 <= 04:00:15): price = 100000
            price = str(100000 + (m - 29) * 10)  # +5m (04:04)=+0.05%, +15m=+0.15%, +30m=+0.30%, +60m=+0.60%
            writer.upsert_candle(conn, "candles_1m", {
                "schema_version": 1, "symbol": "BTC", "minute_start_utc": ts,
                "open": price, "high": price, "low": price, "close": price,
                "volume": "1.5" if m < 30 else "3.0", "trade_count": 5,
            })
        writer.upsert_news(conn, {
            "schema_version": 1, "source": "coindesk", "news_key": "coindesk:1",
            "symbols": ["BTC"], "headline": "Bitcoin ETF inflows rise sharply", "summary": "BTC demand grows.",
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

    # 3. NV 14 zero-look-ahead Event Study (+5m, +15m, +30m, +60m) + CAR curve + JSON
    res14 = price_impact.analyze_price_impact(db_path=db_path, evidence_dir=ev_dir)
    assert res14["matched_rows"] == 4 and res14["valid_vol"] == 1
    ev_json = json.loads((ev_dir / "nv14_event_study_results.json").read_text(encoding="utf-8"))
    assert "zero_look_ahead" in ev_json["alignment_rule"]
    md14 = (ev_dir / "nv14_price_impact.md").read_text(encoding="utf-8")
    assert "+0.0500%" in md14 and "+0.1500%" in md14 and "+0.3000%" in md14 and "+0.6000%" in md14
    assert (ev_dir / "price_impact_boxplot.png").exists()
    assert (ev_dir / "event_study_car_curve.png").exists()
    print("PASS NV 14 zero-look-ahead Event Study (+5/+15/+30/+60m, VR, CAR, JSON)")

    # 4. Temporal ML Forecast Control handles small sample honestly (insufficient_sample)
    fc_res = forecast_control.run_forecast_control(db_path=db_path, evidence_dir=ev_dir)
    assert fc_res["status"] == "deferred_insufficient_samples"
    assert (ev_dir / "nv14_forecast_control.json").exists()
    assert (ev_dir / "nv14_forecast_control.md").exists()
    print("PASS Temporal ML Forecast Control graceful small-sample handling")

    # 5. NV 12 streaming health audit emits MD + JSON
    md12 = streaming_health_audit.run_audit(db_path=db_path, data_dir=tmp_path, evidence_dir=ev_dir)
    assert md12.exists() and "PASS (0 bản ghi trùng PK)" in md12.read_text(encoding="utf-8")
    assert (ev_dir / "nv12_streaming_audit.json").exists()
    print("PASS NV 12 data and streaming health audit (MD + JSON)")

    # 6. Dual-annotation Cohen's Kappa importer validates labels and computes exact Kappa
    ann_dir = tmp_path / "ann"
    ann_dir.mkdir()
    fields = ["item_id", "news_key", "primary_coin", "source", "published_at", "headline", "summary", "url", "article_sentiment_label", "coin_impact_label", "notes"]
    rows_a = [
        {"item_id": "1", "news_key": "k1", "primary_coin": "BTC", "source": "s", "published_at": "t", "headline": "h1", "summary": "", "url": "u1", "article_sentiment_label": "positive", "coin_impact_label": "positive", "notes": ""},
        {"item_id": "2", "news_key": "k2", "primary_coin": "ETH", "source": "s", "published_at": "t", "headline": "h2", "summary": "", "url": "u2", "article_sentiment_label": "negative", "coin_impact_label": "negative", "notes": ""},
        {"item_id": "3", "news_key": "k3", "primary_coin": "SOL", "source": "s", "published_at": "t", "headline": "h3", "summary": "", "url": "u3", "article_sentiment_label": "neutral", "coin_impact_label": "neutral", "notes": ""},
        {"item_id": "4", "news_key": "k4", "primary_coin": "XRP", "source": "s", "published_at": "t", "headline": "h4", "summary": "", "url": "u4", "article_sentiment_label": "positive", "coin_impact_label": "positive", "notes": ""},
    ]
    rows_b = [dict(r) for r in rows_a]
    rows_b[3]["article_sentiment_label"] = "neutral"  # 1 disagreement out of 4
    for fname, rset in [("a.csv", rows_a), ("b.csv", rows_b)]:
        with (ann_dir / fname).open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rset)
    rep_art = import_annotations.evaluate_dual_annotations(ann_dir / "a.csv", ann_dir / "b.csv", label_col="article_sentiment_label")
    rep_coin = import_annotations.evaluate_dual_annotations(ann_dir / "a.csv", ann_dir / "b.csv", label_col="coin_impact_label")
    assert rep_art["total_paired"] == 4 and rep_art["disagreements"] == 1
    assert abs(rep_coin["cohens_kappa"] - 1.0) < 1e-6
    with (ann_dir / "disagreements_to_reconcile.csv").open(encoding="utf-8-sig", newline="") as f:
        assert [r["news_key"] for r in csv.DictReader(f)] == ["k4"], "coin_impact pass must not overwrite article disagreements"
    print("PASS Dual-Annotation importer & pre-reconciliation Cohen's Kappa computation")

    # 7. Automated 121-article workflow guard refuses unreconciled disagreements & McNemar stats math works
    import eval_121_after_annotation
    import sentiment_stats_audit
    k_full = eval_121_after_annotation.run_kappa_stage(ann_dir / "a.csv", ann_dir / "b.csv")
    assert k_full is not None and k_full["article_sentiment"]["disagreements"] == 1
    assert eval_121_after_annotation.run_evaluate_stage(ann_dir / "a.csv", ann_dir / "b.csv", ann_dir / "disagreements_to_reconcile.csv", ev_dir) is None
    mc = sentiment_stats_audit.mcnemar_exact(["positive", "negative", "neutral", "positive"], ["positive", "negative", "neutral", "positive"], ["negative", "positive", "neutral", "positive"])
    assert mc["a_correct_b_wrong"] == 2 and mc["a_wrong_b_correct"] == 0
    print("PASS 121-article automation guard & exact McNemar statistical test")
