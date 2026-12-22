"""Section V: Rigorous Statistical Audit of 4-Model Sentiment Benchmark (Bootstrap CI, Wilson CI, McNemar, Summary Impact, Coverage).

Reads the exact 50-article predictions (docs/evidence/nv13_predictions_per_article.csv & nv13_sentiment_benchmark.json)
without altering the original 50-article benchmark, and computes:
1. Bootstrap 95% CI (2,000 resamples) for Accuracy & Macro-F1 + Wilson 95% CI for Accuracy of each model.
2. Exact paired McNemar's test (two-sided exact binomial on discordant pairs b, c) between model pairs.
3. Summary Impact Analysis: exact flip matrix (Wrong->Right vs Right->Wrong) comparing FinBERT headline-only vs headline+summary.
4. Confidence >= 0.80 Coverage & Accuracy Trade-off across all 4 models.

Outputs:
- docs/evidence/nv13_sentiment_stats_audit.json
- docs/evidence/nv13_sentiment_stats_audit.md

Run from repo root:
    .venv\\Scripts\\python experiments/sentiment_stats_audit.py
"""
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path

import numpy as np
from scipy.stats import binomtest
from sklearn.metrics import accuracy_score, f1_score

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "evidence"
LABELS = ["positive", "neutral", "negative"]


def wilson_ci(k, n, z=1.959963984540054):
    if n <= 0:
        return None, None
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)


def bootstrap_acc_f1_ci(y_true, y_pred, n_boot=2000, seed=42):
    y_t = np.array(y_true)
    y_p = np.array(y_pred)
    n = len(y_t)
    rng = np.random.default_rng(seed)
    accs = np.empty(n_boot, dtype=float)
    f1s = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        idx = rng.integers(0, n, size=n)
        accs[i] = accuracy_score(y_t[idx], y_p[idx])
        f1s[i] = f1_score(y_t[idx], y_p[idx], labels=LABELS, average="macro", zero_division=0)
    a_lo, a_hi = np.percentile(accs, [2.5, 97.5])
    f_lo, f_hi = np.percentile(f1s, [2.5, 97.5])
    return {
        "acc_ci_low": round(float(a_lo), 4),
        "acc_ci_high": round(float(a_hi), 4),
        "f1_ci_low": round(float(f_lo), 4),
        "f1_ci_high": round(float(f_hi), 4),
    }


def mcnemar_exact(y_true, pred_a, pred_b):
    """Exact paired McNemar's test comparing Model A vs Model B on identical items.
    b = A correct & B wrong; c = A wrong & B correct.
    """
    a_ok = [p == t for p, t in zip(pred_a, y_true)]
    b_ok = [p == t for p, t in zip(pred_b, y_true)]
    both_ok = sum(1 for a, b in zip(a_ok, b_ok) if a and b)
    a_only = sum(1 for a, b in zip(a_ok, b_ok) if a and not b)  # b
    b_only = sum(1 for a, b in zip(a_ok, b_ok) if not a and b)  # c
    both_wrong = sum(1 for a, b in zip(a_ok, b_ok) if not a and not b)
    n_disc = a_only + b_only
    p_exact = float(binomtest(min(a_only, b_only), n_disc, 0.5, alternative="two-sided").pvalue) if n_disc > 0 else 1.0
    chi2_cc = ((abs(a_only - b_only) - 1) ** 2 / n_disc) if n_disc > 0 and abs(a_only - b_only) >= 1 else 0.0
    return {
        "both_correct": both_ok,
        "a_correct_b_wrong": a_only,
        "a_wrong_b_correct": b_only,
        "both_wrong": both_wrong,
        "discordant_total": n_disc,
        "mcnemar_chi2_cc": round(float(chi2_cc), 4),
        "p_exact": round(p_exact, 6),
        "significant_5pct": p_exact < 0.05,
    }


def run_sentiment_stats_audit(pred_csv=EVIDENCE / "nv13_predictions_per_article.csv", bench_json=EVIDENCE / "nv13_sentiment_benchmark.json", out_dir=EVIDENCE):
    pred_csv = Path(pred_csv)
    bench_json = Path(bench_json)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ts_now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    rows = list(csv.DictReader(pred_csv.read_text(encoding="utf-8-sig").splitlines()))
    y_true = [r["manual_label"].strip().lower() for r in rows]
    n = len(rows)

    model_cols = [
        ("VADER (headline+summary)", "VADER_headline_plus_summary_pred", "VADER_headline_plus_summary_conf"),
        ("FinBERT (headline only)", "FinBERT_headline_only_pred", "FinBERT_headline_only_conf"),
        ("FinBERT (headline+summary)", "FinBERT_headline_plus_summary_pred", "FinBERT_headline_plus_summary_conf"),
        ("CryptoBERT (headline+summary)", "CryptoBERT_headline_plus_summary_pred", "CryptoBERT_headline_plus_summary_conf"),
    ]

    model_stats = []
    preds_by_name = {}
    for mname, pcol, ccol in model_cols:
        if pcol not in rows[0]:
            continue
        yp = [r[pcol].strip().lower() for r in rows]
        confs = [float(r[ccol]) for r in rows]
        preds_by_name[mname] = yp
        correct = sum(1 for a, b in zip(yp, y_true) if a == b)
        acc = correct / n
        f1 = float(f1_score(y_true, yp, labels=LABELS, average="macro", zero_division=0))
        w_lo, w_hi = wilson_ci(correct, n)
        boot = bootstrap_acc_f1_ci(y_true, yp, n_boot=2000, seed=42)

        hi_idx = [i for i, c in enumerate(confs) if c >= 0.80]
        lo_idx = [i for i, c in enumerate(confs) if c < 0.80]
        hi_acc = sum(1 for i in hi_idx if yp[i] == y_true[i]) / len(hi_idx) if hi_idx else None
        lo_acc = sum(1 for i in lo_idx if yp[i] == y_true[i]) / len(lo_idx) if lo_idx else None

        model_stats.append({
            "name": mname,
            "n": n,
            "correct": correct,
            "accuracy": round(acc, 4),
            "acc_wilson_95ci": [w_lo, w_hi],
            "acc_boot_95ci": [boot["acc_ci_low"], boot["acc_ci_high"]],
            "macro_f1": round(f1, 4),
            "f1_boot_95ci": [boot["f1_ci_low"], boot["f1_ci_high"]],
            "conf_ge_80_count": len(hi_idx),
            "conf_ge_80_coverage_pct": round(len(hi_idx) / n * 100.0, 1),
            "conf_ge_80_accuracy": round(hi_acc, 4) if hi_acc is not None else None,
            "conf_lt_80_count": len(lo_idx),
            "conf_lt_80_accuracy": round(lo_acc, 4) if lo_acc is not None else None,
        })

    # Paired McNemar tests against primary model FinBERT (headline+summary)
    primary = "FinBERT (headline+summary)"
    mcnemar_pairs = []
    if primary in preds_by_name:
        for other in ("FinBERT (headline only)", "CryptoBERT (headline+summary)", "VADER (headline+summary)"):
            if other in preds_by_name:
                mc = mcnemar_exact(y_true, preds_by_name[primary], preds_by_name[other])
                mcnemar_pairs.append({"model_a": primary, "model_b": other, **mc})

    # Summary Impact Analysis (FinBERT headline only -> FinBERT headline+summary)
    summary_impact = {}
    if primary in preds_by_name and "FinBERT (headline only)" in preds_by_name:
        p_hs = preds_by_name[primary]
        p_h = preds_by_name["FinBERT (headline only)"]
        improved = [rows[i] for i in range(n) if p_hs[i] == y_true[i] and p_h[i] != y_true[i]]
        degraded = [rows[i] for i in range(n) if p_hs[i] != y_true[i] and p_h[i] == y_true[i]]
        changed_total = sum(1 for i in range(n) if p_hs[i] != p_h[i])
        summary_impact = {
            "total_articles_with_summary": sum(1 for r in rows if str(r.get("has_summary", "")).lower() == "true"),
            "predictions_changed_by_summary": changed_total,
            "improved_wrong_to_right": len(improved),
            "degraded_right_to_wrong": len(degraded),
            "net_gain_articles": len(improved) - len(degraded),
            "net_accuracy_gain_pct": round((len(improved) - len(degraded)) / n * 100.0, 2),
            "improved_examples": [{"id": r["id"], "symbol": r["symbol"], "headline": r["headline"], "manual": r["manual_label"]} for r in improved[:5]],
            "degraded_examples": [{"id": r["id"], "symbol": r["symbol"], "headline": r["headline"], "manual": r["manual_label"]} for r in degraded],
        }

    payload = {
        "generated_at_utc": ts_now,
        "dataset": pred_csv.name,
        "total_articles": n,
        "model_confidence_intervals": model_stats,
        "mcnemar_paired_tests": mcnemar_pairs,
        "summary_impact_analysis": summary_impact,
    }
    json_out = out_dir / "nv13_sentiment_stats_audit.json"
    json_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # Markdown report
    lines = [
        "# Kiểm toán Thống kê Mô hình Sentiment (Khoảng tin cậy 95%, McNemar, Tác động Summary & Bao phủ Độ tin cậy)",
        "",
        f"- **Thời điểm chạy**: `{ts_now}` · **Tập dữ liệu**: `{n}` bài báo RSS thực tế (giữ nguyên bộ 50 bài chuẩn).",
        "",
        "## 1. Khoảng tin cậy 95% cho Accuracy & Macro-F1 và Tỷ lệ bao phủ nhóm `confidence >= 0.80`",
        "",
        "| Cấu hình mô hình | Accuracy | 95% CI Wilson (Acc) | Macro-F1 | 95% CI Bootstrap (F1) | Bao phủ `conf >= 0.80` | Acc nhóm `conf >= 0.80` | Acc nhóm `conf < 0.80` |",
        "| :--- | ---: | :--- | ---: | :--- | ---: | ---: | ---: |",
    ]
    for s in model_stats:
        hi_a = f"{s['conf_ge_80_accuracy']*100:.2f}%" if s["conf_ge_80_accuracy"] is not None else "—"
        lo_a = f"{s['conf_lt_80_accuracy']*100:.2f}%" if s["conf_lt_80_accuracy"] is not None else "—"
        lines.append(
            f"| **{s['name']}** | `{s['accuracy']*100:.2f}%` | `[{s['acc_wilson_95ci'][0]*100:.1f}%, {s['acc_wilson_95ci'][1]*100:.1f}%]` | "
            f"`{s['macro_f1']:.4f}` | `[{s['f1_boot_95ci'][0]:.4f}, {s['f1_boot_95ci'][1]:.4f}]` | "
            f"`{s['conf_ge_80_count']}/{s['n']}` (`{s['conf_ge_80_coverage_pct']:.1f}%`) | **{hi_a}** | {lo_a} |"
        )

    lines.extend([
        "",
        "## 2. Kiểm định McNemar ghép cặp (Exact two-sided binomial trên các ca bất đồng)",
        "",
        "| Cặp mô hình so sánh (`A` vs `B`) | Cả 2 đúng | `A` đúng / `B` sai (`b`) | `A` sai / `B` đúng (`c`) | Cả 2 sai | `p`-value (Exact) | Kết luận (5%) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | :--- |",
    ])
    for mc in mcnemar_pairs:
        verdict = "A vượt trội có ý nghĩa thống kê (p < 0.05)" if mc["significant_5pct"] else "Chưa đủ bằng chứng khác biệt (p >= 0.05)"
        lines.append(
            f"| `{mc['model_a']}` vs `{mc['model_b']}` | {mc['both_correct']} | **{mc['a_correct_b_wrong']}** | "
            f"{mc['a_wrong_b_correct']} | {mc['both_wrong']} | **`{mc['p_exact']:.6f}`** | {verdict} |"
        )

    if summary_impact:
        lines.extend([
            "",
            "## 3. Phân tích định lượng tác động của `summary` lên FinBERT",
            f"- Tổng số bài có `summary` gốc: `{summary_impact['total_articles_with_summary']}/{n}`.",
            f"- Số bài thay đổi nhãn dự đoán khi thêm `summary`: **`{summary_impact['predictions_changed_by_summary']}/{n}`**.",
            f"- Số bài **sửa đúng** (`Sai -> Đúng`): **`+{summary_impact['improved_wrong_to_right']}`** bài.",
            f"- Số bài **bị lệch ngược** (`Đúng -> Sai`): **`-{summary_impact['degraded_right_to_wrong']}`** bài.",
            f"- **Lợi ích ròng**: **`+{summary_impact['net_gain_articles']}` bài (`+{summary_impact['net_accuracy_gain_pct']:.2f}` điểm phần trăm Accuracy)**.",
        ])

    md_out = out_dir / "nv13_sentiment_stats_audit.md"
    md_out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved Sentiment Statistical Audit -> {json_out} & {md_out}")
    return payload


if __name__ == "__main__":
    run_sentiment_stats_audit()
