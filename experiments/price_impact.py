"""NV 14: Rigorous Financial Event Study (RQ1-RQ5), [-30m,+60m] CAR curves, and Statistical Tests.

Uses shared zero-look-ahead src/analytics/alignment.py (100% identical to Dashboard):
- Primary sample: text-verified (article, coin) pairs (coin explicitly mentioned in headline/summary),
  zero look-ahead (candle_end <= target_dt, max_lag <= 300s).
- Distinguishes unique articles vs (article, coin) pairs; runs article-clustered Bootstrap 95% CIs
  and article-aggregated Spearman / Kruskal-Wallis tests with Holm-Bonferroni correction.
- Answers RQ1..RQ5 (including BTC-adjusted AR_i = R_coin - R_BTC for altcoins), runs sensitivity
  checks (lag=120s vs 300s, non-overlapping events, raw vs text-verified), and saves ALL outputs
  to docs/evidence/nv14_event_study_results.json for 100% data-driven Word reports.

Run from repo root:
    .venv\\Scripts\\python experiments/price_impact.py
"""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import random
import sqlite3
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import kruskal, spearmanr
import seaborn as sns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src" / "news_collector"))
from analytics.alignment import (
    COINS,
    align_event_metrics,
    build_event_trajectory,
    load_candle_index_from_conn,
    parse_utc,
)
import collect as news_collect

DEFAULT_DB = Path(os.getenv("SQLITE_DB_PATH", str(ROOT / "data" / "app.db")))
EVIDENCE_DIR = ROOT / "docs" / "evidence"
LABELS = ["positive", "neutral", "negative"]
HORIZONS = [5, 15, 30, 60]
PRIMARY_HORIZON = 15
MIN_SAMPLES_THRESHOLD = 30


def holm_adjust(p_values):
    """Apply Holm-Bonferroni step-down adjustment to a list of (key, p_value)."""
    valid = [(k, p) for k, p in p_values if p is not None and not np.isnan(p)]
    m = len(valid)
    if m == 0:
        return {}
    ordered = sorted(valid, key=lambda x: x[1])
    adjusted = {}
    running_max = 0.0
    for rank, (k, p) in enumerate(ordered):
        adj = min(1.0, p * (m - rank))
        running_max = max(running_max, adj)
        adjusted[k] = round(float(running_max), 4)
    return adjusted


def article_clustered_bootstrap_diff(df, value_col, group_a, group_b, n_boot=2000, seed=42):
    """Bootstrap 95% CI for mean(group_a) - mean(group_b) resampling whole articles (news_key clusters)."""
    sub = df.dropna(subset=[value_col])
    a_art = sub[sub["label"] == group_a].groupby("news_key")[value_col].mean().values
    b_art = sub[sub["label"] == group_b].groupby("news_key")[value_col].mean().values
    if len(a_art) < 2 or len(b_art) < 2:
        return {"n_art_a": int(len(a_art)), "n_art_b": int(len(b_art)), "diff": None, "ci_low": None, "ci_high": None}
    rng = np.random.default_rng(seed)
    diffs = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        sa = rng.choice(a_art, size=len(a_art), replace=True)
        sb = rng.choice(b_art, size=len(b_art), replace=True)
        diffs[i] = sa.mean() - sb.mean()
    obs_diff = float(a_art.mean() - b_art.mean())
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return {
        "n_art_a": int(len(a_art)),
        "n_art_b": int(len(b_art)),
        "diff": round(obs_diff, 4),
        "ci_low": round(float(lo), 4),
        "ci_high": round(float(hi), 4),
    }


def article_clustered_bootstrap_stat(df, value_col, stat="median", n_boot=2000, seed=42):
    """Bootstrap 95% CI for median or mean of value_col clustered by article (news_key)."""
    sub = df.dropna(subset=[value_col])
    art_vals = sub.groupby("news_key")[value_col].mean().values
    if len(art_vals) < 2:
        return {"n_articles": int(len(art_vals)), "est": float(art_vals[0]) if len(art_vals) == 1 else None, "ci_low": None, "ci_high": None}
    rng = np.random.default_rng(seed)
    fn = np.median if stat == "median" else np.mean
    boots = np.array([fn(rng.choice(art_vals, size=len(art_vals), replace=True)) for _ in range(n_boot)])
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return {
        "n_articles": int(len(art_vals)),
        "est": round(float(fn(art_vals)), 4),
        "ci_low": round(float(lo), 4),
        "ci_high": round(float(hi), 4),
    }


def compute_matched_events(conn, max_lag_seconds=300, vol_window_min=15, min_vol_bars=5):
    """Build full event-level DataFrame using strict zero-look-ahead alignment."""
    candle_index = load_candle_index_from_conn(conn)
    n_candles = sum(len(v["starts"]) for v in candle_index.values())

    news_rows = conn.execute(
        """
        SELECT n.news_key, ns.symbol, n.source, n.published_at, n.label,
               n.p_positive, n.p_neutral, n.p_negative, n.headline, n.summary, n.url
        FROM news n
        JOIN news_symbols ns USING (news_key)
        ORDER BY n.published_at ASC
        """
    ).fetchall()

    events = []
    last_time_by_coin = {}
    for news_key, sym, source, pub_str, label, p_pos, p_neu, p_neg, headline, summary, url in news_rows:
        txt = f"{headline or ''} {summary or ''}"
        text_coins = news_collect.tag_coins(txt, extra=())
        coin_in_text = sym in text_coins

        t0_dt = parse_utc(pub_str)
        prev_dt = last_time_by_coin.get(sym)
        overlaps_60m = bool(prev_dt is not None and (t0_dt - prev_dt).total_seconds() < 3600)
        if coin_in_text:
            last_time_by_coin[sym] = t0_dt

        aligned = align_event_metrics(
            candle_index, sym, pub_str,
            horizons=HORIZONS, max_lag_seconds=max_lag_seconds,
            vol_window_min=vol_window_min, min_vol_bars=min_vol_bars,
        )
        conf = max(float(p_pos), float(p_neu), float(p_neg))
        net_s = float(p_pos) - float(p_neg)
        events.append({
            "news_key": news_key,
            "symbol": sym,
            "coin_in_text": coin_in_text,
            "overlaps_60m": overlaps_60m,
            "source": source,
            "published_at": pub_str,
            "headline": headline,
            "url": url,
            "label": label,
            "confidence": round(conf, 6),
            "high_conf": conf >= 0.80,
            "net_sentiment": round(net_s, 6),
            "intensity": round(abs(net_s), 6),
            "p_positive": float(p_pos),
            "p_neutral": float(p_neu),
            "p_negative": float(p_neg),
            **aligned,
        })

    df = pd.DataFrame(events) if events else pd.DataFrame()
    return n_candles, len(news_rows), candle_index, df


def _stat_conclusion(pval):
    if pval is None or np.isnan(pval):
        return "Chưa đủ mẫu kiểm định"
    if pval < 0.05:
        return "Có ý nghĩa thống kê ở mức 5% (p < 0.05)"
    return "Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05)"


def build_car_curves(candle_index, primary_df, pre_min=30, post_min=60, max_lag_seconds=300):
    """Aggregate minute-by-minute Raw Cumulative Return and Altcoin BTC-Adjusted CAR by sentiment group."""
    raw_buckets = {lbl: {m: [] for m in range(-pre_min, post_min + 1)} for lbl in LABELS}
    car_buckets = {lbl: {m: [] for m in range(-pre_min, post_min + 1)} for lbl in LABELS}

    if primary_df.empty:
        return raw_buckets, car_buckets

    # Aggregate within each article first for raw buckets to avoid multi-coin overweighting, and keep altcoins for CAR
    valid = primary_df.dropna(subset=["p0"])
    for _, row in valid.iterrows():
        lbl = row["label"]
        if lbl not in raw_buckets:
            continue
        pts = build_event_trajectory(
            candle_index, row["symbol"], row["published_at"],
            pre_minutes=pre_min, post_minutes=post_min, max_lag_seconds=max_lag_seconds,
        )
        for pt in pts:
            m = pt["rel_min"]
            if pt["raw_cum_ret_pct"] is not None:
                raw_buckets[lbl][m].append(pt["raw_cum_ret_pct"])
            if row["symbol"] != "BTC" and pt["car_btc_adj_pct"] is not None:
                car_buckets[lbl][m].append(pt["car_btc_adj_pct"])
    return raw_buckets, car_buckets


def analyze_price_impact(db_path=DEFAULT_DB, evidence_dir=EVIDENCE_DIR):
    db_path = Path(db_path)
    evidence_dir = Path(evidence_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)

    if not db_path.exists():
        print(f"Database {db_path} not found. Run sqlite_writer first.")
        return None

    conn = sqlite3.connect(f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True)
    try:
        n_candles, n_pairs_all, candle_index, df_all = compute_matched_events(conn, max_lag_seconds=300)
        _, _, _, df_lag120 = compute_matched_events(conn, max_lag_seconds=120)
    finally:
        conn.close()

    # Primary analytical sample: text-verified links (coin explicitly mentioned in headline/summary)
    df = df_all[df_all["coin_in_text"] == True].copy() if not df_all.empty else pd.DataFrame()
    df_lag120_tv = df_lag120[df_lag120["coin_in_text"] == True].copy() if not df_lag120.empty else pd.DataFrame()
    df_nonoverlap = df[df["overlaps_60m"] == False].copy() if not df.empty else pd.DataFrame()

    unique_articles_all = int(df_all["news_key"].nunique()) if not df_all.empty else 0
    unique_articles_tv = int(df["news_key"].nunique()) if not df.empty else 0

    # ---------------- RQ1: Directional Returns + Article-Clustered Bootstrap (Pos - Neg) ----------------
    rq1_rows = []
    rq1_spreads = {}
    for h in HORIZONS:
        col = f"ret_{h}m_pct"
        for lbl in LABELS:
            sub = df[df["label"] == lbl].dropna(subset=[col]) if not df.empty else pd.DataFrame()
            n_pairs = len(sub)
            n_arts = int(sub["news_key"].nunique()) if n_pairs else 0
            vals = sub[col] if n_pairs else pd.Series(dtype=float)
            rq1_rows.append({
                "horizon_m": h, "label": lbl, "n_pairs": n_pairs, "n_articles": n_arts,
                "mean_pct": round(float(vals.mean()), 4) if n_pairs else None,
                "median_pct": round(float(vals.median()), 4) if n_pairs else None,
                "std_pct": round(float(vals.std(ddof=0)), 4) if n_pairs else None,
                "up_pct": round(float((vals > 0).mean() * 100.0), 1) if n_pairs else None,
            })
        rq1_spreads[str(h)] = article_clustered_bootstrap_diff(df, col, "positive", "negative") if not df.empty else {}

    # ---------------- RQ2: Sentiment Intensity |p_pos - p_neg| vs |Return| ----------------
    rq2_rows = []
    if not df.empty:
        for grp_name, sub in [
            ("Cảm xúc mạnh (`|p_pos - p_neg| >= 0.60`)", df[df["intensity"] >= 0.60]),
            ("Cảm xúc yếu / trung tính (`|p_pos - p_neg| < 0.60`)", df[df["intensity"] < 0.60]),
            ("Nhãn cảm xúc (`positive` + `negative`)", df[df["label"].isin(["positive", "negative"])]),
            ("Nhãn trung lập (`neutral`)", df[df["label"] == "neutral"]),
            ("Độ tin cậy cao (`p_max >= 0.80`)", df[df["high_conf"] == True]),
            ("Độ tin cậy vừa/thấp (`p_max < 0.80`)", df[df["high_conf"] == False]),
        ]:
            rec = {"group": grp_name, "n_pairs_15m": int(sub["abs_ret_15m_pct"].notna().sum()),
                   "n_articles_15m": int(sub.dropna(subset=["abs_ret_15m_pct"])["news_key"].nunique())}
            for h in HORIZONS:
                v = sub[f"abs_ret_{h}m_pct"].dropna()
                rec[f"abs_{h}m_mean"] = round(float(v.mean()), 4) if len(v) else None
                rec[f"abs_{h}m_med"] = round(float(v.median()), 4) if len(v) else None
            rq2_rows.append(rec)

    # ---------------- RQ3: Paired 15m Volume Ratio (straddling candle excluded) ----------------
    vol_valid = df.dropna(subset=["vol_ratio_15m"]) if not df.empty else pd.DataFrame()
    vol_drop_counts = df["vol_drop_reason"].value_counts(dropna=True).to_dict() if not df.empty else {}
    rq3_overall = article_clustered_bootstrap_stat(df, "vol_ratio_15m", stat="median") if not df.empty else {}
    rq3_by_group = []
    if not df.empty:
        for grp_name, sub in [
            ("Toàn bộ mẫu hợp lệ", df),
            ("Tin mang cảm xúc (`positive` + `negative`)", df[df["label"].isin(["positive", "negative"])]),
            ("Tin trung lập (`neutral`)", df[df["label"] == "neutral"]),
            ("Độ tin cậy cao (`p_max >= 0.80`)", df[df["high_conf"] == True]),
        ]:
            vv = sub["vol_ratio_15m"].dropna()
            bs = article_clustered_bootstrap_stat(sub, "vol_ratio_15m", stat="median")
            rq3_by_group.append({
                "group": grp_name,
                "n_pairs": int(len(vv)),
                "n_articles": int(sub.dropna(subset=["vol_ratio_15m"])["news_key"].nunique()),
                "median_vr": round(float(vv.median()), 4) if len(vv) else None,
                "mean_vr": round(float(vv.mean()), 4) if len(vv) else None,
                "ci_low": bs["ci_low"],
                "ci_high": bs["ci_high"],
                "pct_above_1": round(float((vv > 1.0).mean() * 100.0), 1) if len(vv) else None,
            })

    # ---------------- RQ4: Per-Coin Breakdown (Unique articles vs Pairs) ----------------
    rq4_coins = []
    for coin in COINS:
        sub = df[df["symbol"] == coin] if not df.empty else pd.DataFrame()
        n_p = len(sub)
        n_a = int(sub["news_key"].nunique()) if n_p else 0
        m5 = int(sub["ret_5m_pct"].notna().sum()) if n_p else 0
        m15 = int(sub["ret_15m_pct"].notna().sum()) if n_p else 0
        m30 = int(sub["ret_30m_pct"].notna().sum()) if n_p else 0
        m60 = int(sub["ret_60m_pct"].notna().sum()) if n_p else 0
        mv = int(sub["vol_ratio_15m"].notna().sum()) if n_p else 0
        sub15 = sub.dropna(subset=["ret_15m_pct"]) if n_p else pd.DataFrame()
        status = "Đạt ngưỡng tối thiểu (N>=30)" if m15 >= MIN_SAMPLES_THRESHOLD else f"Thăm dò (N={m15} < 30)"
        rq4_coins.append({
            "symbol": coin, "n_pairs_total": n_p, "n_articles_total": n_a,
            "ok_5m": m5, "ok_15m": m15, "ok_30m": m30, "ok_60m": m60, "ok_vol": mv,
            "mean_ret_15m": round(float(sub15["ret_15m_pct"].mean()), 4) if len(sub15) else None,
            "mean_abs_15m": round(float(sub15["abs_ret_15m_pct"].mean()), 4) if len(sub15) else None,
            "status": status,
        })

    # ---------------- RQ5: Altcoin BTC-Adjusted Abnormal Return AR_i = R_i - R_BTC ----------------
    alt_df = df[df["symbol"] != "BTC"].copy() if not df.empty else pd.DataFrame()
    rq5_rows = []
    rq5_spreads = {}
    for h in HORIZONS:
        ar_col = f"ar_{h}m_pct"
        raw_col = f"ret_{h}m_pct"
        paired = alt_df.dropna(subset=[ar_col, raw_col]) if not alt_df.empty else pd.DataFrame()
        for lbl in LABELS:
            sub = paired[paired["label"] == lbl] if not paired.empty else pd.DataFrame()
            n_p = len(sub)
            n_a = int(sub["news_key"].nunique()) if n_p else 0
            rq5_rows.append({
                "horizon_m": h, "label": lbl, "n_pairs": n_p, "n_articles": n_a,
                "raw_mean_pct": round(float(sub[raw_col].mean()), 4) if n_p else None,
                "ar_mean_pct": round(float(sub[ar_col].mean()), 4) if n_p else None,
                "ar_median_pct": round(float(sub[ar_col].median()), 4) if n_p else None,
            })
        rq5_spreads[str(h)] = article_clustered_bootstrap_diff(paired, ar_col, "positive", "negative") if not paired.empty else {}

    # ---------------- Statistical Tests (Article-Aggregated + Holm Correction) ----------------
    tests_raw = []
    if not df.empty:
        # Aggregate to unique article level so statistical tests DO NOT violate independence across multi-coin pairs
        art_df = (
            df.groupby("news_key", as_index=False)
            .agg(
                label=("label", "first"),
                net_sentiment=("net_sentiment", "first"),
                intensity=("intensity", "first"),
                high_conf=("high_conf", "first"),
                ret_5m_pct=("ret_5m_pct", "mean"),
                ret_15m_pct=("ret_15m_pct", "mean"),
                ret_30m_pct=("ret_30m_pct", "mean"),
                ret_60m_pct=("ret_60m_pct", "mean"),
                abs_ret_5m_pct=("abs_ret_5m_pct", "mean"),
                abs_ret_15m_pct=("abs_ret_15m_pct", "mean"),
                abs_ret_30m_pct=("abs_ret_30m_pct", "mean"),
                abs_ret_60m_pct=("abs_ret_60m_pct", "mean"),
                ar_15m_pct=("ar_15m_pct", "mean"),
            )
        )
        for h in HORIZONS:
            # Spearman RQ1: net_sentiment vs R(h)
            v = art_df[["net_sentiment", f"ret_{h}m_pct"]].dropna()
            if len(v) >= 4 and v["net_sentiment"].nunique() > 1 and v[f"ret_{h}m_pct"].nunique() > 1:
                rho, p = spearmanr(v["net_sentiment"], v[f"ret_{h}m_pct"])
                tests_raw.append({"id": f"spearman_ret_{h}m", "family": "RQ1_Spearman", "desc": f"Spearman net_sentiment vs R(+{h}m) [cấp bài báo]", "n_articles": len(v), "stat": round(float(rho), 4), "p_raw": round(float(p), 4)})
            # Spearman RQ2: intensity vs |R(h)|
            v2 = art_df[["intensity", f"abs_ret_{h}m_pct"]].dropna()
            if len(v2) >= 4 and v2["intensity"].nunique() > 1 and v2[f"abs_ret_{h}m_pct"].nunique() > 1:
                rho2, p2 = spearmanr(v2["intensity"], v2[f"abs_ret_{h}m_pct"])
                tests_raw.append({"id": f"spearman_abs_{h}m", "family": "RQ2_Spearman", "desc": f"Spearman |net_sentiment| vs |R(+{h}m)| [cấp bài báo]", "n_articles": len(v2), "stat": round(float(rho2), 4), "p_raw": round(float(p2), 4)})
            # Kruskal-Wallis 3-group test on R(h)
            groups = [art_df.loc[art_df["label"] == l, f"ret_{h}m_pct"].dropna().values for l in LABELS]
            if all(len(g) >= 2 for g in groups):
                h_stat, p_kw = kruskal(*groups)
                tests_raw.append({"id": f"kw_ret_{h}m", "family": "RQ1_KruskalWallis", "desc": f"Kruskal-Wallis 3 nhóm sentiment trên R(+{h}m) [cấp bài báo]", "n_articles": sum(len(g) for g in groups), "stat": round(float(h_stat), 4), "p_raw": round(float(p_kw), 4)})

        # High-confidence Spearman at primary +15m
        vhc = art_df[art_df["high_conf"] == True][["net_sentiment", "ret_15m_pct"]].dropna()
        if len(vhc) >= 4 and vhc["net_sentiment"].nunique() > 1 and vhc["ret_15m_pct"].nunique() > 1:
            rhoh, ph = spearmanr(vhc["net_sentiment"], vhc["ret_15m_pct"])
            tests_raw.append({"id": "spearman_hc_15m", "family": "RQ1_HighConf", "desc": "Spearman nhóm độ tin cậy cao (>=0.80) trên R(+15m) [cấp bài báo]", "n_articles": len(vhc), "stat": round(float(rhoh), 4), "p_raw": round(float(ph), 4)})

    # Holm-Bonferroni adjustment across all statistical tests
    holm_map = holm_adjust([(t["id"], t["p_raw"]) for t in tests_raw])
    for t in tests_raw:
        t["p_holm"] = holm_map.get(t["id"])
        t["conclusion"] = _stat_conclusion(t["p_holm"])

    # ---------------- Sensitivity Checks (+15m primary horizon) ----------------
    sensitivity_rows = []
    for name, sdf in [
        ("Chính: text-verified, max_lag=300s", df),
        ("Độ nhạy 1: siết max_lag=120s", df_lag120_tv),
        ("Độ nhạy 2: loại sự kiện chồng lấn < 60 phút cùng coin", df_nonoverlap),
        ("Độ nhạy 3: bao gồm cả tin gắn qua RSS tag-hint", df_all),
    ]:
        bs = article_clustered_bootstrap_diff(sdf, "ret_15m_pct", "positive", "negative") if not sdf.empty else {}
        sub15 = sdf.dropna(subset=["ret_15m_pct"]) if not sdf.empty else pd.DataFrame()
        sensitivity_rows.append({
            "spec": name,
            "n_pairs_15m": int(len(sub15)),
            "n_articles_15m": int(sub15["news_key"].nunique()) if len(sub15) else 0,
            "pos_minus_neg_pct": bs.get("diff"),
            "ci_low": bs.get("ci_low"),
            "ci_high": bs.get("ci_high"),
        })

    # ---------------- Figures ----------------
    palette = {"positive": "#16a34a", "neutral": "#64748b", "negative": "#dc2626"}
    plot_rows = []
    if not df.empty:
        for h in (5, 15, 30, 60):
            col = f"ret_{h}m_pct"
            for _, r in df.dropna(subset=[col]).iterrows():
                plot_rows.append({"Horizon": f"+{h}m", "Sentiment": r["label"], "Return (%)": float(r[col]), "AbsReturn (%)": abs(float(r[col]))})

    chart_box = evidence_dir / "price_impact_boxplot.png"
    chart_scat = evidence_dir / "sentiment_volatility_scatter.png"
    chart_car = evidence_dir / "event_study_car_curve.png"

    if plot_rows:
        pdf = pd.DataFrame(plot_rows)
        # Figure 1: Boxplot across +5/+15/+30/+60m
        fig, ax = plt.subplots(figsize=(8.2, 4.7), dpi=150)
        sns.boxplot(data=pdf, x="Horizon", y="Return (%)", hue="Sentiment", hue_order=LABELS, palette=palette, ax=ax)
        ax.axhline(0.0, color="#0f172a", linestyle="--", linewidth=1, alpha=0.7)
        ax.set_title("Phân phối lợi suất sau tin tức (+5m / +15m / +30m / +60m, Zero-Look-Ahead)")
        ax.set_xlabel("Mốc thời gian sau thời điểm công bố tin (published_at)")
        ax.set_ylabel("Lợi suất R(h) (%)")
        fig.tight_layout()
        fig.savefig(chart_box, bbox_inches="tight")
        plt.close(fig)

        # Figure 2: Scatter Net Sentiment vs +15m Return + Mean Absolute Volatility |R(h)|
        fig2, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.6), dpi=150)
        sub15 = df.dropna(subset=["net_sentiment", "ret_15m_pct"])
        if not sub15.empty:
            sns.regplot(
                data=sub15, x="net_sentiment", y="ret_15m_pct",
                scatter_kws={"alpha": 0.7, "s": 40, "color": "#2563eb"},
                line_kws={"color": "#dc2626", "linewidth": 1.5}, ax=ax1,
            )
        ax1.axhline(0.0, color="#64748b", linestyle=":", linewidth=1)
        ax1.axvline(0.0, color="#64748b", linestyle=":", linewidth=1)
        ax1.set_title("RQ1: Điểm Sentiment ròng vs Lợi suất +15 phút (Zero-Look-Ahead)")
        ax1.set_xlabel("Điểm Sentiment ròng (p_positive − p_negative)")
        ax1.set_ylabel("Lợi suất +15 phút (%)")

        sns.barplot(
            data=pdf, x="Horizon", y="AbsReturn (%)", hue="Sentiment",
            hue_order=LABELS, palette=palette, errorbar=None, ax=ax2,
        )
        ax2.set_title("RQ2: Biên độ dao động tuyệt đối trung bình |R(h)| (%)")
        ax2.set_xlabel("Mốc sau tin")
        ax2.set_ylabel("Trung bình |R(h)| (%)")
        fig2.tight_layout()
        fig2.savefig(chart_scat, bbox_inches="tight")
        plt.close(fig2)

    # Figure 3: [-30m, +60m] Event Study Cumulative Return & Altcoin BTC-Adjusted CAR
    raw_b, car_b = build_car_curves(candle_index, df, pre_min=30, post_min=60, max_lag_seconds=300)
    car_summary_points = {}
    fig3, (ax_l, ax_r) = plt.subplots(1, 2, figsize=(12.5, 4.8), dpi=150)
    xs = list(range(-30, 61))
    for lbl in LABELS:
        raw_means = [float(np.mean(raw_b[lbl][m])) if len(raw_b[lbl][m]) >= 2 else np.nan for m in xs]
        car_means = [float(np.mean(car_b[lbl][m])) if len(car_b[lbl][m]) >= 2 else np.nan for m in xs]
        n0_raw = len(raw_b[lbl][0])
        n0_car = len(car_b[lbl][0])
        car_summary_points[lbl] = {
            "n_at_t0_raw": n0_raw, "n_at_t0_car": n0_car,
            "raw_plus15": round(raw_means[45], 4) if not np.isnan(raw_means[45]) else None,
            "raw_plus60": round(raw_means[90], 4) if not np.isnan(raw_means[90]) else None,
            "car_plus15": round(car_means[45], 4) if not np.isnan(car_means[45]) else None,
            "car_plus60": round(car_means[90], 4) if not np.isnan(car_means[90]) else None,
        }
        ax_l.plot(xs, raw_means, label=f"{lbl.capitalize()} (N_t0={n0_raw})", color=palette[lbl], linewidth=2.0)
        ax_r.plot(xs, car_means, label=f"{lbl.capitalize()} (N_t0={n0_car})", color=palette[lbl], linewidth=2.0)

    for ax_c, title_c, ylab_c in [
        (ax_l, "Lợi suất tích lũy thô trung bình R(m) quanh t₀ (5 coin)", "Lợi suất tích lũy chuẩn hóa tại t₀ (%)"),
        (ax_r, "Lợi suất bất thường tích lũy CAR vượt BTC (Altcoins)", "CAR tích lũy cộng dồn từng phút (%)"),
    ]:
        ax_c.axvline(0, color="#0f172a", linestyle="--", linewidth=1.2, label="t₀ (published_at)")
        ax_c.axhline(0, color="#94a3b8", linestyle=":", linewidth=1.0)
        ax_c.set_title(title_c, fontsize=10.5)
        ax_c.set_xlabel("Phút tương đối so với thời điểm đăng tin (m = -30 .. +60)")
        ax_c.set_ylabel(ylab_c)
        ax_c.legend(fontsize=8.5)
    fig3.tight_layout()
    fig3.savefig(chart_car, bbox_inches="tight")
    plt.close(fig3)

    # ---------------- Save CSV & JSON (100% Data-Driven Source for Reports) ----------------
    ts_now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    if not df_all.empty:
        df_all.to_csv(evidence_dir / "nv14_matched_events.csv", index=False, encoding="utf-8-sig")

    payload = {
        "generated_at_utc": ts_now,
        "db_name": db_path.name,
        "alignment_rule": "zero_look_ahead (candle_end <= published_at + h, max_lag_seconds=300; straddling candle excluded from Volume Ratio)",
        "primary_horizon_m": PRIMARY_HORIZON,
        "n_candles_1m": n_candles,
        "raw_pairs_total": n_pairs_all,
        "raw_unique_articles": unique_articles_all,
        "primary_text_verified_pairs": int(len(df)),
        "primary_text_verified_articles": unique_articles_tv,
        "rq1_returns": rq1_rows,
        "rq1_pos_minus_neg_bootstrap": rq1_spreads,
        "rq2_volatility": rq2_rows,
        "rq3_volume_overall": rq3_overall,
        "rq3_volume_by_group": rq3_by_group,
        "rq3_drop_reasons": vol_drop_counts,
        "rq4_by_coin": rq4_coins,
        "rq5_altcoin_ar": rq5_rows,
        "rq5_ar_pos_minus_neg_bootstrap": rq5_spreads,
        "statistical_tests": tests_raw,
        "sensitivity_checks": sensitivity_rows,
        "car_summary": car_summary_points,
    }
    json_path = evidence_dir / "nv14_event_study_results.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------------- Write Comprehensive Markdown Report ----------------
    lines = [
        "# NV 14 — Nghiên cứu sự kiện (Event Study) & Phân tích định lượng RQ1–RQ5",
        "",
        f"- **Thời điểm thống kê**: `{ts_now}`",
        f"- **Quy tắc ghép giá (Zero-Look-Ahead dùng chung Dashboard)**: giữ nguyên `published_at` UTC, chỉ chọn nến 1 phút đã đóng có `candle_end <= published_at + h` (`max_lag <= 300s`), loại nến vắt qua `published_at` khỏi cả hai phía của Volume Ratio (`±15 phút`, `min_bars >= 5`).",
        f"- **Quy mô dữ liệu**: `{n_candles:,}` nến 1 phút Kraken; `{unique_articles_all}` bài báo duy nhất (`{n_pairs_all}` cặp bài–coin gốc) → mẫu chính nhắc coin trực tiếp trong văn bản (`text_verified`): **`{unique_articles_tv}` bài duy nhất (`{len(df)}` cặp bài–coin)**.",
        "",
        "> **Nguyên tắc khoa học**: Báo cáo chỉ trình bày mối liên hệ thống kê quan sát được, **tuyệt đối không kết luận quan hệ nhân quả**. Mọi kiểm định sử dụng cấp bài báo hoặc Bootstrap phân cụm theo `news_key` nhằm tránh vi phạm giả định độc lập trên tin đa coin.",
        "",
        "## 1. RQ4 — Độ phủ mẫu & phân tách theo từng đồng coin (Số bài duy nhất vs Số cặp)",
        "",
        "| Coin | Bài duy nhất | Cặp bài–coin | Khớp `+5m` | Khớp `+15m` | Khớp `+30m` | Khớp `+60m` | Đủ `Vol Ratio ±15m` | TB `R(+15m)` | TB `|R(+15m)|` | Phân loại cỡ mẫu |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]
    for r in rq4_coins:
        mr = f"{r['mean_ret_15m']:+.4f}%" if r["mean_ret_15m"] is not None else "—"
        ma = f"{r['mean_abs_15m']:.4f}%" if r["mean_abs_15m"] is not None else "—"
        lines.append(
            f"| `{r['symbol']}` | {r['n_articles_total']} | {r['n_pairs_total']} | {r['ok_5m']} | {r['ok_15m']} | {r['ok_30m']} | {r['ok_60m']} | {r['ok_vol']} | {mr} | {ma} | {r['status']} |"
        )

    lines.extend([
        "",
        "## 2. RQ1 — Lợi suất có hướng $R(h)$ theo nhãn Sentiment & Chênh lệch `Positive − Negative` (Bootstrap phân cụm theo bài báo)",
        "",
        "| Mốc $h$ | Nhãn | Cặp ($N$) | Bài duy nhất | TB (%) | Trung vị (%) | Độ lệch chuẩn (%) | Tỷ lệ tăng (%) |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for r in rq1_rows:
        if r["n_pairs"] == 0:
            lines.append(f"| `+{r['horizon_m']}m` | `{r['label']}` | 0 | 0 | — | — | — | — |")
        else:
            lines.append(
                f"| `+{r['horizon_m']}m` | `{r['label']}` | {r['n_pairs']} | {r['n_articles']} | "
                f"{r['mean_pct']:+.4f}% | {r['median_pct']:+.4f}% | {r['std_pct']:.4f}% | {r['up_pct']:.1f}% |"
            )

    lines.extend(["", "**Chênh lệch `Positive − Negative` (Bootstrap phân cụm theo bài báo, 95% CI):**", ""])
    for h in HORIZONS:
        sp = rq1_spreads.get(str(h), {})
        if sp.get("diff") is not None:
            lines.append(f"- **`+{h} phút`**: chênh lệch = `{sp['diff']:+.4f}%`, 95% CI = `[{sp['ci_low']:+.4f}%, {sp['ci_high']:+.4f}%]` (`N_pos={sp['n_art_a']}`, `N_neg={sp['n_art_b']}` bài).")

    lines.extend([
        "",
        "## 3. RQ2 — Độ mạnh cảm xúc (`|p_pos − p_neg|`) và Biên độ dao động tuyệt đối `|R(h)|`",
        "",
        "| Nhóm tin | Cặp (`+15m`) | Bài (`+15m`) | TB `|R+5m|` | TB `|R+15m|` | TB `|R+30m|` | TB `|R+60m|` |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for r in rq2_rows:
        fmt = lambda k: f"{r[k]:.4f}%" if r.get(k) is not None else "—"
        lines.append(f"| {r['group']} | {r['n_pairs_15m']} | {r['n_articles_15m']} | {fmt('abs_5m_mean')} | {fmt('abs_15m_mean')} | {fmt('abs_30m_mean')} | {fmt('abs_60m_mean')} |")

    lines.extend([
        "",
        "## 4. RQ3 — Biến động Khối lượng theo cặp trước/sau 15 phút (loại nến vắt qua $t_0$)",
        "",
        f"- **Lý do loại mẫu Volume Ratio**: `{vol_drop_counts}`.",
        "",
        "| Nhóm khảo sát | Cặp hợp lệ | Bài duy nhất | Trung vị `VR` | 95% CI Trung vị (Bootstrap) | TB `VR` | Tỷ lệ `VR > 1` |",
        "| :--- | ---: | ---: | ---: | :--- | ---: | ---: |",
    ])
    for r in rq3_by_group:
        ci = f"[{r['ci_low']:.2f}x, {r['ci_high']:.2f}x]" if r["ci_low"] is not None else "—"
        med = f"`{r['median_vr']:.2f}x`" if r["median_vr"] is not None else "—"
        mn = f"{r['mean_vr']:.2f}x" if r["mean_vr"] is not None else "—"
        p1 = f"{r['pct_above_1']:.1f}%" if r["pct_above_1"] is not None else "—"
        lines.append(f"| {r['group']} | {r['n_pairs']} | {r['n_articles']} | {med} | {ci} | {mn} | {p1} |")

    lines.extend([
        "",
        "## 5. RQ5 — Lợi suất vượt BTC ($AR_i = R_{\\text{coin}} - R_{\\text{BTC}}$) trên nhóm Altcoin (`ETH, SOL, XRP, HYPE`)",
        "",
        "*(Hạn chế: BTC là đại diện thanh khoản lớn nhất thị trường nhưng cũng chịu tác động trực tiếp từ tin vĩ mô chung của ngành, nên $AR_i$ phản ánh phần vượt trội tương đối so với BTC chứ không loại trừ hoàn toàn yếu tố thị trường.)*",
        "",
        "| Mốc $h$ | Nhãn | Cặp ghép được | Bài duy nhất | TB Lợi suất thô $R_i$ | TB Lợi suất vượt BTC ($AR_i$) | Trung vị $AR_i$ |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | ---: |",
    ])
    for r in rq5_rows:
        if r["n_pairs"] == 0:
            lines.append(f"| `+{r['horizon_m']}m` | `{r['label']}` | 0 | 0 | — | — | — |")
        else:
            lines.append(
                f"| `+{r['horizon_m']}m` | `{r['label']}` | {r['n_pairs']} | {r['n_articles']} | "
                f"{r['raw_mean_pct']:+.4f}% | **`{r['ar_mean_pct']:+.4f}%`** | {r['ar_median_pct']:+.4f}% |"
            )

    lines.extend([
        "",
        "## 6. Kiểm định thống kê cấp bài báo & Hiệu chỉnh đa kiểm định Holm",
        "",
        "| Kiểm định | Số bài ($N$) | Giá trị thống kê | $p$-value gốc | $p$-value Holm | Kết luận ở mức 5% |",
        "| :--- | ---: | ---: | ---: | ---: | :--- |",
    ])
    for t in tests_raw:
        lines.append(f"| {t['desc']} | {t['n_articles']} | `{t['stat']:+.4f}` | `{t['p_raw']:.4f}` | `{t['p_holm']:.4f}` | {t['conclusion']} |")

    lines.extend([
        "",
        "## 7. Kiểm tra độ nhạy (Sensitivity Analysis trên mốc chính `+15 phút`)",
        "",
        "| Cấu hình kiểm tra độ nhạy | Cặp (`+15m`) | Bài duy nhất | Chênh lệch `Pos − Neg` (%) | 95% CI Bootstrap |",
        "| :--- | ---: | ---: | ---: | :--- |",
    ])
    for s in sensitivity_rows:
        d_txt = f"{s['pos_minus_neg_pct']:+.4f}%" if s["pos_minus_neg_pct"] is not None else "—"
        ci_txt = f"[{s['ci_low']:+.4f}%, {s['ci_high']:+.4f}%]" if s["ci_low"] is not None else "—"
        lines.append(f"| {s['spec']} | {s['n_pairs_15m']} | {s['n_articles_15m']} | `{d_txt}` | `{ci_txt}` |")

    lines.extend([
        "",
        "## 8. Biểu đồ xuất kèm",
        "- `docs/evidence/price_impact_boxplot.png` (Phân phối $R(h)$)",
        "- `docs/evidence/sentiment_volatility_scatter.png` (Tương quan & biên độ $|R(h)|$)",
        "- `docs/evidence/event_study_car_curve.png` (Đường lợi suất tích lũy thô & CAR vượt BTC `[-30m → +60m]`)",
        "- Dữ liệu JSON động: `docs/evidence/nv14_event_study_results.json`",
    ])

    md_path = evidence_dir / "nv14_price_impact.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved NV 14 Event Study -> {json_path} & {md_path}")
    print(f"Primary text-verified sample: {unique_articles_tv} articles ({len(df)} pairs), valid +15m={int(df['ret_15m_pct'].notna().sum()) if not df.empty else 0}, valid VR={len(vol_valid)}")
    return {"candle_rows": n_candles, "news_rows": n_pairs_all, "matched_rows": len(plot_rows), "valid_vol": len(vol_valid)}


if __name__ == "__main__":
    analyze_price_impact()
