"""NV 13: Evaluate ProsusAI/finbert against 50 real manually-labeled crypto RSS headlines.

Computes overall Accuracy, Macro-F1, Confidence Calibration (>=0.80 vs <0.80),
Per-Coin Accuracy, Confusion Matrix PNG, and Domain-Shift Error Taxonomy.

Run from the repo root:
    python experiments/eval_sentiment.py
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "sentiment"))
import score

LABELS = ["positive", "neutral", "negative"]
BENCHMARK_PATH = ROOT / "experiments" / "finbert_eval_benchmark.jsonl"
EVIDENCE_DIR = ROOT / "docs" / "evidence"


def run_evaluation(benchmark_path=BENCHMARK_PATH, evidence_dir=EVIDENCE_DIR, scorer=None):
    benchmark_path = Path(benchmark_path)
    evidence_dir = Path(evidence_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)

    items = [
        json.loads(line)
        for line in benchmark_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    scorer = scorer or score.FinBertScorer()

    y_true, y_pred, details = [], [], []
    for item in items:
        pred_label, probs = scorer.predict(item["headline"])
        conf = float(probs[pred_label])
        y_true.append(item["manual_label"])
        y_pred.append(pred_label)
        details.append({
            **item,
            "pred_label": pred_label,
            "confidence": conf,
            "p_positive": probs["positive"],
            "p_neutral": probs["neutral"],
            "p_negative": probs["negative"],
            "correct": item["manual_label"] == pred_label,
        })

    acc = accuracy_score(y_true, y_pred)
    macro_f1 = f1_score(y_true, y_pred, labels=LABELS, average="macro", zero_division=0)
    report_dict = classification_report(y_true, y_pred, labels=LABELS, output_dict=True, zero_division=0)
    cm = confusion_matrix(y_true, y_pred, labels=LABELS)

    # Confidence Calibration (>= 0.80 vs < 0.80)
    high_conf = [d for d in details if d["confidence"] >= 0.80]
    low_conf = [d for d in details if d["confidence"] < 0.80]
    high_acc = (sum(d["correct"] for d in high_conf) / len(high_conf)) if high_conf else 0.0
    low_acc = (sum(d["correct"] for d in low_conf) / len(low_conf)) if low_conf else 0.0

    # Save Confusion Matrix PNG
    cm_png = evidence_dir / "finbert_confusion_matrix.png"
    fig, ax = plt.subplots(figsize=(7.0, 5.2), dpi=150)
    sns.heatmap(
        cm,
        annot=True,
        fmt="d",
        cmap="Blues",
        xticklabels=[l.capitalize() for l in LABELS],
        yticklabels=[l.capitalize() for l in LABELS],
        ax=ax,
    )
    ax.set_xlabel("Nhãn dự đoán (FinBERT)")
    ax.set_ylabel("Nhãn gán thủ công (Ground Truth)")
    ax.set_title(
        f"FinBERT Confusion Matrix trên 50 bài báo RSS thực tế\n(Acc={acc:.1%}, Macro-F1={macro_f1:.3f}, High-Conf Acc={high_acc:.1%})",
        fontsize=10.5,
    )
    fig.tight_layout()
    fig.savefig(cm_png, bbox_inches="tight")
    plt.close(fig)

    misclassified = [d for d in details if not d["correct"]]
    ts_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    lines = [
        "# NV 13 — Kết quả đánh giá mô hình FinBERT trên 50 bài báo RSS Crypto thực tế",
        "",
        f"- **Thời điểm chạy**: `{ts_str}`",
        f"- **Mô hình**: `{scorer.model_id}`",
        f"- **Bộ mẫu đối chiếu**: `{len(items)}` bài báo thực tế trích từ 6 nguồn RSS (`coindesk`, `cointelegraph`, `decrypt`, `theblock`, `bitcoinist`, `newsbtc`), chia đều `10` bài cho mỗi đồng coin (`BTC, ETH, SOL, XRP, HYPE`)",
        f"- **Accuracy tổng thể**: **`{acc:.2%}`** (`{len(items) - len(misclassified)}/{len(items)}` câu đúng)",
        f"- **Macro-F1**: **`{macro_f1:.4f}`**",
        "",
        "## 1. Chỉ số Precision / Recall / F1 theo từng nhãn",
        "",
        "| Nhãn (Class) | Precision | Recall | F1-Score | Số mẫu (Support) |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]
    for lbl in LABELS:
        m = report_dict[lbl]
        lines.append(
            f"| `{lbl}` | {m['precision']:.4f} | {m['recall']:.4f} | {m['f1-score']:.4f} | {int(m['support'])} |"
        )

    lines.extend([
        "",
        "## 2. Hiệu chuẩn theo ngưỡng Độ tin cậy (Confidence Calibration)",
        "",
        "| Phân nhóm độ tin cậy FinBERT | Số lượng tin | Số câu đúng | Độ chính xác (Accuracy) | Ý nghĩa ứng dụng trên Dashboard |",
        "| :--- | ---: | ---: | ---: | :--- |",
        f"| **Độ tin cậy cao (`p_max >= 0.80`)** | {len(high_conf)} | {sum(d['correct'] for d in high_conf)} | **`{high_acc:.2%}`** | Đáng tin cậy để kích hoạt cảnh báo cảm xúc mạnh |",
        f"| **Độ tin cậy vừa/thấp (`p_max < 0.80`)** | {len(low_conf)} | {sum(d['correct'] for d in low_conf)} | **`{low_acc:.2%}`** | Thường rơi vào tiêu đề đa nghĩa / giật tít câu hỏi |",
        "",
        "## 3. Độ chính xác theo từng đồng coin",
        "",
        "| Đồng coin | Số bài mẫu | Số bài FinBERT khớp nhãn người gán | Accuracy |",
        "| :--- | ---: | ---: | ---: |",
    ])
    for coin in ("BTC", "ETH", "SOL", "XRP", "HYPE"):
        sub = [d for d in details if d["symbol"] == coin]
        ok = sum(d["correct"] for d in sub)
        c_acc = (ok / len(sub)) if sub else 0.0
        lines.append(f"| `{coin}` | {len(sub)} | {ok} | `{c_acc:.1%}` |")

    lines.extend([
        "",
        "## 4. Ma trận nhầm lẫn (Confusion Matrix)",
        "",
        "*(Hàng: nhãn thực tế gán thủ công · Cột: nhãn FinBERT dự đoán · Biểu đồ: `finbert_confusion_matrix.png`)*",
        "",
        "| Thực tế \\ Dự đoán | `positive` | `neutral` | `negative` |",
        "| :--- | ---: | ---: | ---: |",
    ])
    for i, lbl in enumerate(LABELS):
        lines.append(f"| **`{lbl}`** | {cm[i][0]} | {cm[i][1]} | {cm[i][2]} |")

    lines.extend(["", "## 5. Phân tích các trường hợp lệch miền ngôn ngữ Crypto (Domain-Shift Error Analysis)", ""])
    if not misclassified:
        lines.append("Không có mẫu nào bị phân loại sai trên tập kiểm thử này.")
    else:
        lines.append("| ID | Coin | Nguồn | Hiện tượng ngôn ngữ | Tiêu đề & Link gốc | Thủ công | FinBERT (`+` / `=` / `-`) |")
        lines.append("| ---: | :--- | :--- | :--- | :--- | :--- | :--- |")
        for d in misclassified:
            probs_txt = f"**`{d['pred_label']}`** (`{d['p_positive']:.2f}/{d['p_neutral']:.2f}/{d['p_negative']:.2f}`)"
            phen = d.get("phenomenon", "—")
            lines.append(
                f"| {d['id']} | `{d['symbol']}` | `{d.get('source', '')}` | {phen} | [{d['headline']}]({d['url']}) | `{d['manual_label']}` | {probs_txt} |"
            )

    md_path = evidence_dir / "nv13_finbert_evaluation.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved NV 13 report -> {md_path}")
    print(f"Saved Confusion Matrix -> {cm_png}")
    print(
        f"Accuracy={acc:.2%} (HighConf={high_acc:.2%} on {len(high_conf)} items, LowConf={low_acc:.2%} on {len(low_conf)} items), "
        f"Macro-F1={macro_f1:.4f}, Misclassified={len(misclassified)}/{len(items)}"
    )
    return {
        "accuracy": acc,
        "macro_f1": macro_f1,
        "high_conf_accuracy": high_acc,
        "high_conf_count": len(high_conf),
        "low_conf_accuracy": low_acc,
        "low_conf_count": len(low_conf),
        "total": len(items),
        "misclassified": len(misclassified),
    }


if __name__ == "__main__":
    run_evaluation()
