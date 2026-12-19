"""NV 14: Quantitative event study of 5 / 15 / 30 minute price, volatility, and volume around scored news.

Reads SQLite (read-only), reports observed statistical associations WITHOUT causal claims,
computes directional returns, absolute volatility (|Return %|), abnormal 15m volume ratio,
FinBERT confidence stratification (>=0.80 vs <0.80), and Spearman rank correlation (rho, p-value).

Run from the repo root:
    python experiments/price_impact.py
"""
from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sqlite3

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from scipy.stats import spearmanr
import seaborn as sns

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = Path(os.getenv("SQLITE_DB_PATH", str(ROOT / "data" / "app.db")))
EVIDENCE_DIR = ROOT / "docs" / "evidence"
COINS = ["BTC", "ETH", "SOL", "XRP", "HYPE"]
LABELS = ["positive", "neutral", "negative"]
HORIZONS = [5, 15, 30]
MIN_SAMPLES_THRESHOLD = 30


def _parse_utc(iso_str):
    return datetime.fromisoformat(iso_str.replace("Z", "+00:00")).astimezone(timezone.utc)


def _lookup_price(candle_times, candle_closes, target_dt, max_gap_seconds=120):
    """Find candle close nearest to target_dt within max_gap_seconds; return None if missing."""
    if not candle_times:
        return None
    idx = bisect_left(candle_times, target_dt)
    candidates = []
    if idx < len(candle_times):
        candidates.append((abs((candle_times[idx] - target_dt).total_seconds()), candle_closes[idx]))
    if idx > 0:
        candidates.append((abs((candle_times[idx - 1] - target_dt).total_seconds()), candle_closes[idx - 1]))
    best_gap, best_price = min(candidates, key=lambda x: x[0])
    return best_price if best_gap <= max_gap_seconds else None


def _window_volume(candle_times, candle_vols, start_dt, end_dt, min_bars=3):
    """Sum volume in [start_dt, end_dt); returns None if fewer than min_bars exist."""
    if not candle_times:
        return None
    lo = bisect_left(candle_times, start_dt)
    hi = bisect_left(candle_times, end_dt)
    if (hi - lo) < min_bars:
        return None
    return sum(candle_vols[lo:hi])


def compute_matched_events(conn):
    """Return (candle_row_count, news_row_count, DataFrame of matched news-price events)."""
    candle_rows = conn.execute(
        "SELECT symbol, minute_start_utc, close, volume FROM candles ORDER BY symbol, minute_start_utc ASC"
    ).fetchall()
    news_rows = conn.execute(
        """
        SELECT n.news_key, ns.symbol, n.source, n.published_at, n.label,
               n.p_positive, n.p_neutral, n.p_negative, n.headline, n.url
        FROM news n
        JOIN news_symbols ns USING (news_key)
        ORDER BY n.published_at ASC
        """
    ).fetchall()

    series_by_coin = {c: ([], [], []) for c in COINS}
    for sym, ts_str, close_str, vol_str in candle_rows:
        if sym in series_by_coin:
            series_by_coin[sym][0].append(_parse_utc(ts_str))
            series_by_coin[sym][1].append(float(close_str))
            series_by_coin[sym][2].append(float(vol_str))

    events = []
    for news_key, sym, source, pub_str, label, p_pos, p_neu, p_neg, headline, url in news_rows:
        t0 = _parse_utc(pub_str).replace(second=0, microsecond=0)
        times, closes, vols = series_by_coin.get(sym, ([], [], []))
        p0 = _lookup_price(times, closes, t0, max_gap_seconds=120)
        conf = max(float(p_pos), float(p_neu), float(p_neg))
        net_s = float(p_pos) - float(p_neg)

        v_pre = _window_volume(times, vols, t0 - timedelta(minutes=15), t0, min_bars=3)
        v_post = _window_volume(times, vols, t0, t0 + timedelta(minutes=15), min_bars=3)
        vol_ratio = (v_post / v_pre) if (v_pre and v_pre > 0 and v_post is not None) else None

        rec = {
            "news_key": news_key,
            "symbol": sym,
            "source": source,
            "published_at": pub_str,
            "headline": headline,
            "url": url,
            "label": label,
            "confidence": conf,
            "high_conf": conf >= 0.80,
            "net_sentiment": net_s,
            "p_positive": float(p_pos),
            "p_neutral": float(p_neu),
            "p_negative": float(p_neg),
            "p0": p0,
            "vol_ratio_15m": vol_ratio,
        }
        for h in HORIZONS:
            ph = _lookup_price(times, closes, t0 + timedelta(minutes=h), max_gap_seconds=120) if p0 else None
            ret = ((ph - p0) / p0 * 100.0) if (p0 and ph) else None
            rec[f"ret_{h}m_pct"] = ret
            rec[f"abs_ret_{h}m_pct"] = abs(ret) if ret is not None else None
        events.append(rec)

    cols = [
        "news_key", "symbol", "source", "published_at", "headline", "url",
        "label", "confidence", "high_conf", "net_sentiment",
        "p_positive", "p_neutral", "p_negative", "p0", "vol_ratio_15m",
        "ret_5m_pct", "abs_ret_5m_pct", "ret_15m_pct", "abs_ret_15m_pct", "ret_30m_pct", "abs_ret_30m_pct",
    ]
    df = pd.DataFrame(events) if events else pd.DataFrame(columns=cols)
    return len(candle_rows), len(news_rows), df


def analyze_price_impact(db_path=DEFAULT_DB, evidence_dir=EVIDENCE_DIR):
    db_path = Path(db_path)
    evidence_dir = Path(evidence_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)

    if not db_path.exists():
        print(f"Database {db_path} not found. Run sqlite_writer first.")
        return None

    conn = sqlite3.connect(f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True)
    try:
        n_candles, n_news, df = compute_matched_events(conn)
    finally:
        conn.close()

    ts_now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "# NV 14 — Khảo sát định lượng biến động giá, biên độ dao động & khối lượng sau tin tức",
        "",
        f"- **Thời điểm thống kê**: `{ts_now}`",
        f"- **Nguồn dữ liệu**: `{db_path.name}` (`{n_candles:,}` nến 1 phút, `{n_news:,}` cặp tin–coin)",
        "",
        "> **Lưu ý phương pháp luận**: Báo cáo này chỉ trình bày **mối liên hệ thống kê thực nghiệm quan sát được** giữa điểm cảm xúc FinBERT và biến động giá/khối lượng ngắn hạn (`+5`, `+15`, `+30` phút), **tuyệt đối không kết luận quan hệ nhân quả** (giá crypto chịu tác động đồng thời của thanh khoản sổ lệnh, đòn bẩy phái sinh, độ trễ xuất bản RSS so với tin on-chain, và yếu tố vĩ mô).",
        "",
        "## 1. Độ phủ mẫu theo từng đồng coin",
        "",
        "| Đồng coin | Tổng số tin ghi nhận | Khớp giá gốc ($t_0$) | Đủ mẫu `+5m` | Đủ mẫu `+15m` | Đủ mẫu `+30m` | Đánh giá độ đủ dữ liệu |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]

    for coin in COINS:
        sub = df[df["symbol"] == coin] if not df.empty else pd.DataFrame()
        n_total = len(sub)
        n_p0 = int(sub["p0"].notna().sum()) if n_total else 0
        n5 = int(sub["ret_5m_pct"].notna().sum()) if n_total else 0
        n15 = int(sub["ret_15m_pct"].notna().sum()) if n_total else 0
        n30 = int(sub["ret_30m_pct"].notna().sum()) if n_total else 0
        note = "Đủ mẫu bước đầu" if n30 >= MIN_SAMPLES_THRESHOLD else "**Chưa đủ dữ liệu để khái quát**"
        lines.append(f"| `{coin}` | {n_total} | {n_p0} | {n5} | {n15} | {n30} | {note} |")

    lines.extend([
        "",
        "## 2. Tỷ suất biến động giá có hướng (`Return %`) theo nhãn Sentiment",
        "",
        "| Khung sau tin | Nhãn Sentiment | Số mẫu khớp ($N$) | Trung bình (%) | Trung vị (%) | Độ lệch chuẩn (%) | Tỷ lệ nến tăng (%) |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | ---: |",
    ])

    plot_rows = []
    for h in HORIZONS:
        col = f"ret_{h}m_pct"
        for lbl in LABELS:
            vals = df.loc[df["label"] == lbl, col].dropna() if not df.empty else pd.Series(dtype=float)
            n = len(vals)
            if n == 0:
                lines.append(f"| `+{h} phút` | `{lbl}` | 0 | — (thiếu dữ liệu) | — | — | — |")
            else:
                lines.append(
                    f"| `+{h} phút` | `{lbl}` | {n} | {vals.mean():+.4f}% | {vals.median():+.4f}% | {vals.std(ddof=0):.4f}% | {(vals > 0).mean() * 100.0:.1f}% |"
                )
                for v in vals:
                    plot_rows.append({"Horizon": f"+{h}m", "Sentiment": lbl, "Return (%)": float(v), "AbsReturn (%)": abs(float(v))})

    # Section 3: Absolute Volatility |Return %| & Abnormal Volume Ratio + High-Confidence Stratification
    lines.extend([
        "",
        "## 3. Biên độ biến động tuyệt đối (`|Return %|`), Đột biến Khối lượng & Phân tầng Độ tin cậy",
        "",
        "| Nhóm tin tức | Số mẫu (`+15m`) | Trung bình `|Ret +5m|` | Trung bình `|Ret +15m|` | Trung bình `|Ret +30m|` | Trung vị tỷ lệ Volume (`15m sau / 15m trước`) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ])

    if not df.empty:
        strata = [
            ("Tin mang cảm xúc (`positive` + `negative`)", df[df["label"].isin(["positive", "negative"])]),
            ("Tin trung lập (`neutral`)", df[df["label"] == "neutral"]),
            ("Độ tin cậy FinBERT cao (`p_max >= 0.80`)", df[df["high_conf"] == True]),
            ("Độ tin cậy FinBERT vừa/thấp (`p_max < 0.80`)", df[df["high_conf"] == False]),
        ]
        for title, sub in strata:
            n15 = int(sub["abs_ret_15m_pct"].notna().sum())
            a5 = f"{sub['abs_ret_5m_pct'].dropna().mean():.4f}%" if sub["abs_ret_5m_pct"].notna().any() else "—"
            a15 = f"{sub['abs_ret_15m_pct'].dropna().mean():.4f}%" if n15 else "—"
            a30 = f"{sub['abs_ret_30m_pct'].dropna().mean():.4f}%" if sub["abs_ret_30m_pct"].notna().any() else "—"
            vr = sub["vol_ratio_15m"].dropna()
            vr_txt = f"`{vr.median():.2f}x` (N={len(vr)})" if len(vr) else "—"
            lines.append(f"| {title} | {n15} | {a5} | {a15} | {a30} | {vr_txt} |")

    # Section 4: Spearman Rank Correlation
    lines.extend([
        "",
        "## 4. Hệ số tương quan hạng Spearman ($\\rho$) giữa Điểm Sentiment ròng (`p_pos - p_neg`) và Giá",
        "",
        "| Tập mẫu khảo sát | Khung thời gian | Số mẫu ($N$) | Hệ số Spearman $\\rho$ | Giá trị $p$-value | Nhận xét thống kê |",
        "| :--- | :--- | ---: | ---: | ---: | :--- |",
    ])

    if not df.empty:
        for subset_name, sub_df in [("Toàn bộ sự kiện khớp giá", df), ("Riêng nhóm tin Độ tin cậy cao (`>= 0.80`)", df[df["high_conf"] == True])]:
            for h in HORIZONS:
                valid = sub_df[["net_sentiment", f"ret_{h}m_pct"]].dropna()
                n_v = len(valid)
                if n_v >= 4 and valid["net_sentiment"].nunique() > 1 and valid[f"ret_{h}m_pct"].nunique() > 1:
                    rho, pval = spearmanr(valid["net_sentiment"], valid[f"ret_{h}m_pct"])
                    sig = "Có ý nghĩa thống kê ($p < 0.05$)" if pval < 0.05 else "Tương quan yếu / nhiễu cao ($p \\ge 0.05$)"
                    lines.append(f"| {subset_name} | `+{h} phút` | {n_v} | `{rho:+.4f}` | `{pval:.4f}` | {sig} |")
                else:
                    lines.append(f"| {subset_name} | `+{h} phút` | {n_v} | — | — | Chưa đủ mẫu kiểm định |")

    chart_box = evidence_dir / "price_impact_boxplot.png"
    chart_scat = evidence_dir / "sentiment_volatility_scatter.png"
    if plot_rows:
        pdf = pd.DataFrame(plot_rows)
        palette = {"positive": "#16a34a", "neutral": "#64748b", "negative": "#dc2626"}

        # Figure 1: Boxplot of directional returns
        fig, ax = plt.subplots(figsize=(7.5, 4.6), dpi=150)
        sns.boxplot(data=pdf, x="Horizon", y="Return (%)", hue="Sentiment", hue_order=LABELS, palette=palette, ax=ax)
        ax.axhline(0.0, color="#0f172a", linestyle="--", linewidth=1, alpha=0.7)
        ax.set_title("Phân phối biến động giá sau tin tức (+5m / +15m / +30m) theo nhãn FinBERT")
        ax.set_xlabel("Khoảng thời gian sau khi tin xuất bản")
        ax.set_ylabel("Biến động giá (%)")
        fig.tight_layout()
        fig.savefig(chart_box, bbox_inches="tight")
        plt.close(fig)

        # Figure 2: Scatter (Net Sentiment vs +15m Return) + Mean Absolute Volatility Bar Chart
        fig2, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.5), dpi=150)
        sub15 = df.dropna(subset=["net_sentiment", "ret_15m_pct"])
        if not sub15.empty:
            sns.regplot(
                data=sub15,
                x="net_sentiment",
                y="ret_15m_pct",
                scatter_kws={"alpha": 0.7, "s": 42, "color": "#2563eb"},
                line_kws={"color": "#dc2626", "linewidth": 1.5},
                ax=ax1,
            )
        ax1.axhline(0.0, color="#64748b", linestyle=":", linewidth=1)
        ax1.axvline(0.0, color="#64748b", linestyle=":", linewidth=1)
        ax1.set_title("Tương quan Điểm Sentiment ròng vs Biến động +15 phút")
        ax1.set_xlabel("Điểm Sentiment ròng (p_positive − p_negative)")
        ax1.set_ylabel("Biến động giá sau +15 phút (%)")

        sns.barplot(
            data=pdf,
            x="Horizon",
            y="AbsReturn (%)",
            hue="Sentiment",
            hue_order=LABELS,
            palette=palette,
            errorbar=None,
            ax=ax2,
        )
        ax2.set_title("Biên độ dao động tuyệt đối trung bình |Return (%)|")
        ax2.set_xlabel("Khoảng thời gian sau tin")
        ax2.set_ylabel("Trung bình |Return| (%)")
        fig2.tight_layout()
        fig2.savefig(chart_scat, bbox_inches="tight")
        plt.close(fig2)

        lines.extend([
            "",
            "## 5. Biểu đồ thực nghiệm",
            "",
            "- Phân phối biến động có hướng: `price_impact_boxplot.png`.",
            "- Tương quan điểm Sentiment ròng & biên độ dao động tuyệt đối: `sentiment_volatility_scatter.png`.",
        ])

    csv_path = evidence_dir / "nv14_matched_events.csv"
    if not df.empty:
        df.to_csv(csv_path, index=False, encoding="utf-8")

    md_path = evidence_dir / "nv14_price_impact.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved NV 14 report -> {md_path}")
    return {"candle_rows": n_candles, "news_rows": n_news, "matched_rows": len(plot_rows)}


if __name__ == "__main__":
    analyze_price_impact()
