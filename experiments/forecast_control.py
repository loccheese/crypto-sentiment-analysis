"""Section 5: Temporal Directional Forecast Control Experiment (strictly chronological, zero look-ahead).

Compares:
  0. Majority-Class Baseline
  1. Logistic Regression A (Pre-event Price + Volume features only)
  2. Logistic Regression B (Pre-event Price + Volume + FinBERT Sentiment features)
  3. Random Forest (Pre-event Price + Volume + FinBERT Sentiment features)

Rules:
- Uses ONLY non-overlapping text-verified events (same-coin gap >= 30m) so binary +15m labels never overlap.
- Features strictly computed from candles closing BEFORE published_at (candle_end <= t0).
- Chronological split (70% train / 30% independent hold-out test); no random shuffle; no LSTM.
- If hold-out sample size is small (< 20 test events), explicitly documents the small-sample limitation.

Run from repo root:
    .venv\\Scripts\\python experiments/forecast_control.py
"""
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import sqlite3
import sys

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src" / "news_collector"))
from analytics.alignment import (
    compute_volume_ratio,
    load_candle_index_from_conn,
    match_closed_candle,
    parse_utc,
)
import collect as news_collect

DEFAULT_DB = Path(os.getenv("SQLITE_DB_PATH", str(ROOT / "data" / "app.db")))
EVIDENCE_DIR = ROOT / "docs" / "evidence"


def build_temporal_dataset(conn, horizon_min=15, max_lag_seconds=300):
    candle_index = load_candle_index_from_conn(conn)
    rows = conn.execute(
        """
        SELECT n.news_key, ns.symbol, n.published_at, n.p_positive, n.p_neutral, n.p_negative, n.headline, n.summary
        FROM news n JOIN news_symbols ns USING (news_key)
        ORDER BY n.published_at ASC
        """
    ).fetchall()

    dataset = []
    last_t_by_coin = {}
    for nk, sym, pub_s, p_pos, p_neu, p_neg, head, summ in rows:
        if sym not in news_collect.tag_coins(f"{head or ''} {summ or ''}", extra=()):
            continue
        t0 = parse_utc(pub_s)
        prev = last_t_by_coin.get(sym)
        if prev is not None and (t0 - prev).total_seconds() < 1800:
            continue  # prevent overlapping labels within 30 minutes for the same coin

        cs = candle_index.get(sym, {})
        m0 = match_closed_candle(cs, t0, max_lag_seconds=max_lag_seconds)
        mh = match_closed_candle(cs, t0 + timedelta(minutes=horizon_min), max_lag_seconds=max_lag_seconds)
        m_pre5 = match_closed_candle(cs, t0 - timedelta(minutes=5), max_lag_seconds=max_lag_seconds)
        m_pre15 = match_closed_candle(cs, t0 - timedelta(minutes=15), max_lag_seconds=max_lag_seconds)
        m_pre30 = match_closed_candle(cs, t0 - timedelta(minutes=30), max_lag_seconds=max_lag_seconds)
        vr = compute_volume_ratio(cs, t0, window_minutes=15, min_bars=3)

        if not (m0.close and mh.close and m_pre5.close and m_pre15.close and m_pre30.close and vr["pre_vol"] is not None):
            continue

        last_t_by_coin[sym] = t0
        ret_target = (mh.close / m0.close - 1.0) * 100.0
        pre_ret_5 = (m0.close / m_pre5.close - 1.0) * 100.0
        pre_ret_15 = (m0.close / m_pre15.close - 1.0) * 100.0
        pre_ret_30 = (m0.close / m_pre30.close - 1.0) * 100.0
        pre_vol_log = math.log1p(max(0.0, float(vr["pre_vol"])))

        dataset.append({
            "news_key": nk,
            "symbol": sym,
            "published_at": pub_s,
            "pre_ret_5m": pre_ret_5,
            "pre_ret_15m": pre_ret_15,
            "pre_ret_30m": pre_ret_30,
            "pre_abs_ret_15m": abs(pre_ret_15),
            "pre_vol_15m_log": pre_vol_log,
            "net_sentiment": float(p_pos) - float(p_neg),
            "confidence": max(float(p_pos), float(p_neu), float(p_neg)),
            "p_positive": float(p_pos),
            "p_negative": float(p_neg),
            "target_ret_15m": ret_target,
            "y_up": 1 if ret_target > 0 else 0,
        })
    return pd.DataFrame(dataset)


def run_forecast_control(db_path=DEFAULT_DB, evidence_dir=EVIDENCE_DIR):
    db_path = Path(db_path)
    evidence_dir = Path(evidence_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    conn = sqlite3.connect(f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True)
    try:
        df = build_temporal_dataset(conn)
    finally:
        conn.close()

    n_total = len(df)
    if n_total < 20:
        res = {
            "generated_at_utc": ts,
            "status": "deferred_insufficient_samples",
            "n_total": n_total,
            "reason": f"Chỉ có {n_total} mẫu không chồng lấn đủ đặc trưng trước/sau tin (< 20), chưa đủ điều kiện chia tập huấn luyện và kiểm tra theo thời gian.",
            "models": [],
        }
        (evidence_dir / "nv14_forecast_control.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        (evidence_dir / "nv14_forecast_control.md").write_text(
            f"# Thực nghiệm đối chứng dự báo hướng giá (+15 phút)\n\n- Trạng thái: **Tạm hoãn** ({res['reason']})\n",
            encoding="utf-8",
        )
        print(f"Forecast control deferred: only {n_total} non-overlapping samples.")
        return res

    split_idx = int(n_total * 0.70)
    train_df = df.iloc[:split_idx].copy()
    test_df = df.iloc[split_idx:].copy()
    y_train = train_df["y_up"].values
    y_test = test_df["y_up"].values

    feats_pv = ["pre_ret_5m", "pre_ret_15m", "pre_ret_30m", "pre_abs_ret_15m", "pre_vol_15m_log"]
    feats_pvs = feats_pv + ["net_sentiment", "confidence", "p_positive", "p_negative"]

    specs = [
        ("0. Baseline (Lớp phổ biến nhất)", DummyClassifier(strategy="most_frequent"), feats_pv),
        ("1. Logistic Regression A (Giá + Khối lượng)", make_pipeline(StandardScaler(), LogisticRegression(max_iter=500, random_state=42)), feats_pv),
        ("2. Logistic Regression B (Giá + KL + Sentiment)", make_pipeline(StandardScaler(), LogisticRegression(max_iter=500, random_state=42)), feats_pvs),
        ("3. Random Forest (Giá + KL + Sentiment)", RandomForestClassifier(n_estimators=100, max_depth=4, random_state=42), feats_pvs),
    ]

    model_rows = []
    has_two_classes_train = len(set(y_train)) == 2
    has_two_classes_test = len(set(y_test)) == 2

    for name, clf, cols in specs:
        if not has_two_classes_train:
            continue
        clf.fit(train_df[cols].values, y_train)
        preds = clf.predict(test_df[cols].values)
        acc = float(accuracy_score(y_test, preds))
        bacc = float(balanced_accuracy_score(y_test, preds))
        f1 = float(f1_score(y_test, preds, zero_division=0))
        auc = None
        if has_two_classes_test and hasattr(clf, "predict_proba"):
            proba = clf.predict_proba(test_df[cols].values)[:, 1]
            auc = round(float(roc_auc_score(y_test, proba)), 4)
        model_rows.append({
            "model": name,
            "features": ", ".join(cols),
            "accuracy": round(acc, 4),
            "balanced_accuracy": round(bacc, 4),
            "f1": round(f1, 4),
            "roc_auc": auc,
        })

    caveat = (
        "Cỡ mẫu tập kiểm tra độc lập nhỏ (< 30 sự kiện), kết quả chỉ mang tính thăm dò kiểm chứng quy trình đối chứng có/không có sentiment theo thời gian."
        if len(test_df) < 30 else "Đạt ngưỡng tối thiểu 30 quan sát kiểm tra độc lập."
    )
    res = {
        "generated_at_utc": ts,
        "status": "executed_exploratory" if len(test_df) < 30 else "executed",
        "n_total": n_total,
        "n_train": len(train_df),
        "n_test": len(test_df),
        "train_period": f"{train_df['published_at'].iloc[0][:19]}Z -> {train_df['published_at'].iloc[-1][:19]}Z",
        "test_period": f"{test_df['published_at'].iloc[0][:19]}Z -> {test_df['published_at'].iloc[-1][:19]}Z",
        "test_up_rate": round(float(y_test.mean()), 4),
        "caveat": caveat,
        "models": model_rows,
    }
    (evidence_dir / "nv14_forecast_control.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

    md = [
        "# Thực nghiệm đối chứng dự báo xu hướng giá (+15 phút) theo thời gian",
        "",
        f"- **Thời điểm chạy**: `{ts}`",
        f"- **Tập mẫu không chồng lấn (`>= 30 phút` cùng coin, zero-look-ahead)**: `{n_total}` sự kiện (`Train: {len(train_df)}` từ `{res['train_period']}` | `Test độc lập: {len(test_df)}` từ `{res['test_period']}`).",
        f"- **Lưu ý cỡ mẫu**: {caveat} Không mở rộng sang LSTM do dữ liệu ngắn hạn.",
        "",
        "| Mô hình đối chứng | Accuracy | Balanced Acc | F1 (Lớp Tăng) | ROC-AUC |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]
    for r in model_rows:
        auc_s = f"{r['roc_auc']:.4f}" if r["roc_auc"] is not None else "—"
        md.append(f"| {r['model']} | `{r['accuracy']:.2%}` | `{r['balanced_accuracy']:.2%}` | `{r['f1']:.4f}` | `{auc_s}` |")
    (evidence_dir / "nv14_forecast_control.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Forecast control executed: train={len(train_df)}, test={len(test_df)}")
    for r in model_rows:
        print(f"  - {r['model']}: Acc={r['accuracy']:.2%}, BalAcc={r['balanced_accuracy']:.2%}, AUC={r['roc_auc']}")
    return res


if __name__ == "__main__":
    run_forecast_control()
