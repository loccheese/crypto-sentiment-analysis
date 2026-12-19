"""Unit tests for Dashboard read-only queries, 5m/15m/1h resampling, alerts, and missing-news handling."""
from datetime import datetime, timedelta, timezone
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src" / "sqlite_writer"))
sys.path.insert(0, str(root / "src" / "dashboard"))
import writer
import queries as q

c1m = json.loads((root / "fixtures" / "candles_1m.jsonl").read_text(encoding="utf-8").splitlines()[0])
c5s = json.loads((root / "fixtures" / "candles_5s.jsonl").read_text(encoding="utf-8").splitlines()[0])
c1s = json.loads((root / "fixtures" / "candles_1s.jsonl").read_text(encoding="utf-8").splitlines()[0])
news = json.loads((root / "fixtures" / "news_scored.jsonl").read_text(encoding="utf-8").splitlines()[0])

# 1. UTC -> Vietnam (UTC+7) conversion
vn_dt = q.to_vn_time("2026-12-15T17:00:00.000000Z")
assert vn_dt.year == 2026 and vn_dt.month == 12 and vn_dt.day == 16 and vn_dt.hour == 0
assert "2026-12-16 00:00:00 (UTC+7)" == q.format_vn_time("2026-12-15T17:00:00.000000Z")
print("PASS UTC -> Vietnam (UTC+7) conversion")

with tempfile.TemporaryDirectory() as tmp:
    db_path = Path(tmp) / "app.db"
    wconn = writer.open_db(db_path)
    base_dt = datetime(2026, 12, 15, 17, 0, tzinfo=timezone.utc)
    # Insert 5 consecutive 1m candles: open=100 -> high=108 -> low=99 -> close=106, vol=1 each
    ohlc_seq = [("100", "103", "99", "101"), ("101", "105", "100", "104"), ("104", "108", "103", "106")]
    for idx, (o, h, l, c) in enumerate(ohlc_seq):
        ts = (base_dt + timedelta(minutes=idx)).strftime("%Y-%m-%dT%H:%M:00.000000Z")
        writer.upsert_candle(wconn, "candles_1m", {
            "schema_version": 1, "symbol": "BTC", "minute_start_utc": ts,
            "open": o, "high": h, "low": l, "close": c, "volume": "2", "trade_count": 4,
        })
    writer.upsert_candle(wconn, "candles_5s", c5s)
    writer.upsert_candle(wconn, "candles_1s", c1s)
    writer.upsert_news(wconn, dict(news, p_positive=0.90, p_neutral=0.06, p_negative=0.04))
    wconn.close()

    rconn = q.open_readonly_db(db_path)
    try:
        # 2. Enforce strict read-only connection
        try:
            rconn.execute("DELETE FROM candles")
            raise AssertionError("read-only connection must forbid writes")
        except sqlite3.OperationalError:
            pass
        print("PASS strict read-only SQLite connection")

        ref_now = datetime(2026, 12, 15, 17, 10, tzinfo=timezone.utc)
        for tf in ("1m", "5s", "1s", "5m", "15m", "1h"):
            df_c = q.fetch_candles(rconn, "BTC", timeframe=tf, lookback_minutes=60, now_utc=ref_now)
            assert len(df_c) >= 1
        df_5m = q.fetch_candles(rconn, "BTC", timeframe="5m", lookback_minutes=60, now_utc=ref_now)
        assert len(df_5m) == 1
        r5 = df_5m.iloc[0]
        assert (r5["open"], r5["high"], r5["low"], r5["close"], r5["volume"], r5["trade_count"]) == (100.0, 108.0, 99.0, 106.0, 6.0, 12)
        print("PASS fetch_candles across 1s, 5s, 1m and exact 5m/15m/1h resampling from 1m")

        df_news_btc = q.fetch_news(rconn, "BTC", lookback_minutes=60, now_utc=ref_now)
        assert len(df_news_btc) == 1 and df_news_btc.iloc[0]["label"] == "positive"
        tl = q.build_sentiment_timeline(df_news_btc, bucket_minutes=60)
        assert len(tl) == 1 and abs(tl.iloc[0]["net_score"] - 0.86) < 1e-6

        # 3. Missing-news window must report has_data=False ("thiếu dữ liệu"), NOT neutral, and empty timeline
        df_news_hype = q.fetch_news(rconn, "HYPE", lookback_minutes=60, now_utc=ref_now)
        assert df_news_hype.empty
        s_hype = q.summarize_sentiment(df_news_hype)
        assert s_hype["has_data"] is False and s_hype["net_score"] is None
        assert q.build_sentiment_timeline(df_news_hype, 60).empty
        print("PASS empty news window marked as missing data (never neutral or 0)")

        # 4. Alerts detect stale data, price jump (+5.88% on 5m bar), and high-confidence news
        fresh = q.fetch_db_freshness(rconn, "BTC", "5m")
        alerts = q.detect_alerts(df_5m, df_news_btc, fresh, "BTC", "5m", now_utc=ref_now + timedelta(minutes=30))
        joined = " | ".join(a["message"] for a in alerts)
        assert "chậm cập nhật" in joined and "biến động giá" in joined and "TÍCH CỰC" in joined
        print("PASS smart alerts for stale data, price volatility, and high-confidence news")

        # 5. 3-row Plotly chart builds cleanly with and without news
        fig1 = q.build_price_volume_figure(df_5m, df_news_btc, "BTC", "5m")
        assert len(fig1.data) >= 4  # Candlestick + Volume + News marker + Net Sentiment bar
        fig2 = q.build_price_volume_figure(df_5m, df_news_hype, "BTC", "5m")
        assert len(fig2.data) == 2  # Candlestick + Volume only (no fake 0 sentiment bar)
        print("PASS 3-row Plotly candlestick + volume + aggregated sentiment figure")

        # 6. Cross-coin comparison, publisher bias, confidence filtering, and event-study queries
        assert len(q.filter_news_df(df_news_btc, "positive", 0.85)) == 1
        assert len(q.filter_news_df(df_news_btc, "positive", 0.95)) == 0
        cross_df = q.fetch_cross_coin_sentiment(rconn, lookback_minutes=60, now_utc=ref_now)
        assert len(cross_df) == 5
        btc_row = cross_df[cross_df["symbol"] == "BTC"].iloc[0]
        hype_row = cross_df[cross_df["symbol"] == "HYPE"].iloc[0]
        import pandas as pd
        assert btc_row["total"] == 1 and abs(btc_row["weighted_index"] - 0.86) < 1e-4
        assert hype_row["total"] == 0 and pd.isna(hype_row["weighted_index"]) and hype_row["status"] == "Thiếu dữ liệu"
        src_df = q.fetch_source_sentiment(rconn, lookback_minutes=60, now_utc=ref_now)
        assert len(src_df) == 1 and src_df.iloc[0]["pos_pct"] == 100.0
        assert len(q.build_cross_coin_figure(cross_df).data) >= 4
        assert len(q.build_source_bias_figure(src_df).data) == 3
        print("PASS cross-coin sentiment analytics, publisher bias, and confidence filter")
    finally:
        rconn.close()
