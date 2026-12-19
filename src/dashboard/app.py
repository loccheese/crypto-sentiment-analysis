"""Streamlit + Plotly dashboard reading SQLite in read-only mode (Live Monitor + Cross-Coin Sentiment Lab).

Run from the repo root:
    streamlit run src/dashboard/app.py
"""
from datetime import datetime
from pathlib import Path
import sys
from scipy.stats import spearmanr
import streamlit as st

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

import queries as q

st.set_page_config(
    page_title="Crypto Sentiment & Real-Time Candles",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

LOOKBACK_OPTIONS = {
    "15 phút gần nhất": 15,
    "1 giờ gần nhất": 60,
    "6 giờ gần nhất": 360,
    "12 giờ gần nhất": 720,
    "24 giờ gần nhất": 1440,
    "7 ngày gần nhất": 10080,
    "Toàn bộ dữ liệu (30 ngày)": 43200,
}

BADGE_STYLE = {
    "positive": ("🟢 TÍCH CỰC", "#dcfce7", "#166534"),
    "neutral": ("⚪ TRUNG LẬP", "#f1f5f9", "#334155"),
    "negative": ("🔴 TIÊU CỰC", "#fee2e2", "#991b1b"),
}

LABEL_FILTER_MAP = {
    "Tất cả nhãn": "all",
    "🟢 Chỉ tin Tích cực": "positive",
    "⚪ Chỉ tin Trung lập": "neutral",
    "🔴 Chỉ tin Tiêu cực": "negative",
}

st.title("📈 Crypto Real-Time Price & News Sentiment Dashboard")
st.caption("Nguồn giá: Kraken + Redpanda + Apache Flink · Nguồn tin: Crypto RSS + FinBERT (`ProsusAI/finbert`) · Múi giờ hiển thị: **Việt Nam (UTC+7)**")

with st.sidebar:
    st.header("⚙️ Bộ lọc Giám sát")
    selected_tf = st.selectbox(
        "Khung thời gian nến",
        options=["1m", "5m", "15m", "1h", "5s", "1s"],
        format_func=lambda k: f"{k} — {q.TIMEFRAME_CONFIG[k][2]}",
        index=0,
    )
    default_lb_idx = 3 if selected_tf in ("1m", "5m", "15m") else (4 if selected_tf == "1h" else 0)
    lookback_label = st.selectbox("Khoảng thời gian quan sát", list(LOOKBACK_OPTIONS.keys()), index=default_lb_idx)
    lookback_minutes = LOOKBACK_OPTIONS[lookback_label]
    sent_bucket_min = st.selectbox(
        "Khung gộp điểm Sentiment",
        options=[15, 60, 240, 1440],
        format_func=lambda m: f"{m} phút" if m < 60 else (f"{m // 60} giờ" if m < 1440 else "1 ngày"),
        index=1,
    )
    st.subheader("🔎 Bộ lọc độ tin cậy FinBERT")
    min_conf_pct = st.slider("Ngưỡng độ tin cậy tối thiểu (%)", min_value=0, max_value=90, value=0, step=5)
    min_conf = min_conf_pct / 100.0
    label_filter_vi = st.selectbox("Lọc theo sắc thái tin", list(LABEL_FILTER_MAP.keys()), index=0)
    label_filter = LABEL_FILTER_MAP[label_filter_vi]

    refresh_sec = st.select_slider("Chu kỳ tự làm mới (giây)", options=[5, 10, 15, 30, 60], value=10)
    st.divider()
    st.caption(f"SQLite DB (Read-Only):\n`{q.DEFAULT_DB}`")


tab_live, tab_analytics = st.tabs([
    "📈 Giám sát Giá & Tin tức (Live)",
    "📊 Phân tích Sentiment Đa Coin & Tác động Giá",
])


@st.fragment(run_every=refresh_sec)
def render_live_panel(symbol: str, timeframe: str, lookback_min: int, bucket_min: int, lbl_flt: str, min_c: float):
    now_vn = datetime.now(q.VN_TZ).strftime("%Y-%m-%d %H:%M:%S (UTC+7)")
    conn = q.open_readonly_db()
    if conn is None:
        st.warning(
            f"Chưa tìm thấy cơ sở dữ liệu `{q.DEFAULT_DB}`. "
            "Hãy chạy `sqlite_writer` (ví dụ `python src/sqlite_writer/writer.py` hoặc `--from-files`) để khởi tạo dữ liệu."
        )
        return

    try:
        candles_df = q.fetch_candles(conn, symbol, timeframe=timeframe, lookback_minutes=lookback_min)
        raw_news_df = q.fetch_news(conn, symbol, lookback_minutes=lookback_min)
        freshness = q.fetch_db_freshness(conn, symbol, timeframe=timeframe)
    finally:
        conn.close()

    news_df = q.filter_news_df(raw_news_df, label_filter=lbl_flt, min_confidence=min_c)
    sent_summary = q.summarize_sentiment(news_df)
    alerts = q.detect_alerts(candles_df, raw_news_df, freshness, symbol, timeframe=timeframe)

    st.info(
        f"🕒 **Làm mới giao diện**: `{now_vn}`  |  "
        f"**Nến `{timeframe}` mới nhất ({symbol})**: `{q.format_vn_time(freshness['latest_candle_utc'])}`  |  "
        f"**Tin chấm điểm gần nhất ({symbol})**: `{q.format_vn_time(freshness['latest_scored_utc'])}`"
    )

    for alert in alerts:
        if alert["level"] == "error":
            st.error(f"🚨 {alert['message']}")
        elif alert["level"] == "warning":
            st.warning(f"⚠️ {alert['message']}")
        else:
            st.success(f"🔔 {alert['message']}")

    col1, col2, col3, col4 = st.columns(4)
    if not candles_df.empty:
        latest_close = candles_df["close"].iloc[-1]
        first_open = candles_df["open"].iloc[0]
        pct_change = ((latest_close - first_open) / first_open * 100.0) if first_open else 0.0
        total_vol = candles_df["volume"].sum()
        total_trades = int(candles_df["trade_count"].sum())
        col1.metric(f"Giá {symbol}/USD mới nhất", f"${latest_close:,.4f}", f"{pct_change:+.2f}%")
        col2.metric(f"Khối lượng ({len(candles_df)} nến {timeframe})", f"{total_vol:,.4f} {symbol}", f"{total_trades:,} giao dịch")
    else:
        col1.metric(f"Giá {symbol}/USD mới nhất", "Thiếu dữ liệu", None)
        col2.metric(f"Khối lượng ({timeframe})", "Thiếu dữ liệu", None)

    if sent_summary["has_data"]:
        c = sent_summary["counts"]
        col3.metric(
            "Tổng quan Sentiment",
            sent_summary["status_text"],
            f"Weighted Index: {sent_summary['weighted_index']:+.3f}",
        )
        col4.metric("Phân bố nhãn tin", f"+{c['positive']} / ={c['neutral']} / -{c['negative']}", "Tích cực / Trung lập / Tiêu cực")
    else:
        col3.metric("Tổng quan Sentiment", "Thiếu dữ liệu", None)
        col4.metric("Số tin khớp bộ lọc", "0 tin", "Không gán trung lập")

    if candles_df.empty and news_df.empty:
        st.warning(f"Chưa có dữ liệu nến `{timeframe}` và tin tức cho **{symbol}** trong khoảng **{lookback_label}**.")
    else:
        fig = q.build_price_volume_figure(
            candles_df, news_df, symbol, timeframe=timeframe, sentiment_bucket_min=bucket_min
        )
        st.plotly_chart(fig, use_container_width=True)

    st.subheader(f"📰 Tin tức & Điểm cảm xúc FinBERT cho {symbol} ({len(news_df)} bài)")
    if news_df.empty:
        st.info("Chưa có tin khớp bộ lọc trong khoảng đã chọn — **thiếu dữ liệu** (hệ thống giữ nguyên trạng thái thiếu dữ liệu, không tự gán nhãn trung lập).")
    else:
        for _, row in news_df.iterrows():
            badge_text, bg_color, fg_color = BADGE_STYLE.get(row["label"], ("?", "#eee", "#000"))
            pub_vn = row["published_vn"].strftime("%Y-%m-%d %H:%M:%S (UTC+7)") if row["published_vn"] else row["published_at"]
            with st.container(border=True):
                left, right = st.columns([4, 1])
                with left:
                    st.markdown(f"**[{row['headline']}]({row['url']})**")
                    if row["summary"]:
                        st.caption(row["summary"][:280] + ("…" if len(str(row["summary"])) > 280 else ""))
                    st.caption(
                        f"Nguồn: `{row['source']}` · Đăng lúc: `{pub_vn}` · Coin liên quan: `{row['all_symbols']}` · Model: `{row['model_id']}`"
                    )
                with right:
                    st.markdown(
                        f"<div style='background:{bg_color};color:{fg_color};padding:6px 10px;border-radius:6px;"
                        f"font-weight:700;text-align:center;margin-bottom:6px;'>{badge_text}</div>",
                        unsafe_allow_html=True,
                    )
                    st.caption(
                        f"Độ tin cậy: **{row['confidence']:.1%}**\n\n"
                        f"`+` {row['p_positive']:.2f} · `=` {row['p_neutral']:.2f} · `-` {row['p_negative']:.2f}"
                    )


def render_analytics_panel(min_c: float):
    conn = q.open_readonly_db()
    if conn is None:
        st.warning(f"Chưa tìm thấy cơ sở dữ liệu `{q.DEFAULT_DB}`.")
        return

    c_opt1, c_opt2 = st.columns([2, 1])
    with c_opt1:
        ana_window_lbl = st.selectbox(
            "Khoảng thời gian phân tích tổng hợp",
            ["24 giờ gần nhất", "7 ngày gần nhất", "Toàn bộ dữ liệu (30 ngày)"],
            index=2,
        )
    with c_opt2:
        horizon_min = st.radio("Khung đo phản ứng giá sau tin", [5, 15, 30], format_func=lambda m: f"+{m} phút", index=1, horizontal=True)

    ana_min = LOOKBACK_OPTIONS[ana_window_lbl]
    try:
        cross_df = q.fetch_cross_coin_sentiment(conn, lookback_minutes=ana_min, min_confidence=min_c)
        source_df = q.fetch_source_sentiment(conn, lookback_minutes=ana_min, min_confidence=min_c)
        events_df = q.fetch_event_study_df(conn, lookback_minutes=ana_min, min_confidence=min_c)
    finally:
        conn.close()

    st.subheader("1. So sánh Sentiment ngang giữa cả 5 đồng coin (BTC, ETH, SOL, XRP, HYPE)")
    st.plotly_chart(q.build_cross_coin_figure(cross_df), use_container_width=True)
    st.dataframe(
        cross_df.rename(columns={
            "symbol": "Coin", "total": "Tổng tin", "positive": "Tích cực", "neutral": "Trung lập",
            "negative": "Tiêu cực", "net_score": "Net Score TB", "weighted_index": "Weighted Index",
            "avg_confidence": "Độ tin cậy TB", "status": "Trạng thái cảm xúc",
        }),
        use_container_width=True,
        hide_index=True,
    )

    st.subheader("2. Phân tích sắc thái cảm xúc theo từng nguồn báo chí RSS")
    if source_df.empty:
        st.info("Chưa có dữ liệu nguồn báo chí khớp ngưỡng lọc.")
    else:
        st.plotly_chart(q.build_source_bias_figure(source_df), use_container_width=True)

    st.subheader(f"3. Nghiên cứu sự kiện (Event Study): Điểm Sentiment FinBERT vs Biến động giá +{horizon_min} phút")
    st.caption(
        "Lưu ý phương pháp luận: Biểu đồ chỉ phản ánh **mối liên hệ thống kê quan sát được** trên dữ liệu thực tế, "
        "**không kết luận quan hệ nhân quả** và không dùng làm khuyến nghị mua/bán."
    )
    ret_col = f"ret_{horizon_min}m_pct"
    if events_df.empty or ret_col not in events_df.columns or events_df[ret_col].dropna().empty:
        st.info("Chưa có cặp sự kiện tin tức – nến giá nào khớp trong khoảng thời gian và ngưỡng độ tin cậy đã chọn.")
    else:
        valid = events_df.dropna(subset=[ret_col]).copy()
        valid["abs_ret"] = valid[ret_col].abs()
        emo = valid[valid["label"].isin(["positive", "negative"])]
        neu = valid[valid["label"] == "neutral"]

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Số sự kiện khớp giá (N)", f"{len(valid)} cặp tin–coin")
        if len(valid) >= 4 and valid["net_sentiment"].nunique() > 1 and valid[ret_col].nunique() > 1:
            rho, pval = spearmanr(valid["net_sentiment"], valid[ret_col])
            m2.metric(f"Tương quan Spearman (+{horizon_min}m)", f"{rho:+.4f}", f"p-value = {pval:.4f}")
        else:
            m2.metric(f"Tương quan Spearman (+{horizon_min}m)", "Chưa đủ mẫu", None)
        m3.metric(
            "Biên độ |Return| tin Cảm xúc",
            f"{emo['abs_ret'].mean():.3f}%" if not emo.empty else "—",
            f"N = {len(emo)} tin (+ / -)",
        )
        m4.metric(
            "Biên độ |Return| tin Trung lập",
            f"{neu['abs_ret'].mean():.3f}%" if not neu.empty else "—",
            f"N = {len(neu)} tin (=)",
        )

        st.plotly_chart(q.build_event_scatter_figure(valid, horizon_min=horizon_min), use_container_width=True)

        top_movers = valid.sort_values("abs_ret", ascending=False).head(10)[
            ["symbol", "published_vn", "source", "label", "confidence", "net_sentiment", ret_col, "headline"]
        ]
        st.markdown(f"**Top 10 sự kiện tin tức đi kèm biến động giá mạnh nhất sau `+{horizon_min} phút`:**")
        st.dataframe(
            top_movers.rename(columns={
                "symbol": "Coin", "published_vn": "Thời điểm đăng", "source": "Nguồn",
                "label": "Nhãn FinBERT", "confidence": "Độ tin cậy", "net_sentiment": "Net Sentiment",
                ret_col: f"Biến động +{horizon_min}m (%)", "headline": "Tiêu đề bài báo",
            }),
            use_container_width=True,
            hide_index=True,
        )


with tab_live:
    selected_coin = st.segmented_control(
        "Chọn đồng coin theo dõi",
        options=q.COINS,
        default="BTC",
        selection_mode="single",
    ) or "BTC"
    render_live_panel(selected_coin, selected_tf, lookback_minutes, sent_bucket_min, label_filter, min_conf)

with tab_analytics:
    render_analytics_panel(min_conf)
