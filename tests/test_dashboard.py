"""Unit & Cross-Check tests for 5-Tab Dashboard read-only queries, resampling, alerts, and Event Study parity."""
from datetime import datetime, timedelta, timezone
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src" / "sqlite_writer"))
sys.path.insert(0, str(root / "src" / "dashboard"))
sys.path.insert(0, str(root / "experiments"))
import writer
import queries as q
import price_impact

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
    # Insert 3 consecutive 1m candles: open=100 -> high=108 -> low=99 -> close=106, vol=2 each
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

        # 3. Missing-news window must report has_data=False ("thiếu dữ liệu"), NOT neutral
        df_news_hype = q.fetch_news(rconn, "HYPE", lookback_minutes=60, now_utc=ref_now)
        assert df_news_hype.empty
        s_hype = q.summarize_sentiment(df_news_hype)
        assert s_hype["has_data"] is False and s_hype["net_score"] is None
        assert q.build_sentiment_timeline(df_news_hype, 60).empty
        print("PASS empty news window marked as missing data (never neutral or 0)")

        assert q.format_price(47180.1) == "$47,180.10" and q.format_price(0.7666) == "$0.7666"

        # 4. Alerts detect stale data, price jump (+5.88% on 5m bar), and high-confidence news
        fresh = q.fetch_db_freshness(rconn, "BTC", "5m")
        alerts = q.detect_alerts(df_5m, df_news_btc, fresh, "BTC", "5m", now_utc=ref_now + timedelta(minutes=30))
        joined = " | ".join(a["message"] for a in alerts)
        assert "chậm cập nhật" in joined and "biến động giá" in joined and "TÍCH CỰC" in joined
        print("PASS smart alerts for stale data, price volatility, and high-confidence news")

        # 5. Price chart: Vietnam clock, one bar per candle, news sits on the candle that contains it, no news = no sentiment bars
        chart = q.price_chart(df_5m, df_news_btc, "BTC", "5m")
        json.dumps(chart, allow_nan=False)
        candles = chart["series"][0]["data"]
        assert len(candles) == len(df_5m) and len(chart["series"]) == 3
        assert datetime.fromtimestamp(candles[0]["time"], timezone.utc).strftime("%H:%M") == df_5m["ts_vn"].iloc[0].strftime("%H:%M")
        assert chart["markers"] and {m["time"] for m in chart["markers"]} <= {c["time"] for c in candles}
        assert set(chart["notes"]) == {m["id"] for m in chart["markers"]}
        quiet = q.price_chart(df_5m, df_news_hype, "BTC", "5m")
        assert len(quiet["series"]) == 2 and not quiet["markers"]
        assert q.price_chart(df_5m.iloc[:0], df_news_btc, "BTC", "5m") is None

        # indicators: same RSI as the signal table, computed before the window is cut, never NaN; live 1s candles only move the last candle
        rng = np.random.default_rng(5)
        close = 100 + np.cumsum(rng.normal(0, 1, 300))
        starts = pd.date_range("2026-12-10", periods=300, freq="15min", tz="UTC")
        bars = pd.DataFrame({"ts_utc": starts.strftime("%Y-%m-%dT%H:%M:%S.000000Z"), "open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 2.0, "trade_count": 1})
        bars["ts_vn"] = bars["ts_utc"].map(q.to_vn_time)
        full = q.price_chart(bars, df_news_hype, "BTC", "15m", indicators=q.INDICATORS, since=starts[250])
        json.dumps(full, allow_nan=False)
        line = {x["name"]: x["data"] for x in full["series"]}
        assert len(line["BTC/USD"]) == 50 and all(len(line[n]) == 50 for n in ("EMA 21", "SMA 200", "BB trên", "VWAP", "RSI 14", "MACD", "Signal"))
        signal = q.compute_signal(bars, df_news_hype, starts[-1] + pd.Timedelta(minutes=15))
        assert abs(line["RSI 14"][-1]["value"] - signal["rsi"]) < 0.051
        assert abs(line["SMA 50"][-1]["value"] - close[-50:].mean()) < 1e-9
        assert abs(line["VWAP"][-1]["value"] - close[starts >= starts[-1].floor("D")].mean()) < 1e-9
        assert [t for t in q.TIMEFRAME_CONFIG] == ["1d", "4h", "1h", "30m", "15m", "5m", "1m", "5s", "1s"]

        hour = bars.iloc[:0].copy()
        hour.loc[0] = {"ts_utc": "2026-12-20T09:00:00.000000Z", "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5, "volume": 1.0, "trade_count": 1, "ts_vn": None}
        mem = sqlite3.connect(":memory:")
        assert q.add_live_seconds(mem, hour, "2026-12-20T09:59:58.000000Z", "BTC", "1h") is hour
        mem.execute("CREATE TABLE candles_1s (symbol, window_start_utc, open, high, low, close, volume, trade_count)")
        mem.executemany("INSERT INTO candles_1s VALUES ('BTC',?,?,?,?,?,'1',1)", [
            ("2026-12-20T09:59:57.000000Z", "50", "50", "50", "50"), ("2026-12-20T09:59:59.000000Z", "102", "103", "102", "102.5"), ("2026-12-20T10:00:01.000000Z", "104", "104", "104", "104")])
        moved = q.add_live_seconds(mem, hour, "2026-12-20T09:59:58.000000Z", "BTC", "1h")
        assert moved[["open", "high", "low", "close", "volume"]].values.tolist() == [[100.0, 103.0, 99.0, 102.5, 2.0], [104.0, 104.0, 104.0, 104.0, 1.0]]
        print("PASS indicators, timeframes and live candle")
        print("PASS TradingView price chart: candles, volume, sentiment, news marks")

        # 6. Cross-coin comparison, publisher bias, confidence filtering, Market Overview & System Monitoring
        assert len(q.filter_news_df(df_news_btc, "positive", 0.85)) == 1
        assert len(q.filter_news_df(df_news_btc, "positive", 0.95)) == 0
        cross_df = q.fetch_cross_coin_sentiment(rconn, lookback_minutes=60, now_utc=ref_now)
        assert len(cross_df) == 5
        btc_row = cross_df[cross_df["symbol"] == "BTC"].iloc[0]
        hype_row = cross_df[cross_df["symbol"] == "HYPE"].iloc[0]
        assert btc_row["total"] == 1 and abs(btc_row["weighted_index"] - 0.86) < 1e-4
        assert hype_row["total"] == 0 and pd.isna(hype_row["weighted_index"]) and hype_row["status"] == "Thiếu dữ liệu"
        src_df = q.fetch_source_sentiment(rconn, lookback_minutes=60, now_utc=ref_now)
        assert len(src_df) == 1 and src_df.iloc[0]["pos_pct"] == 100.0
        assert len(q.build_cross_coin_figure(cross_df).data) >= 4
        assert len(q.build_source_bias_figure(src_df).data) == 3

        mkt_df = q.fetch_market_overview_table(rconn, lookback_minutes=60, now_utc=ref_now)
        assert len(mkt_df) == 5 and mkt_df[mkt_df["symbol"] == "BTC"].iloc[0]["latest_close"] == 106.0
        assert mkt_df[mkt_df["symbol"] == "HYPE"].iloc[0]["status"] == "Thiếu dữ liệu"
        snap = q.fetch_system_monitoring_snapshot(rconn, db_path=db_path)
        assert snap["table_counts"]["candles"] == 3 and len(snap["coin_table"]) == 5
        print("PASS Tab 1 Market Overview, Tab 2 Cross-Coin/Source & Tab 4 System Monitoring")
    finally:
        rconn.close()

    # 7. Cross-Check Parity: Dashboard queries.py vs experiments/price_impact.py on exact same DB
    db2 = Path(tmp) / "parity.db"
    w2 = writer.open_db(db2)
    t_base = datetime(2026, 12, 20, 9, 30, tzinfo=timezone.utc)
    for m in range(105):  # 09:30 -> 11:14 UTC
        ts = (t_base + timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:00.000000Z")
        btc_p = str(100000 + m * 20)
        eth_p = str(2000 + m * 2)
        vol_eth = "10" if m < 30 else ("999" if m == 30 else "25")  # m=30 is 10:00 (straddling 10:00:45)
        writer.upsert_candle(w2, "candles_1m", {
            "schema_version": 1, "symbol": "BTC", "minute_start_utc": ts,
            "open": btc_p, "high": btc_p, "low": btc_p, "close": btc_p, "volume": "5", "trade_count": 3,
        })
        writer.upsert_candle(w2, "candles_1m", {
            "schema_version": 1, "symbol": "ETH", "minute_start_utc": ts,
            "open": eth_p, "high": eth_p, "low": eth_p, "close": eth_p, "volume": vol_eth, "trade_count": 4,
        })
    writer.upsert_news(w2, {
        "schema_version": 1, "source": "coindesk", "news_key": "coindesk:parity1",
        "symbols": ["ETH"], "headline": "Ethereum Layer-2 throughput climbs strongly", "summary": "ETH adoption rises.",
        "url": "https://example.org/eth-parity",
        "published_at": "2026-12-20T10:00:45.000000Z",
        "updated_at": "2026-12-20T10:00:45.000000Z",
        "received_at": "2026-12-20T10:01:00.000000Z",
        "label": "positive", "p_positive": 0.92, "p_neutral": 0.05, "p_negative": 0.03,
        "model_id": "ProsusAI/finbert@testrev", "scored_at": "2026-12-20T10:01:02.000000Z",
    })
    w2.close()

    r2 = q.open_readonly_db(db2)
    try:
        df_dash = q.fetch_event_study_df(r2, text_verified_only=True)
        _, _, _, df_exp = price_impact.compute_matched_events(r2)
        assert len(df_dash) == 1 and len(df_exp) == 1
        d_row = df_dash.iloc[0]
        e_row = df_exp.iloc[0]
        # Must select 09:59:00 (closes 10:00:00 <= 10:00:45), NEVER 10:00:00 (closes 10:01:00)
        assert d_row["p0_candle_start"] == "2026-12-20T09:59:00.000000Z"
        for col in ("p0", "ret_5m_pct", "ret_15m_pct", "ret_30m_pct", "ret_60m_pct", "ar_15m_pct", "vol_ratio_15m"):
            assert abs(float(d_row[col]) - float(e_row[col])) < 1e-9, f"Mismatch on {col}: {d_row[col]} vs {e_row[col]}"
        assert abs(float(d_row["vol_ratio_15m"]) - 2.5) < 1e-6  # straddling 999 excluded -> 25/10 = 2.5

        c_win, aligned = q.fetch_single_event_window(r2, "ETH", "2026-12-20T10:00:45.000000Z")
        assert len(c_win) > 50 and aligned["p0"] == float(e_row["p0"])
        ev_chart = q.single_event_chart(c_win, {"symbol": "ETH", "published_at": "2026-12-20T10:00:45.000000Z"}, aligned)
        json.dumps(ev_chart, allow_nan=False)
        at = {m["text"]: datetime.fromtimestamp(m["time"], timezone.utc).strftime("%H:%M") for m in ev_chart["markers"]}
        assert at["t₀"] == "17:00" and at["P₀"] == "16:59", at
        print("PASS cross-check parity (Dashboard == price_impact.py) & Tab 3 single-event window")
    finally:
        r2.close()

    # Reference signal: votes agree -> direction; a gap, a still-open candle or future news must not count
    def bars(closes, start="2026-12-20T00:00:00Z"):
        ts = pd.date_range(start, periods=len(closes), freq="15min").strftime("%Y-%m-%dT%H:%M:%S.000000Z")
        return pd.DataFrame({"ts_utc": ts, "close": [float(c) for c in closes]})

    def news(published_at, pos, neg):
        label = "positive" if pos > neg else "negative"
        return pd.DataFrame([{"published_at": published_at, "label": label, "p_positive": pos, "p_negative": neg,
                              "confidence": max(pos, neg), "coin_in_text": True}])

    zigzag = [100 + i * 0.2 + (1 if i % 2 else 0) for i in range(22)]  # rising, but RSI stays below 70
    as_of = q.parse_utc("2026-12-20T05:30:00.000000Z")  # close of the 22nd bar
    good, bad = news("2026-12-20T05:00:00.000000Z", 0.9, 0.05), news("2026-12-20T05:00:00.000000Z", 0.05, 0.9)
    up = q.compute_signal(bars(zigzag), good, as_of)
    assert (up["trend"], up["rsi_vote"], up["news_vote"], up["direction"]) == (1, 0, 1, 1), up
    assert q.compute_signal(bars([300 - c for c in zigzag]), bad, as_of)["direction"] == -1
    assert q.compute_signal(bars(zigzag), bad, as_of)["direction"] == 0
    assert q.compute_signal(bars(zigzag), news("2026-12-20T05:31:00.000000Z", 0.9, 0.05), as_of)["news_count"] == 0
    assert q.compute_signal(bars([100 + i for i in range(22)]), good, as_of)["rsi_vote"] == -1
    assert q.compute_signal(bars(zigzag), good, as_of - timedelta(minutes=1)) is None
    assert q.compute_signal(bars(zigzag + [101]).drop(index=10), good, as_of + timedelta(minutes=15)) is None
    print("PASS reference signal votes, gaps, open candle and future news")

    # Volatility tab: retry on a Kraken error, long memory from 15m candles, unreadable model
    from unittest.mock import patch
    rng, now = np.random.default_rng(0), pd.Timestamp("2026-12-20T12:00:00Z")

    def walk(coin, end, n, freq):
        close = 100 * np.exp(np.cumsum(rng.normal(0, 2e-4, n)))
        return pd.DataFrame({"symbol": coin, "start": pd.date_range(end=end, periods=n, freq=freq), "high": close * 1.0003, "low": close * 0.9997, "close": close})

    as_kraken = lambda d: d.assign(minute_start_utc=d["start"].dt.strftime("%Y-%m-%dT%H:%M:%S.000000Z")).drop(columns="start").astype(str).to_dict("records")
    saved = {(c, i): as_kraken(walk(c, now, 720, f"{i}min")) for c in q.COINS for i in (1, 15)}
    calls = []

    def kraken(coin, pair, interval):
        calls.append(coin)
        if len(calls) == 1:
            raise RuntimeError("Kraken error: Too many requests")
        return saved[(coin, interval)]

    with patch.object(q.backfill_ohlc, "fetch_pair_ohlc", side_effect=kraken), patch.object(q.time, "sleep"):
        ones, quarters = q.fetch_kraken_candles(1), q.fetch_kraken_candles(15)
    assert calls[:2] == ["BTC", "BTC"] and len(calls) == 11
    vn = q.volatility_now
    coins, horizons = sorted(q.COINS), {}
    for group, freq, h in (("minutes", "min", 60), ("minutes", "min", 3600), ("hours", "15min", 86400)):
        history = vn.build(pd.concat([walk(c, now, 3000, freq) for c in coins]), group).dropna()
        horizons[h] = vn.fit(history, group, h, coins)
    fc = q.forecast_volatility({"coins": coins, "horizons": horizons}, ones, quarters)
    assert not fc.duplicated(["symbol", "time", "horizon"]).any()
    near, day = fc[fc["horizon"] < 86400], fc[fc["horizon"] == 86400]
    assert near["time"].min() == ones["start"].min() + pd.Timedelta(hours=1)
    assert day["time"].min() == quarters["start"].min() + pd.Timedelta(days=3, minutes=15) and day["actual"].notna().any()
    last = fc[fc["time"] == fc.groupby("horizon")["time"].transform("max")]
    assert near["time"].max() == now + pd.Timedelta(minutes=1) and day["time"].max() == now + pd.Timedelta(minutes=15)
    assert len(last) == 15 and last["actual"].isna().all() and last["forecast"].between(0, 40).all()
    vol = q.volatility_chart(fc, "BTC", 86400)
    json.dumps(vol, allow_nan=False)
    assert len(vol["series"][0]["data"]) - len(vol["series"][1]["data"]) == 96  # the last day has no actual value yet
    broken = Path(tmp) / "broken.joblib"
    broken.write_bytes(b"not a model")
    with patch.object(q, "VOLATILITY_MODEL", broken):
        assert q.load_volatility_model() is None
    print("PASS Tab 5 Volatility Forecast: Kraken retry, long memory, unreadable model")

    # 8. Missing DB / disconnected state must fail gracefully without exceptions
    missing_db = Path(tmp) / "does_not_exist.db"
    assert q.open_readonly_db(missing_db) is None
    snap_off = q.fetch_system_monitoring_snapshot(None, db_path=missing_db)
    assert snap_off["db_exists"] is False and snap_off["db_size_mb"] == 0.0
    assert q.fetch_candles(None, "BTC").empty and q.fetch_news(None, "BTC").empty
    print("PASS graceful handling of missing DB and disconnected states")
