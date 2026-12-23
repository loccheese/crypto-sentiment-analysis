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
    "1s": ("candles_1s", "window_start_utc", "1 giây (Flink)", None),
    "5s": ("candles_5s", "window_start_utc", "5 giây (Flink)", None),
    "1m": ("candles", "minute_start_utc", "1 phút (Flink)", None),
    "5m": ("candles", "minute_start_utc", "5 phút (ghép từ 1m)", 5),
    "15m": ("candles", "minute_start_utc", "15 phút (ghép từ 1m)", 15),
    "1h": ("candles", "minute_start_utc", "1 giờ (ghép từ 1m)", 60),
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
    """Aggregate 1m candles into exact 5m / 15m / 1h candles; empty intervals produce NO synthetic rows."""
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


def fetch_news(conn, symbol, lookback_minutes=1440, now_utc=None, limit=150):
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


def build_single_event_figure(candles_df, event_row, aligned):
    """Build detailed [-30m, +60m] Price & Volume figure for one selected article with t0 & matched candles."""
    sym = event_row["symbol"]
    t0_vn = to_vn_time(event_row["published_at"])
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.07, row_heights=[0.70, 0.30],
        subplot_titles=(
            f"Diễn biến giá {sym}/USD quanh thời điểm công bố tin t₀ (Giờ Việt Nam UTC+7)",
            "Khối lượng giao dịch 1 phút (nến vắt qua t₀ bị loại khỏi Volume Ratio ±15m)",
        ),
    )
    if candles_df is not None and not candles_df.empty:
        fig.add_trace(
            go.Candlestick(
                x=candles_df["ts_vn"], open=candles_df["open"], high=candles_df["high"],
                low=candles_df["low"], close=candles_df["close"], name=f"{sym}/USD (1m)",
                increasing_line_color="#16a34a", decreasing_line_color="#dc2626",
            ),
            row=1, col=1,
        )
        bar_colors = ["#16a34a" if c >= o else "#dc2626" for o, c in zip(candles_df["open"], candles_df["close"])]
        fig.add_trace(
            go.Bar(x=candles_df["ts_vn"], y=candles_df["volume"], name="Volume", marker_color=bar_colors, opacity=0.65),
            row=2, col=1,
        )

    # Mark exact selected closed candles (p0 and +5/+15/+30/+60m)
    marker_x, marker_y, marker_txt = [], [], []
    if aligned.get("p0_candle_start") and aligned.get("p0") is not None:
        marker_x.append(to_vn_time(aligned["p0_candle_start"]))
        marker_y.append(aligned["p0"])
        marker_txt.append(f"Gốc P₀ (đóng <= t₀, trễ {aligned['p0_lag_sec']}s)")
    for h in (5, 15, 30, 60):
        cs = aligned.get(f"p_{h}m_candle_start")
        ph = aligned.get(f"p_{h}m")
        ret = aligned.get(f"ret_{h}m_pct")
        if cs and ph is not None:
            marker_x.append(to_vn_time(cs))
            marker_y.append(ph)
            marker_txt.append(f"+{h}m: {ret:+.3f}%" if ret is not None else f"+{h}m")
    if marker_x:
        fig.add_trace(
            go.Scatter(
                x=marker_x, y=marker_y, mode="markers+text", text=marker_txt, textposition="top center",
                name="Nến đã đóng thực chọn",
                marker={"size": 11, "symbol": "star", "color": "#2563eb", "line": {"width": 1, "color": "#ffffff"}},
            ),
            row=1, col=1,
        )

    if t0_vn is not None:
        for row_i in (1, 2):
            fig.add_vline(x=t0_vn, line_dash="dash", line_color="#dc2626", line_width=2, row=row_i, col=1)

    fig.update_layout(height=540, xaxis_rangeslider_visible=False, template="plotly_white", margin={"l": 40, "r": 25, "t": 48, "b": 35})
    fig.update_yaxes(title_text="USD", row=1, col=1)
    fig.update_yaxes(title_text=sym, row=2, col=1)
    return fig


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
    stale_limit_min = 65 if timeframe == "1h" else (20 if timeframe == "15m" else 5)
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
        if abs(bar_move_pct) >= 0.8:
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


def fetch_kraken_candles(interval, attempts=3):
    """The last 720 closed candles of every coin, straight from Kraken; raises one of KRAKEN_ERRORS after the last attempt.

    SQLite cannot feed the forecasts: they look back up to 3 unbroken days, and its candles have gaps between sessions.
    """
    records = []
    for coin, pair in backfill_ohlc.PAIRS:
        for attempt in range(attempts):
            try:
                records += backfill_ohlc.fetch_pair_ohlc(coin, pair, interval=interval)
                break
            except KRAKEN_ERRORS:
                if attempt == attempts - 1:
                    raise
                time.sleep(1.5 * (attempt + 1))  # public limit is about one call per second
    return _numeric_candles(records, "minute_start_utc")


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


def build_volatility_figure(forecast_df, symbol, horizon):
    d = forecast_df[(forecast_df["symbol"] == symbol) & (forecast_df["horizon"] == horizon)].sort_values("time")
    x = d["time"].dt.tz_convert(VN_TZ)
    fig = go.Figure([
        go.Scatter(x=x, y=d["actual"], name="Thực tế", mode="lines", line={"color": "#94a3b8", "width": 1.5}, hovertemplate="%{y:.2f}%"),
        go.Scatter(x=x, y=d["forecast"], name="HAR-GBDT dự báo", mode="lines", line={"color": COIN_COLORS[symbol], "width": 2.5}, hovertemplate="%{y:.2f}%"),
        go.Scatter(x=x.tail(1), y=d["forecast"].tail(1), name="Dự báo mới nhất", mode="markers", marker={"color": "#dc2626", "size": 11}, hovertemplate="%{y:.2f}%"),
    ])
    fig.update_layout(
        height=380, template="plotly_white", hovermode="x unified", margin={"l": 40, "r": 25, "t": 40, "b": 35},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1},
        xaxis={"title": "Thời điểm dự báo (UTC+7)"}, yaxis={"title": "Biên độ giá (%)", "rangemode": "tozero"},
    )
    return fig


def build_price_volume_figure(candles_df, news_df, symbol, timeframe="1m", sentiment_bucket_min=60):
    _, _, tf_label, _ = TIMEFRAME_CONFIG.get(timeframe, ("candles", "minute_start_utc", timeframe, None))
    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.05, row_heights=[0.56, 0.22, 0.22],
        subplot_titles=(
            f"Giá {symbol}/USD — Khung nến {tf_label} (Giờ Việt Nam UTC+7)",
            "Khối lượng giao dịch",
            "Điểm Sentiment tổng hợp FinBERT (p_pos − p_neg; khoảng trống = thiếu tin, không gán 0)",
        ),
    )
    if candles_df is not None and not candles_df.empty:
        fig.add_trace(
            go.Candlestick(
                x=candles_df["ts_vn"], open=candles_df["open"], high=candles_df["high"],
                low=candles_df["low"], close=candles_df["close"], name=f"{symbol}/USD",
                increasing_line_color="#16a34a", decreasing_line_color="#dc2626",
            ),
            row=1, col=1,
        )
        bar_colors = ["#16a34a" if c >= o else "#dc2626" for o, c in zip(candles_df["open"], candles_df["close"])]
        fig.add_trace(go.Bar(x=candles_df["ts_vn"], y=candles_df["volume"], name="Volume", marker_color=bar_colors, opacity=0.65), row=2, col=1)
        if news_df is not None and not news_df.empty:
            y_anchor = float(candles_df["high"].max())
            for lbl in ("positive", "neutral", "negative"):
                sub = news_df[news_df["label"] == lbl]
                if sub.empty:
                    continue
                fig.add_trace(
                    go.Scatter(
                        x=sub["published_vn"], y=[y_anchor] * len(sub), mode="markers", name=f"Tin {lbl}",
                        marker={"size": 9, "symbol": "diamond", "color": LABEL_COLORS[lbl], "line": {"width": 1, "color": "#ffffff"}},
                        text=sub["headline"], customdata=sub["confidence"],
                        hovertemplate="<b>%{text}</b><br>Thời gian: %{x}<br>Độ tin cậy: %{customdata:.1%}<extra>" + lbl.upper() + "</extra>",
                    ),
                    row=1, col=1,
                )
    sent_tl = build_sentiment_timeline(news_df, bucket_minutes=sentiment_bucket_min)
    if not sent_tl.empty:
        s_colors = ["#16a34a" if v > 0.05 else ("#dc2626" if v < -0.05 else "#64748b") for v in sent_tl["net_score"]]
        fig.add_trace(
            go.Bar(
                x=sent_tl["bucket_vn"], y=sent_tl["net_score"], name="Net Sentiment", marker_color=s_colors,
                customdata=sent_tl["article_count"],
                hovertemplate="Mốc: %{x}<br>Điểm ròng: %{y:+.3f}<br>Số tin: %{customdata}<extra>Sentiment</extra>",
            ),
            row=3, col=1,
        )
    fig.add_hline(y=0.0, line_dash="dot", line_color="#94a3b8", row=3, col=1)
    fig.update_layout(
        height=680, xaxis_rangeslider_visible=False, template="plotly_white",
        margin={"l": 40, "r": 25, "t": 50, "b": 35},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1},
    )
    fig.update_yaxes(title_text="USD", row=1, col=1)
    fig.update_yaxes(title_text=symbol, row=2, col=1)
    fig.update_yaxes(title_text="[-1, +1]", range=[-1.05, 1.05], row=3, col=1)
    return fig
