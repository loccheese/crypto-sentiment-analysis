"""Read-only SQLite queries, 5m/15m/1h candle resampling, UTC+7 conversion, alerts, and Sentiment Analytics."""
from bisect import bisect_left
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sqlite3
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = Path(os.getenv("SQLITE_DB_PATH", str(ROOT / "data" / "app.db")))
COINS = ["BTC", "ETH", "SOL", "XRP", "HYPE"]
VN_TZ = timezone(timedelta(hours=7))

TIMEFRAME_CONFIG = {
    "1s": ("candles_1s", "window_start_utc", "1 giây (Flink)", None),
    "5s": ("candles_5s", "window_start_utc", "5 giây (Flink)", None),
    "1m": ("candles", "minute_start_utc", "1 phút (Flink)", None),
    "5m": ("candles", "minute_start_utc", "5 phút (ghép từ 1m)", 5),
    "15m": ("candles", "minute_start_utc", "15 phút (ghép từ 1m)", 15),
    "1h": ("candles", "minute_start_utc", "1 giờ (ghép từ 1m)", 60),
}

LABEL_COLORS = {
    "positive": "#16a34a",
    "neutral": "#64748b",
    "negative": "#dc2626",
}

COIN_COLORS = {
    "BTC": "#f59e0b",
    "ETH": "#3b82f6",
    "SOL": "#8b5cf6",
    "XRP": "#0ea5e9",
    "HYPE": "#10b981",
}

LABEL_VI = {
    "positive": "Tích cực (Positive)",
    "neutral": "Trung lập (Neutral)",
    "negative": "Tiêu cực (Negative)",
}


def to_vn_time(utc_iso_str):
    """Convert ISO-8601 UTC string (...Z) to timezone-aware datetime in UTC+7 (Vietnam)."""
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
            open=("open", "first"),
            high=("high", "max"),
            low=("low", "min"),
            close=("close", "last"),
            volume=("volume", "sum"),
            trade_count=("trade_count", "sum"),
        )
    )
    grouped["ts_utc"] = grouped["_bucket_utc"].dt.strftime("%Y-%m-%dT%H:%M:%S.000000Z")
    grouped["ts_vn"] = grouped["ts_utc"].map(to_vn_time)
    return grouped[["ts_utc", "ts_vn", "open", "high", "low", "close", "volume", "trade_count"]]


def fetch_candles(conn, symbol, timeframe="1m", lookback_minutes=1440, now_utc=None, limit=5000):
    """Query candles for symbol within [start_utc, end_utc] ordered ascending (supports 1s..1h)."""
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
    if resample_min:
        return resample_1m_candles(df, resample_min)
    return df


def fetch_news(conn, symbol, lookback_minutes=1440, now_utc=None, limit=150):
    """Query scored news linked to symbol within lookback window, newest first."""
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
        return pd.DataFrame(columns=cols + ["published_vn", "confidence", "net_sentiment"])

    df = pd.DataFrame(rows, columns=cols)
    df["published_vn"] = df["published_at"].map(to_vn_time)
    df["confidence"] = df.apply(lambda r: float(r[f"p_{r['label']}"]), axis=1)
    df["net_sentiment"] = df["p_positive"].astype(float) - df["p_negative"].astype(float)
    return df


def filter_news_df(news_df, label_filter="all", min_confidence=0.0):
    """Filter news DataFrame by sentiment label and minimum FinBERT confidence."""
    if news_df is None or news_df.empty:
        return news_df
    out = news_df[news_df["confidence"] >= float(min_confidence)]
    if label_filter and label_filter != "all":
        out = out[out["label"] == label_filter]
    return out.reset_index(drop=True)


def fetch_db_freshness(conn, symbol, timeframe="1m"):
    """Return latest candle UTC timestamp and latest news UTC timestamp for status display."""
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
    """Summarize sentiment without EVER defaulting empty windows to 'neutral'."""
    if news_df is None or news_df.empty:
        return {
            "has_data": False,
            "status_text": "Thiếu dữ liệu (chưa có tin trong khoảng đã chọn)",
            "count": 0,
            "net_score": None,
            "weighted_index": None,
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


def fetch_cross_coin_sentiment(conn, lookback_minutes=10080, min_confidence=0.0, now_utc=None):
    """Compare sentiment distribution & Confidence-Weighted Index across all 5 coins."""
    if conn is None:
        return pd.DataFrame()
    now_dt = now_utc or datetime.now(timezone.utc)
    start_iso = (now_dt - timedelta(minutes=lookback_minutes)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    end_iso = (now_dt + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    raw = conn.execute(
        """
        SELECT ns.symbol, n.label, n.p_positive, n.p_neutral, n.p_negative
        FROM news n JOIN news_symbols ns USING (news_key)
        WHERE n.published_at >= ? AND n.published_at <= ?
        """,
        (start_iso, end_iso),
    ).fetchall()

    by_coin = {c: [] for c in COINS}
    for sym, lbl, p_pos, p_neu, p_neg in raw:
        conf = max(float(p_pos), float(p_neu), float(p_neg))
        if sym in by_coin and conf >= float(min_confidence):
            by_coin[sym].append((lbl, float(p_pos), float(p_neu), float(p_neg), conf))

    records = []
    for coin in COINS:
        items = by_coin[coin]
        if not items:
            records.append({
                "symbol": coin, "total": 0, "positive": 0, "neutral": 0, "negative": 0,
                "net_score": None, "weighted_index": None, "avg_confidence": None,
                "status": "Thiếu dữ liệu",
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
            "symbol": coin, "total": len(items),
            "positive": pos, "neutral": neu, "negative": neg,
            "net_score": round(net_mean, 4),
            "weighted_index": round(w_idx, 4),
            "avg_confidence": round(sum(confs) / len(confs), 4),
            "status": dom,
        })
    return pd.DataFrame(records)


def fetch_source_sentiment(conn, lookback_minutes=10080, min_confidence=0.0, now_utc=None):
    """Analyze sentiment distribution and average FinBERT confidence across news publishers."""
    if conn is None:
        return pd.DataFrame()
    now_dt = now_utc or datetime.now(timezone.utc)
    start_iso = (now_dt - timedelta(minutes=lookback_minutes)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    end_iso = (now_dt + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    rows = conn.execute(
        """
        SELECT source, label, p_positive, p_neutral, p_negative
        FROM news
        WHERE published_at >= ? AND published_at <= ?
        """,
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
            "source": src,
            "total": tot,
            "positive": pos,
            "neutral": neu,
            "negative": neg,
            "pos_pct": round(pos / tot * 100.0, 1),
            "neu_pct": round(neu / tot * 100.0, 1),
            "neg_pct": round(neg / tot * 100.0, 1),
            "net_score": round(sum(x[1] for x in items) / tot, 4),
            "avg_confidence": round(sum(x[2] for x in items) / tot, 4),
        })
    return pd.DataFrame(out)


def _lookup_close(times, closes, target_dt, max_gap_sec=120):
    if not times:
        return None
    idx = bisect_left(times, target_dt)
    cands = []
    if idx < len(times):
        cands.append((abs((times[idx] - target_dt).total_seconds()), closes[idx]))
    if idx > 0:
        cands.append((abs((times[idx - 1] - target_dt).total_seconds()), closes[idx - 1]))
    gap, price = min(cands, key=lambda x: x[0])
    return price if gap <= max_gap_sec else None


def fetch_event_study_df(conn, lookback_minutes=43200, min_confidence=0.0, now_utc=None):
    """Match scored news events with +5m / +15m / +30m 1m-candle price returns for interactive analysis."""
    if conn is None:
        return pd.DataFrame()
    now_dt = now_utc or datetime.now(timezone.utc)
    start_iso = (now_dt - timedelta(minutes=lookback_minutes)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    c_rows = conn.execute(
        "SELECT symbol, minute_start_utc, close FROM candles ORDER BY symbol, minute_start_utc ASC"
    ).fetchall()
    n_rows = conn.execute(
        """
        SELECT n.news_key, ns.symbol, n.source, n.published_at, n.label,
               n.p_positive, n.p_neutral, n.p_negative, n.headline, n.url
        FROM news n JOIN news_symbols ns USING (news_key)
        WHERE n.published_at >= ?
        ORDER BY n.published_at DESC
        """,
        (start_iso,),
    ).fetchall()

    by_coin = {c: ([], []) for c in COINS}
    for sym, ts_s, cl_s in c_rows:
        if sym in by_coin:
            by_coin[sym][0].append(datetime.fromisoformat(ts_s.replace("Z", "+00:00")).astimezone(timezone.utc))
            by_coin[sym][1].append(float(cl_s))

    events = []
    for nkey, sym, src, pub_s, lbl, p_pos, p_neu, p_neg, head, url in n_rows:
        conf = max(float(p_pos), float(p_neu), float(p_neg))
        if conf < float(min_confidence):
            continue
        t0 = datetime.fromisoformat(pub_s.replace("Z", "+00:00")).astimezone(timezone.utc).replace(second=0, microsecond=0)
        times, closes = by_coin.get(sym, ([], []))
        p0 = _lookup_close(times, closes, t0)
        if not p0:
            continue
        rec = {
            "news_key": nkey, "symbol": sym, "source": src,
            "published_vn": format_vn_time(pub_s),
            "headline": head, "url": url, "label": lbl,
            "confidence": round(conf, 4),
            "net_sentiment": round(float(p_pos) - float(p_neg), 4),
        }
        for h in (5, 15, 30):
            ph = _lookup_close(times, closes, t0 + timedelta(minutes=h))
            rec[f"ret_{h}m_pct"] = round((ph - p0) / p0 * 100.0, 4) if ph else None
        events.append(rec)
    return pd.DataFrame(events)


def build_cross_coin_figure(cross_df):
    """Build 2-panel Plotly chart comparing 5 coins by sentiment counts & Confidence-Weighted Index."""
    fig = make_subplots(
        rows=1, cols=2,
        subplot_titles=(
            "Phân bố số lượng tin theo Nhãn giữa 5 Coin",
            "Chỉ số Sentiment có trọng số độ tin cậy [-1, +1]",
        ),
        horizontal_spacing=0.12,
    )
    if cross_df is not None and not cross_df.empty:
        for lbl, vi_name in [("positive", "Tích cực"), ("neutral", "Trung lập"), ("negative", "Tiêu cực")]:
            fig.add_trace(
                go.Bar(
                    x=cross_df["symbol"],
                    y=cross_df[lbl],
                    name=vi_name,
                    marker_color=LABEL_COLORS[lbl],
                ),
                row=1, col=1,
            )
        has_w = cross_df.dropna(subset=["weighted_index"])
        if not has_w.empty:
            w_colors = ["#16a34a" if v > 0 else "#dc2626" for v in has_w["weighted_index"]]
            fig.add_trace(
                go.Bar(
                    x=has_w["symbol"],
                    y=has_w["weighted_index"],
                    name="Weighted Sentiment",
                    marker_color=w_colors,
                    showlegend=False,
                    text=[f"{v:+.3f}" for v in has_w["weighted_index"]],
                    textposition="outside",
                ),
                row=1, col=2,
            )
    fig.add_hline(y=0.0, line_dash="dot", line_color="#64748b", row=1, col=2)
    fig.update_layout(barmode="stack", height=390, template="plotly_white", margin={"l": 35, "r": 25, "t": 50, "b": 35})
    fig.update_yaxes(title_text="Số bài báo", row=1, col=1)
    fig.update_yaxes(title_text="Weighted Index", range=[-1.0, 1.0], row=1, col=2)
    return fig


def build_source_bias_figure(source_df):
    """Build 100%-stacked horizontal bar chart comparing sentiment share across RSS news publishers."""
    fig = go.Figure()
    if source_df is not None and not source_df.empty:
        for col_pct, lbl, vi_name in [("pos_pct", "positive", "Tích cực (%)"), ("neu_pct", "neutral", "Trung lập (%)"), ("neg_pct", "negative", "Tiêu cực (%)")]:
            fig.add_trace(
                go.Bar(
                    y=source_df["source"],
                    x=source_df[col_pct],
                    name=vi_name,
                    orientation="h",
                    marker_color=LABEL_COLORS[lbl],
                    text=[f"{v:.0f}%" if v >= 10 else "" for v in source_df[col_pct]],
                    textposition="inside",
                )
            )
    fig.update_layout(
        barmode="stack",
        height=320,
        template="plotly_white",
        title="Tỷ trọng sắc thái tin tức (%) theo từng nguồn báo chí RSS",
        xaxis_title="Tỷ lệ (%)",
        margin={"l": 35, "r": 25, "t": 45, "b": 35},
    )
    return fig


def build_event_scatter_figure(events_df, horizon_min=15):
    """Interactive Plotly scatter: Net Sentiment (X) vs Forward Price Return % (Y) colored by coin."""
    col = f"ret_{int(horizon_min)}m_pct"
    fig = go.Figure()
    if events_df is not None and not events_df.empty and col in events_df.columns:
        valid = events_df.dropna(subset=[col])
        for coin in COINS:
            sub = valid[valid["symbol"] == coin]
            if sub.empty:
                continue
            fig.add_trace(
                go.Scatter(
                    x=sub["net_sentiment"],
                    y=sub[col],
                    mode="markers",
                    name=coin,
                    marker={
                        "size": 8 + sub["confidence"] * 8,
                        "color": COIN_COLORS.get(coin, "#2563eb"),
                        "opacity": 0.8,
                        "line": {"width": 1, "color": "#ffffff"},
                    },
                    text=sub["headline"],
                    customdata=sub[["source", "published_vn", "confidence"]],
                    hovertemplate=(
                        "<b>[%{fullData.name}] %{text}</b><br>"
                        "Nguồn: %{customdata[0]} · %{customdata[1]}<br>"
                        "Net Sentiment: %{x:+.3f} (Độ tin cậy: %{customdata[2]:.0%})<br>"
                        f"Biến động sau +{horizon_min}m: <b>%{{y:+.3f}}%</b><extra></extra>"
                    ),
                )
            )
    fig.add_hline(y=0.0, line_dash="dash", line_color="#94a3b8")
    fig.add_vline(x=0.0, line_dash="dash", line_color="#94a3b8")
    fig.update_layout(
        height=430,
        template="plotly_white",
        title=f"Tương quan thực nghiệm: Điểm Sentiment ròng vs Biến động giá sau +{horizon_min} phút",
        xaxis_title="Điểm Sentiment ròng FinBERT (p_positive − p_negative)",
        yaxis_title=f"Tỷ suất biến động giá +{horizon_min} phút (%)",
        xaxis={"range": [-1.05, 1.05]},
        margin={"l": 40, "r": 25, "t": 50, "b": 40},
    )
    return fig


def build_sentiment_timeline(news_df, bucket_minutes=60):
    """Aggregate net sentiment (p_pos - p_neg) per time bucket; intervals without news are omitted (NOT 0)."""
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
    """NV 1 Section 4: Detect stale data, sharp price volatility, volume spikes, and high-confidence news."""
    alerts = []
    now_dt = now_utc or datetime.now(timezone.utc)

    latest_c = freshness.get("latest_candle_utc") if freshness else None
    stale_limit_min = 65 if timeframe == "1h" else (20 if timeframe == "15m" else 5)
    if not latest_c:
        alerts.append({
            "level": "warning",
            "message": f"Chưa có dữ liệu nến `{timeframe}` cho **{symbol}** trong SQLite.",
        })
    else:
        c_dt = datetime.fromisoformat(latest_c.replace("Z", "+00:00")).astimezone(timezone.utc)
        lag_min = (now_dt - c_dt).total_seconds() / 60.0
        if lag_min > stale_limit_min:
            alerts.append({
                "level": "warning",
                "message": (
                    f"**Dữ liệu giá chậm cập nhật**: nến `{timeframe}` mới nhất của **{symbol}** cách đây "
                    f"`{lag_min:.1f} phút` (hãy bật `price_collector` + `sqlite_writer`, hoặc cặp coin ít giao dịch)."
                ),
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
                ratio = last["volume"] / med_vol
                alerts.append({
                    "level": "warning",
                    "message": f"**Cảnh báo đột biến khối lượng**: nến gần nhất khớp `{last['volume']:,.4f} {symbol}` (gấp `{ratio:.1f}×` trung vị cửa sổ).",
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


def build_price_volume_figure(candles_df, news_df, symbol, timeframe="1m", sentiment_bucket_min=60):
    """Build 3-row Plotly chart: Candlestick OHLC + Volume + Aggregated Sentiment Score (UTC+7)."""
    _, _, tf_label, _ = TIMEFRAME_CONFIG.get(timeframe, ("candles", "minute_start_utc", timeframe, None))
    fig = make_subplots(
        rows=3,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.05,
        row_heights=[0.56, 0.22, 0.22],
        subplot_titles=(
            f"Giá {symbol}/USD — Khung nến {tf_label} (Giờ Việt Nam UTC+7)",
            "Khối lượng giao dịch",
            "Điểm Sentiment tổng hợp FinBERT (p_pos − p_neg; khoảng trống = thiếu tin, không gán 0)",
        ),
    )

    if candles_df is not None and not candles_df.empty:
        fig.add_trace(
            go.Candlestick(
                x=candles_df["ts_vn"],
                open=candles_df["open"],
                high=candles_df["high"],
                low=candles_df["low"],
                close=candles_df["close"],
                name=f"{symbol}/USD",
                increasing_line_color="#16a34a",
                decreasing_line_color="#dc2626",
            ),
            row=1,
            col=1,
        )
        bar_colors = [
            "#16a34a" if c >= o else "#dc2626"
            for o, c in zip(candles_df["open"], candles_df["close"])
        ]
        fig.add_trace(
            go.Bar(
                x=candles_df["ts_vn"],
                y=candles_df["volume"],
                name="Volume",
                marker_color=bar_colors,
                opacity=0.65,
            ),
            row=2,
            col=1,
        )

        if news_df is not None and not news_df.empty:
            y_anchor = float(candles_df["high"].max())
            for lbl in ("positive", "neutral", "negative"):
                sub = news_df[news_df["label"] == lbl]
                if sub.empty:
                    continue
                fig.add_trace(
                    go.Scatter(
                        x=sub["published_vn"],
                        y=[y_anchor] * len(sub),
                        mode="markers",
                        name=f"Tin {lbl}",
                        marker={"size": 9, "symbol": "diamond", "color": LABEL_COLORS[lbl], "line": {"width": 1, "color": "#ffffff"}},
                        text=sub["headline"],
                        customdata=sub["confidence"],
                        hovertemplate="<b>%{text}</b><br>Thời gian: %{x}<br>Độ tin cậy: %{customdata:.1%}<extra>" + lbl.upper() + "</extra>",
                    ),
                    row=1,
                    col=1,
                )

    sent_tl = build_sentiment_timeline(news_df, bucket_minutes=sentiment_bucket_min)
    if not sent_tl.empty:
        s_colors = ["#16a34a" if v > 0.05 else ("#dc2626" if v < -0.05 else "#64748b") for v in sent_tl["net_score"]]
        fig.add_trace(
            go.Bar(
                x=sent_tl["bucket_vn"],
                y=sent_tl["net_score"],
                name="Net Sentiment",
                marker_color=s_colors,
                customdata=sent_tl["article_count"],
                hovertemplate="Mốc: %{x}<br>Điểm ròng: %{y:+.3f}<br>Số tin: %{customdata}<extra>Sentiment</extra>",
            ),
            row=3,
            col=1,
        )
    fig.add_hline(y=0.0, line_dash="dot", line_color="#94a3b8", row=3, col=1)

    fig.update_layout(
        height=700,
        xaxis_rangeslider_visible=False,
        template="plotly_white",
        margin={"l": 40, "r": 25, "t": 50, "b": 35},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1},
    )
    fig.update_yaxes(title_text="USD", row=1, col=1)
    fig.update_yaxes(title_text=symbol, row=2, col=1)
    fig.update_yaxes(title_text="[-1, +1]", range=[-1.05, 1.05], row=3, col=1)
    return fig
