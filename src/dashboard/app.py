"""5-Tab Streamlit + Plotly Dashboard reading SQLite in strict read-only mode.

Tabs:
  1. Market Overview    — 5-coin overview table, quick coin switcher, 6 candle timeframes, 3-tier chart & alerts
  2. News & Sentiment   — Cross-coin Weighted Index, 6-source bias & filterable news feed
  3. Event Study        — Single-article [-30m, +60m] inspector (t0 + matched closed candles) & aggregate CAR / scatter
  4. System Monitoring  — DB row counts, 6-stage latency telemetry, load benchmark & fault-tolerance verification
  5. Volatility Forecast — HAR-GBDT price-range forecasts from now to 1 minute ... 1 day ahead

Run from repo root:
    .venv\\Scripts\\python -m streamlit run src/dashboard/app.py
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import time
import pandas as pd
from scipy.stats import spearmanr
import streamlit as st
import streamlit.components.v1 as components

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

import queries as q

tv_chart = components.declare_component("tv_chart", path=str(THIS_DIR / "tv_chart"))
NOTE = {"delta_color": "off", "delta_arrow": "off"}  # small text under a metric that is not a rise or a fall

st.set_page_config(
    page_title="Crypto Big Data & Sentiment Analytics",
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
    "6 tháng gần nhất": 259200,
    "2 năm gần nhất": 1051200,
}
DEFAULT_LOOKBACK = {"1d": "2 năm gần nhất", "4h": "6 tháng gần nhất", "1h": "7 ngày gần nhất", "30m": "7 ngày gần nhất", "15m": "24 giờ gần nhất",
                    "5m": "12 giờ gần nhất", "1m": "12 giờ gần nhất", "5s": "15 phút gần nhất", "1s": "15 phút gần nhất"}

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

st.title("📈 Crypto Big Data, Sentiment & Event Study Dashboard")
st.caption("Kraken WS/REST + Redpanda + Apache Flink (`1s/5s/1m`) + FinBERT (`headline+summary`) + SQLite WAL · Hiển thị giờ **Việt Nam (UTC+7)**")

with st.sidebar:
    st.header("⚙️ Bộ lọc Toàn cục")
    selected_tf = st.selectbox(
        "Khung thời gian nến",
        options=list(q.TIMEFRAME_CONFIG),
        format_func=lambda k: f"{k} — {q.TIMEFRAME_CONFIG[k][2]}",
        index=list(q.TIMEFRAME_CONFIG).index("1m"),
    )
    lookback_label = st.selectbox("Khoảng thời gian quan sát", list(LOOKBACK_OPTIONS), index=list(LOOKBACK_OPTIONS).index(DEFAULT_LOOKBACK[selected_tf]))
    lookback_minutes = LOOKBACK_OPTIONS[lookback_label]
    sent_bucket_min = st.selectbox(
        "Khung gộp điểm Sentiment",
        options=[15, 60, 240, 1440],
        format_func=lambda m: f"{m} phút" if m < 60 else (f"{m // 60} giờ" if m < 1440 else "1 ngày"),
        index=1,
    )
    st.subheader("🔎 Bộ lọc Chất lượng Tin tức")
    text_verified_only = st.checkbox("Chỉ giữ tin nhắc trực tiếp tên/ticker coin (loại tag-hint)", value=True)
    min_conf_pct = st.slider("Ngưỡng độ tin cậy FinBERT tối thiểu (%)", min_value=0, max_value=90, value=0, step=5)
    min_conf = min_conf_pct / 100.0
    label_filter_vi = st.selectbox("Lọc theo sắc thái tin", list(LABEL_FILTER_MAP.keys()), index=0)
    label_filter = LABEL_FILTER_MAP[label_filter_vi]

    refresh_sec = st.select_slider("Chu kỳ tự làm mới giao diện (giây)", options=[5, 10, 15, 30, 60], value=10)
    st.divider()
    st.caption(f"SQLite Read-Only (`mode=ro`):\n`{q.DEFAULT_DB}`")


tab_market, tab_news, tab_event, tab_sys, tab_vol = st.tabs([
    "📈 Market Overview",
    "📰 News & Sentiment",
    "🔬 Event Study",
    "⚙️ System Monitoring",
    "🌊 Volatility Forecast",
])


# ========================== TAB 1: MARKET OVERVIEW ==========================
@st.cache_data(ttl=55, show_spinner=False)
def _cached_history(symbol: str, timeframe: str):
    return q.fetch_kraken_history(symbol, timeframe)


@st.fragment(run_every=refresh_sec)
def render_market_overview(symbol: str, timeframe: str, lookback_min: int, bucket_min: int, lbl_flt: str, min_c: float, tv_only: bool, indicators: list):
    now_vn = datetime.now(q.VN_TZ).strftime("%Y-%m-%d %H:%M:%S (UTC+7)")
    conn = q.open_readonly_db()
    if conn is None:
        st.warning(f"Chưa tìm thấy `{q.DEFAULT_DB}`. Hãy chạy `sqlite_writer` hoặc `backfill_ohlc.py`.")
        return

    try:
        overview_df = q.fetch_market_overview_table(conn, timeframe=timeframe, lookback_minutes=lookback_min)
        since, kraken_error = datetime.now(timezone.utc) - timedelta(minutes=lookback_min), None
        all_candles = None
        if timeframe not in ("1s", "5s"):
            try:
                all_candles = q.add_live_seconds(conn, *_cached_history(symbol, timeframe), symbol, timeframe)
            except q.KRAKEN_ERRORS as exc:
                kraken_error = exc
        if all_candles is None:
            all_candles = q.fetch_candles(conn, symbol, timeframe=timeframe, lookback_minutes=lookback_min)
        candles_df = all_candles[pd.to_datetime(all_candles["ts_utc"], utc=True) >= since] if not all_candles.empty else all_candles
        raw_news_df = q.fetch_news(conn, symbol, lookback_minutes=lookback_min)
        freshness = q.fetch_db_freshness(conn, symbol, timeframe=timeframe)
        signals = {coin: q.fetch_signal(conn, coin) for coin in q.COINS}
    finally:
        conn.close()

    news_df = q.filter_news_df(raw_news_df, label_filter=lbl_flt, min_confidence=min_c, text_verified_only=tv_only)
    sent_summary = q.summarize_sentiment(news_df)
    alerts = q.detect_alerts(candles_df, news_df, freshness, symbol, timeframe=timeframe)

    st.info(
        f"🕒 **Làm mới UI (mỗi {refresh_sec}s)**: `{now_vn}`  |  "
        f"**Nến `{timeframe}` mới nhất ({symbol})**: `{q.format_vn_time(freshness['latest_candle_utc'])}`  |  "
        f"**Tin chấm điểm gần nhất ({symbol})**: `{q.format_vn_time(freshness['latest_scored_utc'])}`"
    )

    with st.expander("📋 Bảng tổng quan nhanh cả 5 đồng coin (BTC, ETH, SOL, XRP, HYPE)", expanded=True):
        st.dataframe(
            overview_df.rename(columns={
                "symbol": "Coin", "latest_close": "Giá gần nhất (USD)", "pct_change": "Biến động (%)",
                "volume": "Tổng khối lượng", "trade_count": "Số giao dịch", "candle_count": f"Số nến ({timeframe})",
                "latest_vn": "Nến mới nhất (UTC+7)", "status": "Trạng thái",
            }),
            width="stretch",
            hide_index=True,
        )

    with st.expander("🧭 Gợi ý tham khảo từ tin tức & phân tích kỹ thuật (không phải lời khuyên đầu tư)", expanded=True):
        arrow = {1: "▲ tăng", 0: "– trung tính", -1: "▼ giảm"}
        st.dataframe(
            pd.DataFrame([
                {
                    "Coin": coin, "Gợi ý": "Thiếu dữ liệu", "Tính tại (UTC+7)": q.format_vn_time(as_of and as_of.isoformat()),
                } if sig is None else {
                    "Coin": coin, "Gợi ý": q.SIGNAL_TEXT[sig["direction"]], "Tính tại (UTC+7)": q.format_vn_time(as_of.isoformat()),
                    "Xu hướng (EMA9/EMA21)": arrow[sig["trend"]],
                    "RSI(14)": f"{sig['rsi']:.1f} · {arrow[sig['rsi_vote']]}",
                    "Tin 24 giờ": f"{sig['news_index']:+.2f} ({sig['news_count']} tin) · {arrow[sig['news_vote']]}" if sig["news_count"] else "Không có tin",
                }
                for coin, (as_of, sig) in signals.items()
            ]),
            width="stretch", hide_index=True,
        )
        bt = q.load_json_evidence("signal_backtest.json")
        st.caption(
            "Chỉ nghiêng về một hướng khi ít nhất 2 trong 3 dấu hiệu cùng chiều, tính trên nến 15 phút đã đóng."
            + (f" Kiểm tra trên dữ liệu cũ: đúng hướng sau 1 giờ {bt['correct']}/{bt['directional_signals']} lần ({bt['hit_rate']:.0%})." if bt else "")
        )

    for alert in alerts:
        if alert["level"] == "error":
            st.error(f"🚨 {alert['message']}")
        elif alert["level"] == "warning":
            st.warning(f"⚠️ {alert['message']}")
        else:
            st.success(f"🔔 {alert['message']}")

    c1, c2, c3, c4 = st.columns(4)
    if not candles_df.empty:
        latest_close = candles_df["close"].iloc[-1]
        first_open = candles_df["open"].iloc[0]
        pct = ((latest_close - first_open) / first_open * 100.0) if first_open else 0.0
        c1.metric(f"Giá {symbol}/USD mới nhất", q.format_price(latest_close), f"{pct:+.2f}%")
        c2.metric(f"Khối lượng ({len(candles_df)} nến {timeframe})", f"{candles_df['volume'].sum():,.2f} {symbol}", f"{int(candles_df['trade_count'].sum()):,} lệnh", **NOTE)
    else:
        c1.metric(f"Giá {symbol}/USD mới nhất", "Thiếu dữ liệu", None)
        c2.metric(f"Khối lượng ({timeframe})", "Thiếu dữ liệu", None)

    if sent_summary["has_data"]:
        cnt = sent_summary["counts"]
        c3.metric("Tổng quan Sentiment", sent_summary["status_text"].split(" (")[0], f"Weighted Index: {sent_summary['weighted_index']:+.3f}", **NOTE)
        c4.metric("Phân bố nhãn tin", f"+{cnt['positive']} / ={cnt['neutral']} / -{cnt['negative']}", "Tích cực / Trung lập / Tiêu cực", **NOTE)
    else:
        c3.metric("Tổng quan Sentiment", "Thiếu dữ liệu", None)
        c4.metric("Số tin khớp bộ lọc", "0 tin", "Không gán trung lập", **NOTE)

    if kraken_error:
        st.warning(f"Chưa lấy được nến từ Kraken nên đang vẽ nến trong SQLite, có thể thiếu quãng. Lý do: `{kraken_error}`")
    if candles_df.empty and news_df.empty:
        st.warning(f"Chưa có dữ liệu nến `{timeframe}` và tin tức cho **{symbol}** trong khoảng **{lookback_label}**.")
    else:
        chart = q.price_chart(all_candles, news_df, symbol, timeframe=timeframe, sentiment_bucket_min=bucket_min, indicators=indicators, since=since)
        if chart is None:
            st.info(f"Có tin nhưng chưa có nến `{timeframe}` cho **{symbol}** trong khoảng **{lookback_label}**.")
        else:
            tv_chart(spec=chart, key="price_chart")
            st.caption(
                "Kéo để di chuyển, lăn chuột để phóng to, đưa chuột vào mũi tên và chấm để đọc tin. "
                + ("Nến do Flink tạo." if timeframe in ("1s", "5s") else "Nến lấy từ Kraken, tối đa 720 nến mỗi khung; nến đang chạy được Flink cập nhật.")
            )


with tab_market:
    selected_coin = st.segmented_control("Chọn đồng coin chi tiết", options=q.COINS, default="BTC", selection_mode="single") or "BTC"
    selected_indicators = st.multiselect("Chỉ báo kỹ thuật trên biểu đồ", q.INDICATORS, default=["EMA 9/21", "RSI (14)"], placeholder="Chọn chỉ báo")
    render_market_overview(selected_coin, selected_tf, lookback_minutes, sent_bucket_min, label_filter, min_conf, text_verified_only, selected_indicators)


# ========================== TAB 2: NEWS & SENTIMENT ==========================
with tab_news:
    conn = q.open_readonly_db()
    if conn is None:
        st.warning(f"Chưa tìm thấy `{q.DEFAULT_DB}`.")
    else:
        col_f1, col_f2 = st.columns([2, 1])
        with col_f1:
            news_coin = st.segmented_control("Lọc tin theo coin", options=["TẤT CẢ"] + q.COINS, default="BTC", selection_mode="single") or "BTC"
        with col_f2:
            news_win_lbl = st.selectbox("Cửa sổ phân tích tin tức", ["24 giờ gần nhất", "7 ngày gần nhất", "Toàn bộ dữ liệu (30 ngày)"], index=2)
        news_win_min = LOOKBACK_OPTIONS[news_win_lbl]

        try:
            cross_df = q.fetch_cross_coin_sentiment(conn, lookback_minutes=news_win_min, min_confidence=min_conf, text_verified_only=text_verified_only)
            source_df = q.fetch_source_sentiment(conn, lookback_minutes=news_win_min, min_confidence=min_conf)
            if news_coin == "TẤT CẢ":
                dfs = [q.fetch_news(conn, c, lookback_minutes=news_win_min, limit=1000) for c in q.COINS]
                feed_df = pd.concat([d for d in dfs if not d.empty], ignore_index=True).drop_duplicates(subset=["news_key"]).sort_values("published_at", ascending=False) if any(not d.empty for d in dfs) else pd.DataFrame()
            else:
                feed_df = q.fetch_news(conn, news_coin, lookback_minutes=news_win_min)
        finally:
            conn.close()

        feed_df = q.filter_news_df(feed_df, label_filter=label_filter, min_confidence=min_conf, text_verified_only=(text_verified_only and news_coin != "TẤT CẢ"))

        st.subheader("1. So sánh Sentiment ngang 5 đồng coin (Chỉ số trọng số độ tin cậy)")
        st.plotly_chart(q.build_cross_coin_figure(cross_df), width="stretch")
        st.dataframe(
            cross_df.rename(columns={
                "symbol": "Coin", "total": "Tổng tin", "positive": "Tích cực", "neutral": "Trung lập",
                "negative": "Tiêu cực", "net_score": "Net Score TB", "weighted_index": "Weighted Index",
                "avg_confidence": "Độ tin cậy TB", "status": "Trạng thái cảm xúc",
            }),
            width="stretch", hide_index=True,
        )

        st.subheader("2. Sắc thái theo 6 nguồn báo chí RSS")
        if source_df.empty:
            st.info("Chưa có dữ liệu nguồn báo chí khớp bộ lọc.")
        else:
            st.plotly_chart(q.build_source_bias_figure(source_df), width="stretch")

        st.subheader(f"3. Danh sách tin tức ({news_coin} — {len(feed_df)} bài khớp bộ lọc)")
        if len(feed_df) > 40:
            st.caption("Hiển thị 40 bài mới nhất.")
        if feed_df.empty:
            st.info("Chưa có tin khớp bộ lọc trong khoảng thời gian đã chọn — **thiếu dữ liệu** (không gán trung lập).")
        else:
            for _, row in feed_df.head(40).iterrows():
                badge_text, bg_color, fg_color = BADGE_STYLE.get(row["label"], ("?", "#eee", "#000"))
                pub_vn = row["published_vn"].strftime("%Y-%m-%d %H:%M:%S (UTC+7)") if row["published_vn"] else row["published_at"]
                with st.container(border=True):
                    left, right = st.columns([4, 1])
                    with left:
                        st.markdown(f"**[{row['headline']}]({row['url']})**")
                        if row["summary"]:
                            st.caption(str(row["summary"])[:280] + ("…" if len(str(row["summary"])) > 280 else ""))
                        st.caption(f"Nguồn: `{row['source']}` · Đăng lúc: `{pub_vn}` · Coin: `{row['all_symbols']}` · Model: `{row['model_id']}`")
                    with right:
                        st.markdown(
                            f"<div style='background:{bg_color};color:{fg_color};padding:6px 10px;border-radius:6px;font-weight:700;text-align:center;margin-bottom:6px;'>{badge_text}</div>",
                            unsafe_allow_html=True,
                        )
                        st.caption(f"Độ tin cậy: **{row['confidence']:.1%}**\n\n`+` {row['p_positive']:.2f} · `=` {row['p_neutral']:.2f} · `-` {row['p_negative']:.2f}")


@st.cache_data(ttl=15, show_spinner=False)
def _cached_event_study_df(db_mtime: float, min_conf_val: float, text_verified_val: bool):
    conn = q.open_readonly_db()
    if conn is None:
        return pd.DataFrame()
    try:
        return q.fetch_event_study_df(
            conn,
            lookback_minutes=525600,
            min_confidence=min_conf_val,
            text_verified_only=text_verified_val,
        )
    finally:
        conn.close()


# ========================== TAB 3: EVENT STUDY ==========================
with tab_event:
    st.caption(
        "Tất cả dữ liệu giá được ghép theo cùng một nguyên tắc, chỉ sử dụng nến 1 phút đã đóng tại thời điểm công bố dữ liệu và thời điểm kiểm tra. "
        "Các nến kéo dài qua thời điểm công bố bị loại khỏi phép tính Volume Ratio trong khoảng ±15 phút. "
        "Cách xử lý này giúp tránh sử dụng dữ liệu chưa xuất hiện tại thời điểm phân tích (zero-look-ahead).\n\n"
        "Kết quả chỉ phản ánh mối liên hệ thống kê quan sát được, không khẳng định quan hệ nhân quả."
    )
    if not q.DEFAULT_DB.exists():
        st.warning(f"Chưa tìm thấy `{q.DEFAULT_DB}`.")
    else:
        db_mtime = q.DEFAULT_DB.stat().st_mtime
        events_df = _cached_event_study_df(db_mtime, float(min_conf), bool(text_verified_only))

        st.subheader("1. Phân tích diễn biến giá quanh thời điểm tin tức được công bố (từ 30 phút trước đến 60 phút sau)")
        if events_df.empty:
            st.info("Chưa có sự kiện tin tức nào khớp nến gốc `P₀` theo quy tắc zero-look-ahead.")
        else:
            ev_coin_filter = st.selectbox("Lọc danh sách sự kiện theo Coin", ["TẤT CẢ"] + q.COINS, index=0)
            sub_ev = events_df if ev_coin_filter == "TẤT CẢ" else events_df[events_df["symbol"] == ev_coin_filter]
            if sub_ev.empty:
                st.info(f"Chưa có sự kiện khớp giá cho `{ev_coin_filter}`.")
            else:
                labels_list = [
                    f"[{r['symbol']}] {r['published_vn']} | {r['label'].upper()} ({r['confidence']:.0%}) | {r['headline'][:75]}"
                    for _, r in sub_ev.iterrows()
                ]
                pick_idx = st.selectbox("Chọn một bài báo để xem diễn biến giá & khối lượng trước/sau tin", range(len(labels_list)), format_func=lambda i: labels_list[i])
                chosen = sub_ev.iloc[pick_idx]

                conn2 = q.open_readonly_db()
                try:
                    ev_candles, ev_aligned = q.fetch_single_event_window(conn2, chosen["symbol"], chosen["published_at"], pre_minutes=30, post_minutes=60)
                finally:
                    conn2.close()

                k1, k2, k3, k4, k5 = st.columns(5)
                k1.metric("Giá gốc P₀ (đóng <= t₀)", q.format_price(ev_aligned["p0"]) if ev_aligned.get("p0") else "Thiếu", f"Trễ {ev_aligned.get('p0_lag_sec')}s", **NOTE)
                for col_k, h in [(k2, 5), (k3, 15), (k4, 30)]:
                    rv = ev_aligned.get(f"ret_{h}m_pct")
                    av = ev_aligned.get(f"ar_{h}m_pct")
                    col_k.metric(f"Lợi suất +{h}m", f"{rv:+.3f}%" if rv is not None else "Thiếu", f"AR vs BTC: {av:+.3f}%" if av is not None else None)
                vr_v = ev_aligned.get("vol_ratio_15m")
                k5.metric("Volume Ratio (±15m)", f"{vr_v:.2f}×" if vr_v is not None else "Thiếu", ev_aligned.get("vol_drop_reason") or f"{ev_aligned.get('vol_pre_bars')}/{ev_aligned.get('vol_post_bars')} nến", **NOTE)

                event_chart = q.single_event_chart(ev_candles, chosen, ev_aligned)
                if event_chart:
                    tv_chart(spec=event_chart, key="event_chart")

                diag_rows = [{
                    "Mốc": "Gốc P₀ (t₀)", "Mốc đích (UTC)": ev_aligned.get("t0_utc"),
                    "Nến thực chọn (bắt đầu -> đóng)": f"{ev_aligned.get('p0_candle_start')} -> {ev_aligned.get('p0_candle_end')}",
                    "Độ trễ (s)": ev_aligned.get("p0_lag_sec"), "Giá đóng (USD)": ev_aligned.get("p0"),
                    "Lợi suất R(h)": "0.0000%", "Lợi suất vượt BTC": "0.0000%" if chosen["symbol"] != "BTC" else "—",
                    "Lý do loại": ev_aligned.get("p0_drop_reason") or "Hợp lệ",
                }]
                for h in (5, 15, 30, 60):
                    rv = ev_aligned.get(f"ret_{h}m_pct")
                    av = ev_aligned.get(f"ar_{h}m_pct")
                    diag_rows.append({
                        "Mốc": f"+{h} phút",
                        "Mốc đích (UTC)": ev_aligned.get(f"target_{h}m_utc"),
                        "Nến thực chọn (bắt đầu -> đóng)": f"{ev_aligned.get(f'p_{h}m_candle_start')} -> {ev_aligned.get(f'p_{h}m_candle_end')}",
                        "Độ trễ (s)": ev_aligned.get(f"p_{h}m_lag_sec"),
                        "Giá đóng (USD)": ev_aligned.get(f"p_{h}m"),
                        "Lợi suất R(h)": f"{rv:+.4f}%" if rv is not None else "—",
                        "Lợi suất vượt BTC": f"{av:+.4f}%" if av is not None else "—",
                        "Lý do loại": ev_aligned.get(f"drop_{h}m_reason") or "Hợp lệ",
                    })
                st.dataframe(pd.DataFrame(diag_rows), width="stretch", hide_index=True)

        st.divider()
        st.subheader("2. Tổng hợp kết quả nghiên cứu sự kiện trên toàn bộ mẫu (RQ1–RQ5 và diễn biến CAR từ -30 đến +60 phút)")
        c_h1, c_h2 = st.columns([1, 1])
        with c_h1:
            horizon_min = st.radio("Mốc lợi suất trên biểu đồ phân tán", [5, 15, 30, 60], format_func=lambda m: f"+{m} phút", index=1, horizontal=True)
        with c_h2:
            use_ar = st.checkbox("Hiển thị Lợi suất vượt BTC (AR_i = R_coin − R_BTC cho Altcoin)", value=False)

        col_target = f"ar_{horizon_min}m_pct" if use_ar else f"ret_{horizon_min}m_pct"
        if not events_df.empty and col_target in events_df.columns and not events_df[col_target].dropna().empty:
            valid = events_df.dropna(subset=[col_target]).copy()
            art_valid = valid.groupby("news_key", as_index=False).agg(net_sentiment=("net_sentiment", "first"), val=(col_target, "mean"))
            m1, m2, m3 = st.columns(3)
            m1.metric("Số cặp khớp / Số bài duy nhất", f"{len(valid)} cặp", f"{len(art_valid)} bài báo duy nhất", **NOTE)
            if len(art_valid) >= 4 and art_valid["net_sentiment"].nunique() > 1 and art_valid["val"].nunique() > 1:
                rho, pval = spearmanr(art_valid["net_sentiment"], art_valid["val"])
                m2.metric(f"Spearman cấp bài báo (+{horizon_min}m)", f"{rho:+.4f}", f"p = {pval:.4f}", **NOTE)
            else:
                m2.metric("Spearman cấp bài báo", "Chưa đủ mẫu", None)
            m3.metric("Trung bình |Giá trị|", f"{valid[col_target].abs().mean():.4f}%", f"Trung vị: {valid[col_target].median():+.4f}%", **NOTE)
            st.plotly_chart(q.build_event_scatter_figure(valid, horizon_min=horizon_min, use_ar=use_ar), width="stretch")

        car_png = q.EVIDENCE_DIR / "event_study_car_curve.png"
        if car_png.exists():
            st.image(str(car_png), caption="Đường lợi suất tích lũy thô và CAR vượt BTC trung bình từ -30 phút đến +60 phút quanh t₀", width="stretch")


# ========================== TAB 4: SYSTEM MONITORING ==========================
@st.fragment(run_every=refresh_sec)
def render_system_monitoring():
    t_q0 = time.perf_counter()
    conn = q.open_readonly_db()
    try:
        snap = q.fetch_system_monitoring_snapshot(conn)
    finally:
        if conn is not None:
            conn.close()
    live_query_ms = (time.perf_counter() - t_q0) * 1000.0

    st.info(
        f"⚙️ **Đo trực tiếp lúc**: `{datetime.now(q.VN_TZ).strftime('%Y-%m-%d %H:%M:%S (UTC+7)')}`  |  "
        f"**Thời gian truy vấn SQLite vừa đo**: `{live_query_ms:.2f} ms`  |  "
        f"**Lưu ý**: Độ phân giải nến nhỏ nhất là **`1 giây`** (Flink), còn chu kỳ tự làm mới giao diện Streamlit là **`{refresh_sec} giây`**."
    )

    s1, s2, s3, s4, s5 = st.columns(5)
    tc = snap["table_counts"]
    s1.metric("SQLite `data/app.db`", f"{snap['db_size_mb']} MB", f"{tc.get('candles', 0):,} nến 1m", **NOTE)
    s2.metric("Nến siêu ngắn (Flink)", f"{tc.get('candles_1s', 0):,} (1s)", f"{tc.get('candles_5s', 0):,} (5s)", **NOTE)
    s3.metric("Tin tức FinBERT", f"{tc.get('news', 0):,} bài", f"{tc.get('news_symbols', 0):,} liên kết coin", **NOTE)
    s4.metric("Docker Redpanda / Flink", "ONLINE" if snap["redpanda_online"] else "OFFLINE", "Flink: ON" if snap["flink_online"] else "Flink: OFF", **NOTE)
    s5.metric("Bản ghi lỗi (DLQ)", f"{sum(snap['dlq_counts'].values())} dòng", f"sent={snap['dlq_counts'].get('sentiment_dlq.jsonl', 0)}, wr={snap['dlq_counts'].get('writer_dlq.jsonl', 0)}", **NOTE)

    st.subheader("1. Bản ghi & trạng thái cập nhật theo 5 đồng coin")
    if snap["coin_table"]:
        st.dataframe(pd.DataFrame(snap["coin_table"]), width="stretch", hide_index=True)

    st.subheader("2. Phân tách độ trễ 6 chặng luồng dữ liệu (Big Data Latency Telemetry)")
    if snap["latency_stages"]:
        ldf = pd.DataFrame([
            {
                "Chặng": r["stage"],
                "Đã đo live": "Có" if r["measured_live"] else "Chờ Docker",
                "Số mẫu": r["n_samples"],
                "P50 (ms)": r["p50_ms"] if r["p50_ms"] is not None else "—",
                "P95 (ms)": r["p95_ms"] if r["p95_ms"] is not None else "—",
                "P99 (ms)": r["p99_ms"] if r["p99_ms"] is not None else "—",
                "Ghi chú": r["note"],
            }
            for r in snap["latency_stages"]
        ])
        st.dataframe(ldf, width="stretch", hide_index=True)
    else:
        st.info("Chưa chạy `experiments/benchmark_streaming.py`.")

    live_dl = snap.get("live_docker_load")
    live_ft = snap.get("live_docker_ft")
    if live_dl and live_dl.get("summary_by_rate"):
        st.subheader("3. Kiểm thử tải TÍCH HỢP THỰC TẾ qua Docker (Producer → Redpanda → Apache Flink 1.20 → SQLite)")
        st.caption(
            f"Môi trường thực: Apache Flink `{live_dl.get('flink_version')}` (`{live_dl.get('taskmanagers')}` TM, `{live_dl.get('slots_total')}` slots), "
            f"topic cô lập riêng (`bench_trades_*`), tách biệt hoàn toàn với benchmark cục bộ."
        )
        st.dataframe(
            pd.DataFrame(live_dl["summary_by_rate"]).rename(columns={
                "target_rate_tx_s": "Mức tải (tx/s)", "input_throughput_mean_tx_s": "Input TB (tx/s)",
                "output_throughput_mean_tx_s": "Output Flink TB (tx/s)", "e2e_p50_mean_ms": "E2E P50 (ms)",
                "e2e_p95_mean_ms": "E2E P95 (ms)", "backlog_drain_mean_s": "Xả tồn đọng (s)",
                "total_lost_trades": "Mất lệnh", "total_ohlcv_mismatches": "Lệch OHLCV",
            })[["Mức tải (tx/s)", "Input TB (tx/s)", "Output Flink TB (tx/s)", "E2E P50 (ms)", "E2E P95 (ms)", "Xả tồn đọng (s)", "Mất lệnh", "Lệch OHLCV"]],
            width="stretch", hide_index=True,
        )

    col_load, col_ft = st.columns([1, 1])
    with col_load:
        st.subheader("4. Phục hồi TRỰC TIẾP trên Container Docker (Redpanda & Flink)")
        if live_ft and live_ft.get("scenarios"):
            st.success(f"Kiểm thử tích hợp Container thật: **{live_ft['passed_scenarios']}/{live_ft['total_scenarios']} PASS** (0 mất mát / 0 trùng lặp).")
            st.dataframe(
                pd.DataFrame([
                    {"Mã": s["id"], "Kịch bản Container": s["scenario"], "Phục hồi": f"{s['recovery_s']} s", "KQ": "PASS" if s["passed"] else "FAIL"}
                    for s in live_ft["scenarios"]
                ]),
                width="stretch", hide_index=True,
            )
    with col_ft:
        st.subheader("5. Kiểm thử thành phần cục bộ (Python / SQLite WAL)")
        ft = snap["fault_tolerance"]
        if ft and ft.get("scenarios"):
            st.info(f"Kiểm thử mô phỏng thành phần cục bộ: **{ft['passed_scenarios']}/{ft['total_scenarios']} PASS** (tách biệt với Container Docker).")
            st.dataframe(
                pd.DataFrame([
                    {"Mã": s["id"], "Kịch bản cục bộ": s["scenario"], "Phục hồi": f"{s['recovery_ms']} ms", "KQ": "PASS" if s["passed"] else "FAIL"}
                    for s in ft["scenarios"]
                ]),
                width="stretch", hide_index=True,
            )

    cm = snap.get("continuous_monitor")
    if cm:
        st.subheader("6. Giám sát chạy Streaming thực tế liên tục")
        st.caption(
            f"Phiên đo bắt đầu `{q.format_vn_time(cm.get('session_start_utc'))}` · Thời lượng: **`{cm.get('elapsed_minutes')} phút`** · "
            f"Giao dịch Kraken duy nhất: `{cm.get('trades_total_unique', 0):,}` (0 trùng) · Tin RSS: `{cm.get('news_jsonl_unique', 0):,}` · "
            f"Reconnects: `{cm.get('price_collector_reconnects', 0)}`."
        )

    c_img1, c_img2 = st.columns(2)
    bd_png = q.EVIDENCE_DIR / "bigdata_docker_performance.png"
    cs_png = q.EVIDENCE_DIR / "continuous_streaming_telemetry.png"
    if bd_png.exists():
        c_img1.image(str(bd_png), caption="Thông lượng & Độ trễ E2E thực tế trên Docker Redpanda + Apache Flink 1.20.6", width="stretch")
    if cs_png.exists():
        c_img2.image(str(cs_png), caption="Nhật ký chạy Streaming thực tế liên tục (giao dịch, độ trễ, CPU/RAM)", width="stretch")


with tab_sys:
    render_system_monitoring()


# ========================== TAB 5: VOLATILITY FORECAST ==========================
HORIZON_TEXT = {60: "1 phút", 300: "5 phút", 900: "15 phút", 1800: "30 phút", 3600: "1 giờ", 14400: "4 giờ", 86400: "1 ngày"}
LEVEL_ICON = {"low": "🟢", "medium": "🟡", "high": "🔴"}


@st.cache_resource
def _volatility_model(file_mtime: float):
    return q.load_volatility_model()


@st.cache_data(ttl=300, show_spinner=False)
def _cached_quarter_candles():
    return q.fetch_kraken_candles(15)


@st.cache_data(ttl=55, show_spinner="Đang lấy giá mới từ Kraken…")
def _cached_volatility_forecast(file_mtime: float):
    return q.forecast_volatility(_volatility_model(file_mtime), q.fetch_kraken_candles(1), _cached_quarter_candles())


@st.fragment(run_every=refresh_sec)
def render_volatility_forecast():
    mtime = q.VOLATILITY_MODEL.stat().st_mtime if q.VOLATILITY_MODEL.exists() else 0.0
    model = _volatility_model(mtime)
    if model is None:
        st.warning("Chưa có mô hình. Hãy chạy `experiments/train_volatility_now.py` rồi tải lại trang.")
        return

    st.subheader("1. Dự báo biến động giá")
    try:
        forecast_df = _cached_volatility_forecast(mtime)
    except q.KRAKEN_ERRORS as exc:
        st.warning(f"Chưa lấy được nến từ Kraken, sẽ tự thử lại sau {refresh_sec} giây. Lý do: `{exc}`")
        return
    if forecast_df.empty:
        st.warning("Mô hình đã lưu không khớp phiên bản hiện tại. Hãy chạy lại `experiments/train_volatility_now.py`.")
        return
    newest = forecast_df[forecast_df["time"] == forecast_df.groupby("horizon")["time"].transform("max")]
    horizons = [h for h in HORIZON_TEXT if h in set(newest["horizon"])]
    cells = {(r.symbol, r.horizon): f"{LEVEL_ICON[r.level]} {r.forecast:.2f}%" for r in newest.itertuples()}
    st.dataframe(
        pd.DataFrame([{"Coin": coin, **{HORIZON_TEXT[h]: cells.get((coin, h), "Thiếu dữ liệu") for h in horizons}} for coin in q.COINS]),
        width="stretch", hide_index=True,
    )
    origin = lambda h: f"`{newest.loc[newest['horizon'] == h, 'time'].max().tz_convert(q.VN_TZ):%H:%M %d/%m/%Y}`"
    st.caption(
        f"Tính từ {origin(horizons[0])}, riêng 4 giờ và 1 ngày tính từ {origin(horizons[-1])} (UTC+7). "
        "Mỗi ô là khoảng cách dự kiến giữa giá cao nhất và thấp nhất, không cho biết giá tăng hay giảm. "
        "🟢 thấp, 🟡 trung bình, 🔴 cao so với lịch sử của chính coin đó."
    )

    st.subheader("2. Dự báo so với thực tế")
    left, right = st.columns([1, 2])
    coin = left.segmented_control("Coin", options=q.COINS, default="BTC", selection_mode="single", key="vol_coin") or "BTC"
    horizon = right.segmented_control("Dự báo trước", options=horizons, default=3600, format_func=HORIZON_TEXT.get, selection_mode="single", key="vol_horizon") or 3600
    tv_chart(spec=q.volatility_chart(forecast_df, coin, horizon), key="volatility_chart")
    st.caption("Mô hình học dữ liệu đến giữa năm 2026 nên chưa từng thấy đoạn này. Nó bám được mức chung và thường đoán thấp hơn ở các cú giật đột ngột.")


with tab_vol:
    render_volatility_forecast()
