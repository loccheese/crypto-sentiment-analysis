"""Read-only SQLite queries, shared zero-look-ahead Event Study alignment, and Plotly builders for 5-Tab Dashboard."""
from datetime import datetime, timedelta, timezone
import http.client
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys
import time
import joblib
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT / "src" / "news_collector") not in sys.path:
    sys.path.insert(0, str(ROOT / "src" / "news_collector"))
if str(ROOT / "src" / "price_collector") not in sys.path:
    sys.path.append(str(ROOT / "src" / "price_collector"))

from analytics.alignment import (
    COINS as ALIGN_COINS,
    align_event_metrics,
    build_event_trajectory,
    load_candle_index_from_conn,
    parse_utc,
)
from analytics import volatility_now
import collect as news_collect
import backfill_ohlc

DEFAULT_DB = Path(os.getenv("SQLITE_DB_PATH", str(ROOT / "data" / "app.db")))
EVIDENCE_DIR = ROOT / "docs" / "evidence"
VOLATILITY_MODEL = ROOT / "src" / "analytics" / "volatility_now.joblib"
KRAKEN_ERRORS = (OSError, RuntimeError, ValueError, http.client.HTTPException)
COINS = list(ALIGN_COINS)
VN_TZ = timezone(timedelta(hours=7))

TIMEFRAME_CONFIG = {
    "1d": ("candles", "minute_start_utc", "1 ngày", 1440),
    "4h": ("candles", "minute_start_utc", "4 giờ", 240),
    "1h": ("candles", "minute_start_utc", "1 giờ", 60),
    "30m": ("candles", "minute_start_utc", "30 phút", 30),
    "15m": ("candles", "minute_start_utc", "15 phút", 15),
    "5m": ("candles", "minute_start_utc", "5 phút", 5),
    "1m": ("candles", "minute_start_utc", "1 phút", None),
    "5s": ("candles_5s", "window_start_utc", "5 giây (Flink)", None),
    "1s": ("candles_1s", "window_start_utc", "1 giây (Flink)", None),
}

LABEL_COLORS = {"positive": "#16a34a", "neutral": "#64748b", "negative": "#dc2626"}
COIN_COLORS = {"BTC": "#f59e0b", "ETH": "#3b82f6", "SOL": "#8b5cf6", "XRP": "#0ea5e9", "HYPE": "#10b981"}
LABEL_VI = {"positive": "Tích cực (Positive)", "neutral": "Trung lập (Neutral)", "negative": "Tiêu cực (Negative)"}


def to_vn_time(utc_iso_str):
    if not utc_iso_str:
        return None
    dt = datetime.fromisoformat(str(utc_iso_str).replace("Z", "+00:00"))
    return dt.astimezone(VN_TZ)


def format_vn_time(utc_iso_str, fmt="%Y-%m-%d %H:%M:%S"):
    dt = to_vn_time(utc_iso_str)
    return f"{dt.strftime(fmt)} (UTC+7)" if dt else "Chưa có dữ liệu"


def open_readonly_db(db_path=DEFAULT_DB):
    """Open SQLite in strict read-only URI mode so Dashboard never locks or mutates the DB."""
    db_path = Path(db_path).resolve()
    if not db_path.exists():
        return None
    uri = f"file:{db_path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5.0)
    conn.execute("PRAGMA query_only=ON;")
    return conn


def resample_1m_candles(df_1m, bucket_minutes):
    """Aggregate 1m candles into exact 5m ... 1d candles (days start at 00:00 UTC, as on Kraken); empty intervals produce NO synthetic rows."""
    if df_1m is None or df_1m.empty:
        return pd.DataFrame(columns=["ts_utc", "ts_vn", "open", "high", "low", "close", "volume", "trade_count"])
    work = df_1m.copy()
    utc_dts = pd.to_datetime(work["ts_utc"], utc=True)
    work["_bucket_utc"] = utc_dts.dt.floor(f"{int(bucket_minutes)}min")
    grouped = (
        work.sort_values("ts_utc")
        .groupby("_bucket_utc", as_index=False)
        .agg(
            open=("open", "first"), high=("high", "max"), low=("low", "min"),
            close=("close", "last"), volume=("volume", "sum"), trade_count=("trade_count", "sum"),
        )
    )
    grouped["ts_utc"] = grouped["_bucket_utc"].dt.strftime("%Y-%m-%dT%H:%M:%S.000000Z")
    grouped["ts_vn"] = grouped["ts_utc"].map(to_vn_time)
    return grouped[["ts_utc", "ts_vn", "open", "high", "low", "close", "volume", "trade_count"]]


def fetch_candles(conn, symbol, timeframe="1m", lookback_minutes=1440, now_utc=None, limit=5000):
    if conn is None or timeframe not in TIMEFRAME_CONFIG:
        return pd.DataFrame()
    table, ts_col, _, resample_min = TIMEFRAME_CONFIG[timeframe]
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    if table not in tables:
        return pd.DataFrame()

    now_dt = now_utc or datetime.now(timezone.utc)
    start_iso = (now_dt - timedelta(minutes=lookback_minutes)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    end_iso = (now_dt + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    row_cap = max(int(limit), int(lookback_minutes) + 60) if resample_min else int(limit)

    rows = conn.execute(
        f"""
        SELECT {ts_col} AS ts_utc, open, high, low, close, volume, trade_count
        FROM (
            SELECT {ts_col}, open, high, low, close, volume, trade_count
            FROM {table}
            WHERE symbol = ? AND {ts_col} >= ? AND {ts_col} <= ?
            ORDER BY {ts_col} DESC
            LIMIT ?
        )
        ORDER BY ts_utc ASC
        """,
        (symbol, start_iso, end_iso, row_cap),
    ).fetchall()

    if not rows:
        return pd.DataFrame(columns=["ts_utc", "ts_vn", "open", "high", "low", "close", "volume", "trade_count"])

    df = pd.DataFrame(rows, columns=["ts_utc", "open", "high", "low", "close", "volume", "trade_count"])
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = df[col].astype(float)
    df["trade_count"] = df["trade_count"].astype(int)
    df["ts_vn"] = df["ts_utc"].map(to_vn_time)
    return resample_1m_candles(df, resample_min) if resample_min else df


def fetch_market_overview_table(conn, timeframe="1m", lookback_minutes=720, now_utc=None):
    """Build 5-coin overview table (Tab 1: Market Overview) handling missing data cleanly."""
    rows = []
    for coin in COINS:
        cdf = fetch_candles(conn, coin, timeframe=timeframe, lookback_minutes=lookback_minutes, now_utc=now_utc)
        fresh = fetch_db_freshness(conn, coin, timeframe=timeframe)
        if cdf.empty:
            rows.append({
                "symbol": coin, "latest_close": None, "pct_change": None,
                "volume": None, "trade_count": 0, "candle_count": 0,
                "latest_vn": format_vn_time(fresh["latest_candle_utc"]),
                "status": "Thiếu dữ liệu",
            })
        else:
            o0, c_last = float(cdf["open"].iloc[0]), float(cdf["close"].iloc[-1])
            pct = ((c_last - o0) / o0 * 100.0) if o0 else 0.0
            rows.append({
                "symbol": coin,
                "latest_close": round(c_last, 4),
                "pct_change": round(pct, 2),
                "volume": round(float(cdf["volume"].sum()), 4),
                "trade_count": int(cdf["trade_count"].sum()),
                "candle_count": int(len(cdf)),
                "latest_vn": format_vn_time(fresh["latest_candle_utc"]),
                "status": "Có dữ liệu",
            })
    return pd.DataFrame(rows)


def fetch_news(conn, symbol, lookback_minutes=1440, now_utc=None, limit=1000):
    if conn is None:
        return pd.DataFrame()
    now_dt = now_utc or datetime.now(timezone.utc)
    start_iso = (now_dt - timedelta(minutes=lookback_minutes)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    end_iso = (now_dt + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    rows = conn.execute(
        """
        SELECT n.news_key, n.source, n.headline, n.summary, n.url,
               n.published_at, n.updated_at, n.scored_at,
               n.label, n.p_positive, n.p_neutral, n.p_negative, n.model_id,
               (SELECT GROUP_CONCAT(ns2.symbol, ', ')
                FROM news_symbols ns2 WHERE ns2.news_key = n.news_key) AS all_symbols
        FROM news n
        JOIN news_symbols ns USING (news_key)
        WHERE ns.symbol = ? AND n.published_at >= ? AND n.published_at <= ?
        ORDER BY n.published_at DESC
        LIMIT ?
        """,
        (symbol, start_iso, end_iso, int(limit)),
    ).fetchall()

    cols = [
        "news_key", "source", "headline", "summary", "url",
        "published_at", "updated_at", "scored_at",
        "label", "p_positive", "p_neutral", "p_negative", "model_id", "all_symbols",
    ]
    if not rows:
        return pd.DataFrame(columns=cols + ["published_vn", "confidence", "net_sentiment", "coin_in_text"])

    df = pd.DataFrame(rows, columns=cols)
    df["published_vn"] = df["published_at"].map(to_vn_time)
    df["confidence"] = df.apply(lambda r: float(r[f"p_{r['label']}"]), axis=1)
    df["net_sentiment"] = df["p_positive"].astype(float) - df["p_negative"].astype(float)
    df["coin_in_text"] = df.apply(
        lambda r: symbol in news_collect.tag_coins(f"{r['headline'] or ''} {r['summary'] or ''}", extra=()), axis=1
    )
    return df


def filter_news_df(news_df, label_filter="all", min_confidence=0.0, text_verified_only=False):
    if news_df is None or news_df.empty:
        return news_df
    out = news_df[news_df["confidence"] >= float(min_confidence)]
    if label_filter and label_filter != "all":
        out = out[out["label"] == label_filter]
    if text_verified_only and "coin_in_text" in out.columns:
        out = out[out["coin_in_text"] == True]
    return out.reset_index(drop=True)


def fetch_db_freshness(conn, symbol, timeframe="1m"):
    if conn is None:
        return {"latest_candle_utc": None, "latest_news_utc": None, "latest_scored_utc": None}
    table, ts_col, _, _ = TIMEFRAME_CONFIG.get(timeframe, ("candles", "minute_start_utc", "1 phút", None))
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    c_ts = None
    if table in tables:
        row = conn.execute(f"SELECT MAX({ts_col}) FROM {table} WHERE symbol = ?", (symbol,)).fetchone()
        c_ts = row[0] if row else None
    n_row = conn.execute(
        """
        SELECT MAX(n.published_at), MAX(n.scored_at)
        FROM news n JOIN news_symbols ns USING (news_key)
        WHERE ns.symbol = ?
        """,
        (symbol,),
    ).fetchone()
    return {
        "latest_candle_utc": c_ts,
        "latest_news_utc": n_row[0] if n_row else None,
        "latest_scored_utc": n_row[1] if n_row else None,
    }


def summarize_sentiment(news_df):
    if news_df is None or news_df.empty:
        return {
            "has_data": False,
            "status_text": "Thiếu dữ liệu (chưa có tin trong khoảng đã chọn)",
            "count": 0, "net_score": None, "weighted_index": None,
            "counts": {"positive": 0, "neutral": 0, "negative": 0},
        }
    counts = {lbl: int((news_df["label"] == lbl).sum()) for lbl in ("positive", "neutral", "negative")}
    nets = news_df["p_positive"].astype(float) - news_df["p_negative"].astype(float)
    confs = news_df["confidence"].astype(float)
    net = float(nets.mean())
    w_idx = float((nets * confs).sum() / confs.sum()) if confs.sum() > 0 else net
    dominant = max(counts, key=lambda k: counts[k])
    return {
        "has_data": True,
        "status_text": f"{LABEL_VI[dominant]} ({len(news_df)} tin)",
        "count": int(len(news_df)),
        "net_score": round(net, 4),
        "weighted_index": round(w_idx, 4),
        "counts": counts,
    }


def fetch_cross_coin_sentiment(conn, lookback_minutes=10080, min_confidence=0.0, now_utc=None, text_verified_only=True):
    if conn is None:
        return pd.DataFrame()
    now_dt = now_utc or datetime.now(timezone.utc)
    start_iso = (now_dt - timedelta(minutes=lookback_minutes)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    end_iso = (now_dt + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    raw = conn.execute(
        """
        SELECT ns.symbol, n.label, n.p_positive, n.p_neutral, n.p_negative, n.headline, n.summary
        FROM news n JOIN news_symbols ns USING (news_key)
        WHERE n.published_at >= ? AND n.published_at <= ?
        """,
        (start_iso, end_iso),
    ).fetchall()

    by_coin = {c: [] for c in COINS}
    for sym, lbl, p_pos, p_neu, p_neg, hl, summ in raw:
        conf = max(float(p_pos), float(p_neu), float(p_neg))
        if sym not in by_coin or conf < float(min_confidence):
            continue
        if text_verified_only and sym not in news_collect.tag_coins(f"{hl or ''} {summ or ''}", extra=()):
            continue
        by_coin[sym].append((lbl, float(p_pos), float(p_neu), float(p_neg), conf))

    records = []
    for coin in COINS:
        items = by_coin[coin]
        if not items:
            records.append({
                "symbol": coin, "total": 0, "positive": 0, "neutral": 0, "negative": 0,
                "net_score": None, "weighted_index": None, "avg_confidence": None, "status": "Thiếu dữ liệu",
            })
            continue
        pos = sum(1 for x in items if x[0] == "positive")
        neu = sum(1 for x in items if x[0] == "neutral")
        neg = sum(1 for x in items if x[0] == "negative")
        nets = [x[1] - x[3] for x in items]
        confs = [x[4] for x in items]
        net_mean = sum(nets) / len(nets)
        w_idx = sum(n * c for n, c in zip(nets, confs)) / sum(confs)
        dom = "Tích cực" if w_idx > 0.08 else ("Tiêu cực" if w_idx < -0.08 else "Cân bằng / Trung tính")
        records.append({
            "symbol": coin, "total": len(items), "positive": pos, "neutral": neu, "negative": neg,
            "net_score": round(net_mean, 4), "weighted_index": round(w_idx, 4),
            "avg_confidence": round(sum(confs) / len(confs), 4), "status": dom,
        })
    return pd.DataFrame(records)


def fetch_source_sentiment(conn, lookback_minutes=10080, min_confidence=0.0, now_utc=None):
    if conn is None:
        return pd.DataFrame()
    now_dt = now_utc or datetime.now(timezone.utc)
    start_iso = (now_dt - timedelta(minutes=lookback_minutes)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    end_iso = (now_dt + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    rows = conn.execute(
        "SELECT source, label, p_positive, p_neutral, p_negative FROM news WHERE published_at >= ? AND published_at <= ?",
        (start_iso, end_iso),
    ).fetchall()

    grouped = {}
    for src, lbl, p_pos, p_neu, p_neg in rows:
        conf = max(float(p_pos), float(p_neu), float(p_neg))
        if conf < float(min_confidence):
            continue
        grouped.setdefault(src, []).append((lbl, float(p_pos) - float(p_neg), conf))

    out = []
    for src, items in sorted(grouped.items(), key=lambda kv: -len(kv[1])):
        tot = len(items)
        pos = sum(1 for x in items if x[0] == "positive")
        neu = sum(1 for x in items if x[0] == "neutral")
        neg = sum(1 for x in items if x[0] == "negative")
        out.append({
            "source": src, "total": tot, "positive": pos, "neutral": neu, "negative": neg,
            "pos_pct": round(pos / tot * 100.0, 1), "neu_pct": round(neu / tot * 100.0, 1),
            "neg_pct": round(neg / tot * 100.0, 1),
            "net_score": round(sum(x[1] for x in items) / tot, 4),
            "avg_confidence": round(sum(x[2] for x in items) / tot, 4),
        })
    return pd.DataFrame(out)


def fetch_event_study_df(conn, lookback_minutes=43200, min_confidence=0.0, now_utc=None, text_verified_only=True, max_lag_seconds=300):
    """Shared zero-look-ahead event study query matching experiments/price_impact.py 100% identically."""
    if conn is None:
        return pd.DataFrame()
    now_dt = now_utc or datetime.now(timezone.utc)
    start_iso = (now_dt - timedelta(minutes=lookback_minutes)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    candle_index = load_candle_index_from_conn(conn)
    n_rows = conn.execute(
        """
        SELECT n.news_key, ns.symbol, n.source, n.published_at, n.label,
               n.p_positive, n.p_neutral, n.p_negative, n.headline, n.summary, n.url
        FROM news n JOIN news_symbols ns USING (news_key)
        WHERE n.published_at >= ?
        ORDER BY n.published_at DESC
        """,
        (start_iso,),
    ).fetchall()

    events = []
    for nkey, sym, src, pub_s, lbl, p_pos, p_neu, p_neg, head, summ, url in n_rows:
        conf = max(float(p_pos), float(p_neu), float(p_neg))
        if conf < float(min_confidence):
            continue
        in_text = sym in news_collect.tag_coins(f"{head or ''} {summ or ''}", extra=())
        if text_verified_only and not in_text:
            continue
        aligned = align_event_metrics(candle_index, sym, pub_s, horizons=(5, 15, 30, 60), max_lag_seconds=max_lag_seconds)
        if aligned["p0"] is None:
            continue
        events.append({
            "news_key": nkey, "symbol": sym, "source": src, "coin_in_text": in_text,
            "published_at": pub_s, "published_vn": format_vn_time(pub_s),
            "headline": head, "summary": summ, "url": url, "label": lbl,
            "confidence": round(conf, 4),
            "net_sentiment": round(float(p_pos) - float(p_neg), 4),
            **aligned,
        })
    return pd.DataFrame(events)


def fetch_single_event_window(conn, symbol, published_at_iso, pre_minutes=30, post_minutes=60):
    """Fetch exact 1m candles in [t0 - pre, t0 + post] + alignment diagnostics for single-article inspector."""
    if conn is None:
        return pd.DataFrame(), {}
    t0 = parse_utc(published_at_iso)
    start_iso = (t0 - timedelta(minutes=pre_minutes + 5)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    end_iso = (t0 + timedelta(minutes=post_minutes + 5)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    rows = conn.execute(
        """
        SELECT minute_start_utc, open, high, low, close, volume, trade_count
        FROM candles
        WHERE symbol = ? AND minute_start_utc >= ? AND minute_start_utc <= ?
        ORDER BY minute_start_utc ASC
        """,
        (symbol, start_iso, end_iso),
    ).fetchall()

    candle_index = load_candle_index_from_conn(conn)
    aligned = align_event_metrics(candle_index, symbol, published_at_iso, horizons=(5, 15, 30, 60), max_lag_seconds=300)

    if not rows:
        return pd.DataFrame(), aligned
    df = pd.DataFrame(rows, columns=["ts_utc", "open", "high", "low", "close", "volume", "trade_count"])
    for c in ("open", "high", "low", "close", "volume"):
        df[c] = df[c].astype(float)
    df["ts_vn"] = df["ts_utc"].map(to_vn_time)
    return df, aligned


UP, DOWN, FLAT = "#26a69a", "#ef5350", "#787b86"


def chart_time(ts):
    """Seconds for the chart, which has no time zones: UTC shifted so that it reads as Vietnam time."""
    ts = pd.to_datetime(ts, utc=True)
    ts = ts.dt.tz_localize(None) if isinstance(ts, pd.Series) else ts.tz_localize(None)
    return (ts - pd.Timestamp(0)) // pd.Timedelta(seconds=1) + 7 * 3600


def _points(times, **columns):
    return pd.DataFrame({"time": times, **columns}).dropna().to_dict("records")


def format_price(price):
    return f"${price:,.{2 if price >= 50 else 4}f}"


def _candle_series(candles_df, symbol):
    """Price and volume series; prices under 50 USD need more decimals."""
    c, t = candles_df, chart_time(candles_df["ts_vn"])
    digits = 2 if c["close"].iloc[-1] >= 50 else 4
    color = {"upColor": UP, "downColor": DOWN, "wickUpColor": UP, "wickDownColor": DOWN, "borderVisible": False}
    return [
        {"type": "Candlestick", "name": f"{symbol}/USD", "pane": 0, "data": _points(t, open=c["open"], high=c["high"], low=c["low"], close=c["close"]),
         "options": {**color, "priceFormat": {"type": "price", "precision": digits, "minMove": 10 ** -digits}}},
        {"type": "Histogram", "name": "Khối lượng", "pane": 1, "options": {"priceFormat": {"type": "volume"}, "color": FLAT, "priceLineVisible": False},
         "data": _points(t, value=c["volume"], color=[(UP if up else DOWN) + "99" for up in c["close"] >= c["open"]])},
    ]


def single_event_chart(candles_df, event_row, aligned):
    """[-30m, +60m] price and volume around one article, with t0 and the closed candles that were used."""
    if candles_df is None or candles_df.empty:
        return None
    sym, times = event_row["symbol"], chart_time(candles_df["ts_vn"])
    marks = [(event_row["published_at"], "t₀", DOWN, "arrowDown", "aboveBar")]
    if aligned.get("p0_candle_start") and aligned.get("p0") is not None:
        marks.append((aligned["p0_candle_start"], "P₀", "#2962ff", "circle", "belowBar"))
    for h in (5, 15, 30, 60):
        if aligned.get(f"p_{h}m_candle_start") and aligned.get(f"p_{h}m") is not None:
            marks.append((aligned[f"p_{h}m_candle_start"], f"+{h}m", "#2962ff", "circle", "belowBar"))
    markers = [{"time": int(times[times <= chart_time(ts)].max()), "text": text, "color": color, "shape": shape, "position": position}
               for ts, text, color, shape, position in marks if (times <= chart_time(ts)).any()]
    return {"id": f"{event_row.get('news_key')}-{sym}", "title": f"{sym}/USD quanh thời điểm công bố tin t₀ (UTC+7)", "height": 520, "fit": True, "stretch": [7, 3],
            "series": _candle_series(candles_df, sym), "markers": sorted(markers, key=lambda m: m["time"]), "notes": {}}


def fetch_system_monitoring_snapshot(conn, db_path=DEFAULT_DB):
    """Gather live DB stats, DLQ counts, Docker status, and saved benchmark/latency JSONs for Tab 4."""
    snap = {
        "db_exists": conn is not None,
        "db_size_mb": round(Path(db_path).stat().st_size / (1024 * 1024), 2) if Path(db_path).exists() else 0.0,
        "table_counts": {},
        "coin_table": [],
        "redpanda_online": False,
        "flink_online": False,
        "dlq_counts": {},
        "latency_stages": [],
        "load_summary": [],
        "fault_tolerance": None,
        "live_docker_load": None,
        "live_docker_ft": None,
        "continuous_monitor": None,
    }
    for host_port, key in [(19092, "redpanda_online"), (8081, "flink_online")]:
        try:
            with socket.create_connection(("127.0.0.1", host_port), timeout=0.4):
                snap[key] = True
        except OSError:
            snap[key] = False

    data_dir = Path(db_path).parent
    for dlq_name in ("sentiment_dlq.jsonl", "writer_dlq.jsonl"):
        p = data_dir / dlq_name
        snap["dlq_counts"][dlq_name] = len([l for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]) if p.exists() else 0

    if conn is not None:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        for tbl in ("candles_1s", "candles_5s", "candles", "news", "news_symbols"):
            snap["table_counts"][tbl] = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0] if tbl in tables else 0
        for coin in COINS:
            c1s = conn.execute("SELECT COUNT(*) FROM candles_1s WHERE symbol=?", (coin,)).fetchone()[0] if "candles_1s" in tables else 0
            c5s = conn.execute("SELECT COUNT(*) FROM candles_5s WHERE symbol=?", (coin,)).fetchone()[0] if "candles_5s" in tables else 0
            c1m, max_c = conn.execute("SELECT COUNT(*), MAX(minute_start_utc) FROM candles WHERE symbol=?", (coin,)).fetchone()
            nc = conn.execute("SELECT COUNT(*) FROM news_symbols WHERE symbol=?", (coin,)).fetchone()[0]
            snap["coin_table"].append({
                "Coin": coin, "Nến 1s": c1s, "Nến 5s": c5s, "Nến 1m": c1m,
                "Liên kết tin": nc, "Nến 1m mới nhất (UTC+7)": format_vn_time(max_c),
            })

    for fname, dest_key, inner_key in [
        ("bigdata_latency_stages.json", "latency_stages", "stages"),
        ("bigdata_benchmark_results.json", "load_summary", "summary_by_rate"),
        ("bigdata_fault_tolerance.json", "fault_tolerance", None),
        ("bigdata_live_docker_benchmark.json", "live_docker_load", None),
        ("bigdata_live_docker_fault_tolerance.json", "live_docker_ft", None),
        ("continuous_streaming_summary.json", "continuous_monitor", None),
    ]:
        p = EVIDENCE_DIR / fname
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            snap[dest_key] = obj.get(inner_key, []) if inner_key else obj
    return snap


def load_json_evidence(filename):
    p = EVIDENCE_DIR / filename
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def build_cross_coin_figure(cross_df):
    fig = make_subplots(
        rows=1, cols=2,
        subplot_titles=("Phân bố số lượng tin theo Nhãn giữa 5 Coin", "Chỉ số Sentiment có trọng số độ tin cậy [-1, +1]"),
        horizontal_spacing=0.12,
    )
    if cross_df is not None and not cross_df.empty:
        for lbl, vi_name in [("positive", "Tích cực"), ("neutral", "Trung lập"), ("negative", "Tiêu cực")]:
            fig.add_trace(go.Bar(x=cross_df["symbol"], y=cross_df[lbl], name=vi_name, marker_color=LABEL_COLORS[lbl]), row=1, col=1)
        has_w = cross_df.dropna(subset=["weighted_index"])
        if not has_w.empty:
            w_colors = ["#16a34a" if v > 0 else "#dc2626" for v in has_w["weighted_index"]]
            fig.add_trace(
                go.Bar(
                    x=has_w["symbol"], y=has_w["weighted_index"], name="Weighted Sentiment",
                    marker_color=w_colors, showlegend=False,
                    text=[f"{v:+.3f}" for v in has_w["weighted_index"]], textposition="outside",
                ),
                row=1, col=2,
            )
    fig.add_hline(y=0.0, line_dash="dot", line_color="#64748b", row=1, col=2)
    fig.update_layout(barmode="stack", height=380, template="plotly_white", margin={"l": 35, "r": 25, "t": 50, "b": 35})
    fig.update_yaxes(title_text="Số bài báo", row=1, col=1)
    fig.update_yaxes(title_text="Weighted Index", range=[-1.0, 1.0], row=1, col=2)
    return fig


def build_source_bias_figure(source_df):
    fig = go.Figure()
    if source_df is not None and not source_df.empty:
        for col_pct, lbl, vi_name in [("pos_pct", "positive", "Tích cực (%)"), ("neu_pct", "neutral", "Trung lập (%)"), ("neg_pct", "negative", "Tiêu cực (%)")]:
            fig.add_trace(
                go.Bar(
                    y=source_df["source"], x=source_df[col_pct], name=vi_name, orientation="h",
                    marker_color=LABEL_COLORS[lbl],
                    text=[f"{v:.0f}%" if v >= 10 else "" for v in source_df[col_pct]], textposition="inside",
                )
            )
    fig.update_layout(
        barmode="stack", height=310, template="plotly_white",
        title="Tỷ trọng sắc thái tin tức (%) theo từng nguồn báo chí RSS",
        xaxis_title="Tỷ lệ (%)", margin={"l": 35, "r": 25, "t": 45, "b": 35},
    )
    return fig


def build_event_scatter_figure(events_df, horizon_min=15, use_ar=False):
    col = f"ar_{int(horizon_min)}m_pct" if use_ar else f"ret_{int(horizon_min)}m_pct"
    ylab = f"Lợi suất vượt BTC AR(+{horizon_min}m) (%)" if use_ar else f"Lợi suất R(+{horizon_min}m) (%)"
    fig = go.Figure()
    if events_df is not None and not events_df.empty and col in events_df.columns:
        valid = events_df.dropna(subset=[col])
        for coin in COINS:
            sub = valid[valid["symbol"] == coin]
            if sub.empty:
                continue
            fig.add_trace(
                go.Scatter(
                    x=sub["net_sentiment"], y=sub[col], mode="markers", name=coin,
                    marker={"size": 8 + sub["confidence"] * 8, "color": COIN_COLORS.get(coin, "#2563eb"), "opacity": 0.82, "line": {"width": 1, "color": "#ffffff"}},
                    text=sub["headline"], customdata=sub[["source", "published_vn", "confidence"]],
                    hovertemplate=(
                        "<b>[%{fullData.name}] %{text}</b><br>"
                        "Nguồn: %{customdata[0]} · %{customdata[1]}<br>"
                        "Net Sentiment: %{x:+.3f} (Độ tin cậy: %{customdata[2]:.0%})<br>"
                        f"{ylab}: <b>%{{y:+.3f}}%</b><extra></extra>"
                    ),
                )
            )
    fig.add_hline(y=0.0, line_dash="dash", line_color="#94a3b8")
    fig.add_vline(x=0.0, line_dash="dash", line_color="#94a3b8")
    fig.update_layout(
        height=410, template="plotly_white",
        title=f"Event Study (Zero-Look-Ahead): Điểm Sentiment ròng vs {ylab}",
        xaxis_title="Điểm Sentiment ròng FinBERT (p_positive − p_negative)",
        yaxis_title=ylab, xaxis={"range": [-1.05, 1.05]}, margin={"l": 40, "r": 25, "t": 48, "b": 40},
    )
    return fig


def build_sentiment_timeline(news_df, bucket_minutes=60):
    if news_df is None or news_df.empty:
        return pd.DataFrame(columns=["bucket_vn", "net_score", "article_count"])
    work = news_df.copy()
    work["net"] = work["p_positive"].astype(float) - work["p_negative"].astype(float)
    utc_dts = pd.to_datetime(work["published_at"], utc=True)
    work["_b_utc"] = utc_dts.dt.floor(f"{int(bucket_minutes)}min")
    agg = (
        work.groupby("_b_utc", as_index=False)
        .agg(net_score=("net", "mean"), article_count=("news_key", "count"))
        .sort_values("_b_utc")
    )
    agg["bucket_vn"] = agg["_b_utc"].dt.strftime("%Y-%m-%dT%H:%M:%S.000000Z").map(to_vn_time)
    return agg[["bucket_vn", "net_score", "article_count"]]


def detect_alerts(candles_df, news_df, freshness, symbol, timeframe="1m", now_utc=None):
    alerts = []
    now_dt = now_utc or datetime.now(timezone.utc)
    latest_c = freshness.get("latest_candle_utc") if freshness else None
    stale_limit_min = 65 if timeframe in ("1h", "4h", "1d") else 35 if timeframe == "30m" else (20 if timeframe == "15m" else 5)
    if not latest_c:
        alerts.append({"level": "warning", "message": f"Chưa có dữ liệu nến `{timeframe}` cho **{symbol}** trong SQLite."})
    else:
        c_dt = datetime.fromisoformat(latest_c.replace("Z", "+00:00")).astimezone(timezone.utc)
        lag_min = (now_dt - c_dt).total_seconds() / 60.0
        if lag_min > stale_limit_min:
            alerts.append({
                "level": "warning",
                "message": f"**Dữ liệu giá chậm cập nhật**: nến `{timeframe}` mới nhất của **{symbol}** cách đây `{lag_min:.1f} phút`.",
            })
    if candles_df is not None and not candles_df.empty:
        last = candles_df.iloc[-1]
        bar_move_pct = ((last["close"] - last["open"]) / last["open"] * 100.0) if last["open"] else 0.0
        if abs(bar_move_pct) >= {"4h": 2.0, "1d": 4.0}.get(timeframe, 0.8):
            direction = "tăng mạnh" if bar_move_pct > 0 else "giảm mạnh"
            alerts.append({
                "level": "error" if bar_move_pct < 0 else "info",
                "message": f"**Cảnh báo biến động giá**: nến `{timeframe}` gần nhất của **{symbol}** {direction} `{bar_move_pct:+.2f}%` (`${last['open']:,.4f}` → `${last['close']:,.4f}`).",
            })
        if len(candles_df) >= 10:
            med_vol = float(candles_df["volume"].iloc[:-1].median())
            if med_vol > 0 and last["volume"] >= 3.0 * med_vol:
                alerts.append({
                    "level": "warning",
                    "message": f"**Cảnh báo đột biến khối lượng**: nến gần nhất khớp `{last['volume']:,.4f} {symbol}` (gấp `{last['volume'] / med_vol:.1f}×` trung vị).",
                })
    if news_df is not None and not news_df.empty:
        newest = news_df.iloc[0]
        if newest["label"] in ("positive", "negative") and float(newest["confidence"]) >= 0.85:
            tag = "TÍCH CỰC" if newest["label"] == "positive" else "TIÊU CỰC"
            alerts.append({
                "level": "info" if newest["label"] == "positive" else "warning",
                "message": f"**Tín hiệu tin tức {tag} độ tin cậy cao ({newest['confidence']:.0%})**: *{newest['headline']}* (`{newest['source']}`).",
            })
    return alerts


SIGNAL_TEXT = {1: "🟢 Nghiêng tăng", 0: "⚪ Chưa rõ", -1: "🔴 Nghiêng giảm"}


def compute_signal(candles_15m, news_df, as_of):
    """Rule-based reference signal from closed 15m candles and the last 24h of news; None when candles are missing.

    Trend (EMA9 vs EMA21), RSI(14) and news each vote -1/0/+1; two votes in the same direction are needed.
    """
    if candles_15m.empty:
        return None
    starts = pd.to_datetime(candles_15m["ts_utc"], utc=True)
    closed = candles_15m[starts + pd.Timedelta(minutes=15) <= as_of].tail(22)
    starts = starts.loc[closed.index]
    if len(closed) < 22 or starts.iloc[-1] - starts.iloc[0] != pd.Timedelta(minutes=15 * 21):
        return None  # too short, or a gap inside the window would distort the indicators

    close = closed["close"]
    ema9, ema21 = (close.ewm(span=n, adjust=False).mean().iloc[-1] for n in (9, 21))
    trend = int(ema9 > ema21) - int(ema9 < ema21)
    delta = close.diff().tail(14)
    gain, loss = delta.clip(lower=0).sum(), -delta.clip(upper=0).sum()
    rsi = 100.0 * gain / (gain + loss) if gain + loss else 50.0
    rsi_vote = 1 if rsi < 30 else -1 if rsi > 70 else 0

    if not news_df.empty:
        published = pd.to_datetime(news_df["published_at"], utc=True)
        news_df = news_df[(published <= as_of) & (published > as_of - pd.Timedelta(hours=24)) & news_df["coin_in_text"]]
    index = summarize_sentiment(news_df)["weighted_index"]
    news_vote = 0 if index is None else 1 if index > 0.2 else -1 if index < -0.2 else 0

    score = trend + rsi_vote + news_vote
    return {
        "direction": 1 if score >= 2 else -1 if score <= -2 else 0,
        "trend": trend, "rsi": round(float(rsi), 1), "rsi_vote": rsi_vote,
        "news_index": index, "news_count": len(news_df), "news_vote": news_vote,
    }


def fetch_signal(conn, symbol, as_of=None):
    """Signal at `as_of`, by default the close of the coin's newest 1m candle. Returns (as_of, signal)."""
    if as_of is None:
        latest = fetch_db_freshness(conn, symbol)["latest_candle_utc"]
        if not latest:
            return None, None
        as_of = parse_utc(latest) + timedelta(minutes=1)
    candles = fetch_candles(conn, symbol, timeframe="15m", lookback_minutes=420, now_utc=as_of)
    return as_of, compute_signal(candles, fetch_news(conn, symbol, now_utc=as_of), as_of)


def _numeric_candles(records, ts_col):
    df = pd.DataFrame(records)
    df["start"] = pd.to_datetime(df[ts_col], utc=True)
    return df.astype({c: float for c in ("high", "low", "close")})[["symbol", "start", "high", "low", "close"]]


def _kraken_rows(coin, interval, attempts=3, **options):
    """Up to 720 candles of one coin; raises one of KRAKEN_ERRORS after the last attempt."""
    for attempt in range(attempts):
        try:
            return backfill_ohlc.fetch_pair_ohlc(coin, backfill_ohlc.PAIR_BY_SYM[coin], interval=interval, **options)
        except KRAKEN_ERRORS:
            if attempt == attempts - 1:
                raise
            time.sleep(1.5 * (attempt + 1))  # public limit is about one call per second


def fetch_kraken_candles(interval):
    """The last 720 closed candles of every coin, straight from Kraken.

    SQLite cannot feed the forecasts: they look back up to 3 unbroken days, and its candles have gaps between sessions.
    """
    return _numeric_candles([r for coin in COINS for r in _kraken_rows(coin, interval)], "minute_start_utc")


def fetch_kraken_history(symbol, timeframe):
    """Complete candles for the price chart, the forming one included, and the time they were read."""
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    df = pd.DataFrame(_kraken_rows(symbol, TIMEFRAME_CONFIG[timeframe][3] or 1, include_open=True)).rename(columns={"minute_start_utc": "ts_utc"})
    df = df.astype({c: float for c in ("open", "high", "low", "close", "volume")})
    df["ts_vn"] = df["ts_utc"].map(to_vn_time)
    return df[["ts_utc", "ts_vn", "open", "high", "low", "close", "volume", "trade_count"]], read_at


def add_live_seconds(conn, history, read_at, symbol, timeframe):
    """Move the last candle on with the 1s candles Flink wrote since `history` was read, so it grows between Kraken reads."""
    if conn is None or not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'candles_1s'").fetchone():
        return history
    rows = conn.execute("SELECT window_start_utc, open, high, low, close, volume, trade_count FROM candles_1s "
                        "WHERE symbol = ? AND window_start_utc >= ? ORDER BY window_start_utc", (symbol, read_at)).fetchall()
    if not rows:
        return history
    live = pd.DataFrame(rows, columns=["ts_utc", "open", "high", "low", "close", "volume", "trade_count"])
    live = live.astype({c: float for c in ("open", "high", "low", "close", "volume")})
    return resample_1m_candles(pd.concat([history.drop(columns="ts_vn"), live], ignore_index=True), TIMEFRAME_CONFIG[timeframe][3] or 1)


def forecast_volatility(model, minutes, quarters):
    """Up to 1 hour ahead from 1m candles, further from 15m candles.

    The 1m candles cover 12 h; older 15m candles, each placed on its last minute, extend them to the 24 h the model looks back.
    Those forecasts are kept only where the last hour is made of real 1m candles.
    """
    older = quarters.assign(start=quarters["start"] + pd.Timedelta(minutes=14))
    first = older["symbol"].map(minutes.groupby("symbol")["start"].min())
    near = volatility_now.forecast(model, pd.concat([older[older["start"] < first], minutes], ignore_index=True), "minutes")
    if not near.empty:
        near = near[near["time"] >= minutes.groupby("symbol")["start"].min().max() + pd.Timedelta(hours=1)]
    return pd.concat([near, volatility_now.forecast(model, quarters, "hours")], ignore_index=True)


def load_volatility_model():
    """Trained models, or None when they are missing or were saved by an incompatible scikit-learn."""
    try:
        return joblib.load(VOLATILITY_MODEL)
    except (OSError, ValueError, AttributeError, ImportError, KeyError):
        return None


def volatility_chart(forecast_df, symbol, horizon):
    d = forecast_df[(forecast_df["symbol"] == symbol) & (forecast_df["horizon"] == horizon)].sort_values("time")
    t, line = chart_time(d["time"]), {"lineType": 2, "priceLineVisible": False, "priceFormat": {"type": "price", "precision": 2, "minMove": 0.01}}
    return {
        "id": f"{symbol}-{horizon}", "title": f"{symbol} · biên độ giá (%)", "height": 400, "fit": True, "markers": [], "notes": {},
        "series": [
            {"type": "Line", "name": "HAR-GBDT dự báo", "unit": "%", "pane": 0, "data": _points(t, value=d["forecast"]), "options": {**line, "color": COIN_COLORS[symbol], "lineWidth": 3, "lastPriceAnimation": 1}},
            {"type": "Line", "name": "Thực tế", "unit": "%", "pane": 0, "data": _points(t, value=d["actual"]), "options": {**line, "color": "#9598a1", "lineWidth": 2, "lastValueVisible": False}},
        ],
    }


INDICATORS = ["EMA 9/21", "SMA 50/200", "Bollinger (20, 2)", "VWAP (ngày)", "RSI (14)", "MACD (12, 26, 9)"]


def indicator_lines(c, chosen):
    """[(pane, name, colour, values, extra)] for the chosen indicators; None marks values that do not have enough candles yet."""
    close, out = c["close"], []
    ema = lambda x, n: x.ewm(span=n, adjust=False, min_periods=n).mean()
    if "EMA 9/21" in chosen:
        out += [("price", f"EMA {n}", color, ema(close, n), {}) for n, color in ((9, "#2962ff"), (21, "#ff9800"))]
    if "SMA 50/200" in chosen:
        out += [("price", f"SMA {n}", color, close.rolling(n).mean(), {}) for n, color in ((50, "#ab47bc"), (200, "#f06292"))]
    if "Bollinger (20, 2)" in chosen:
        mid, dev = close.rolling(20).mean(), close.rolling(20).std(ddof=0)
        out += [("price", name, "#26c6da", line, {"lineWidth": 1}) for name, line in (("BB trên", mid + 2 * dev), ("BB giữa", mid), ("BB dưới", mid - 2 * dev))]
    if "VWAP (ngày)" in chosen:
        day, typical = c["ts_utc"].str[:10], (c["high"] + c["low"] + close) / 3
        vwap = (typical * c["volume"]).groupby(day).cumsum() / c["volume"].groupby(day).cumsum()
        out.append(("price", "VWAP", "#fdd835", vwap.where(day != day.iloc[0]), {}))  # the first day may be cut off
    if "RSI (14)" in chosen:  # same formula as compute_signal
        delta = close.diff()
        gain, loss = delta.clip(lower=0).rolling(14).sum(), -delta.clip(upper=0).rolling(14).sum()
        out.append(("rsi", "RSI 14", "#7e57c2", (100 * gain / (gain + loss)).where(gain + loss > 0), {}))
    if "MACD (12, 26, 9)" in chosen:
        macd = ema(close, 12) - ema(close, 26)
        signal = macd.ewm(span=9, adjust=False, min_periods=9).mean()
        out += [("macd", "Histogram", FLAT, macd - signal, {"histogram": True}), ("macd", "MACD", "#2962ff", macd, {}), ("macd", "Signal", "#ff9800", signal, {})]
    return out


def price_chart(candles_df, news_df, symbol, timeframe="1m", sentiment_bucket_min=60, indicators=(), since=None):
    """Candles with news marks, volume, and the net sentiment of the time bucket each candle belongs to (no bar = no news, not zero).

    Indicators are computed on every candle given, then only candles from `since` (UTC) on are shown.
    """
    if candles_df.empty:
        return None
    lines = indicator_lines(candles_df.reset_index(drop=True), indicators)
    candles_df = candles_df.reset_index(drop=True)
    if since is not None:
        candles_df = candles_df[pd.to_datetime(candles_df["ts_utc"], utc=True) >= since]
        if candles_df.empty:
            return None
    series, times = _candle_series(candles_df, symbol), chart_time(candles_df["ts_vn"])
    markers, notes = [], {}
    if not news_df.empty:
        news = news_df.assign(at=chart_time(news_df["published_vn"]))
        news = news[news["at"] >= times.iloc[0]]
        news["at"] = times.values[times.searchsorted(news["at"], side="right") - 1]  # the candle that contains the article
        style = {"positive": (UP, "arrowUp", "belowBar"), "negative": (DOWN, "arrowDown", "aboveBar"), "neutral": (FLAT, "circle", "aboveBar")}
        for (at, label), g in news.groupby(["at", "label"]):
            color, shape, position = style[label]
            key = f"{at}-{label}"
            markers.append({"time": int(at), "id": key, "color": color, "shape": shape, "position": position, "text": str(len(g)) if len(g) > 1 else ""})
            notes[key] = "\n".join(f"{r.published_vn:%H:%M %d/%m} · {LABEL_VI[label]} {r.confidence:.0%}\n{r.headline}" for r in g.head(4).itertuples()) + (f"\n… và {len(g) - 4} tin khác" if len(g) > 4 else "")
    bucket = max(sentiment_bucket_min, TIMEFRAME_CONFIG[timeframe][3] or 1)  # a bucket shorter than the candle would lose news
    timeline = build_sentiment_timeline(news_df, bucket_minutes=bucket)
    if not timeline.empty:
        width = bucket * 60
        net = dict(zip(chart_time(timeline["bucket_vn"]), timeline["net_score"]))
        first = next(iter(net)) % width
        score = ((times - first) // width * width + first).map(net)
        color = [UP if v > 0.05 else DOWN if v < -0.05 else FLAT for v in score]
        series.append({"type": "Histogram", "name": "Sentiment FinBERT", "pane": 2, "data": _points(times, value=score, color=color),
                       "options": {"color": FLAT, "priceLineVisible": False, "lastValueVisible": False, "priceFormat": {"type": "price", "precision": 2, "minMove": 0.01}}})
    digits = series[0]["options"]["priceFormat"]
    panes = {"price": 0}
    for pane, name, color, values, extra in lines:
        shown = values.loc[candles_df.index].reset_index(drop=True)
        at = panes.setdefault(pane, max(x["pane"] for x in series) + 1)
        options = {"color": color, "lineWidth": 2, "priceLineVisible": False, "lastValueVisible": pane != "price", "crosshairMarkerVisible": False,
                   "priceFormat": {"type": "price", "precision": 1, "minMove": 0.1} if pane == "rsi" else digits,
                   **{k: v for k, v in extra.items() if k != "histogram"}}
        clock = times.reset_index(drop=True)
        if extra.get("histogram"):
            series.append({"type": "Histogram", "name": name, "pane": at, "options": options, "data": _points(clock, value=shown, color=[(UP if v >= 0 else DOWN) + "99" for v in shown])})
        else:
            series.append({"type": "Line", "name": name, "pane": at, "options": options, "data": _points(clock, value=shown), "levels": [30, 70] if pane == "rsi" else []})
    count = max(x["pane"] for x in series) + 1
    return {"id": f"{symbol}-{timeframe}-{'|'.join(indicators)}", "view": f"{symbol}-{timeframe}", "title": f"{symbol}/USD · {timeframe} · giờ Việt Nam", "draw": True,
            "height": 440 + 100 * (count - 1), "stretch": [440] + [100] * (count - 1), "seconds": timeframe in ("1s", "5s"), "series": series, "markers": markers, "notes": notes}
