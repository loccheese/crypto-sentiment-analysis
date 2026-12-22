"""Controlled 4-model Sentiment Benchmark on 50 real RSS crypto articles.

Benchmarks on the EXACT same 50 real articles (recovering original RSS summaries from data/):
  1. VADER (lexicon baseline, headline + summary; compound >= 0.05 pos, <= -0.05 neg)
  2. ProsusAI/finbert — headline only
  3. ProsusAI/finbert — headline + summary
  4. ElKulako/cryptobert — headline + summary (Bullish->positive, Neutral->neutral, Bearish->negative)

Saves ALL metrics dynamically to JSON/CSV/Markdown/PNG in docs/evidence/ for 100% data-driven reports.

Run from repo root:
    .venv\\Scripts\\python experiments/eval_sentiment.py
"""
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import statistics
import sys
import time

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MODELS_DIR = ROOT / "models"
BENCHMARK_PATH = ROOT / "experiments" / "finbert_eval_benchmark.jsonl"
EVIDENCE_DIR = ROOT / "docs" / "evidence"

sys.path.insert(0, str(ROOT / "src" / "sentiment"))
sys.path.insert(0, str(ROOT / "src" / "news_collector"))
import score as finbert_mod
import collect as news_collect

LABELS = ["positive", "neutral", "negative"]
CRYPTOBERT_ALIAS = {"bullish": "positive", "neutral": "neutral", "bearish": "negative"}


class VaderScorer:
    """Lexicon baseline using vaderSentiment (compound >= 0.05 positive, <= -0.05 negative)."""

    def __init__(self):
        import vaderSentiment
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

        self.analyzer = SentimentIntensityAnalyzer()
        ver = getattr(vaderSentiment, "__version__", "3.3.2")
        self.model_id = f"vaderSentiment@{ver}"
        self.device = "cpu"

    def predict(self, text):
        vs = self.analyzer.polarity_scores(text)
        comp = float(vs["compound"])
        if comp >= 0.05:
            label = "positive"
        elif comp <= -0.05:
            label = "negative"
        else:
            label = "neutral"
        # Normalize VADER pos/neu/neg proportions to exact sum = 1.0
        total = vs["pos"] + vs["neu"] + vs["neg"]
        if total > 0:
            raw = {"positive": vs["pos"] / total, "neutral": vs["neu"] / total, "negative": vs["neg"] / total}
        else:
            raw = {"positive": 0.0, "neutral": 1.0, "negative": 0.0}
        _, probs = finbert_mod.normalize_probs(raw)
        return label, probs


class CryptoBertScorer:
    """Wrapper around ElKulako/cryptobert mapping Bullish/Neutral/Bearish -> positive/neutral/negative."""

    def __init__(self, model_name="ElKulako/cryptobert", cache_dir=MODELS_DIR, device=None):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self._torch = torch
        cache_dir = Path(cache_dir)
        cache_dir.mkdir(parents=True, exist_ok=True)
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tokenizer = AutoTokenizer.from_pretrained(model_name, cache_dir=str(cache_dir))
        self.model = AutoModelForSequenceClassification.from_pretrained(
            model_name, cache_dir=str(cache_dir)
        ).to(self.device)
        self.model.eval()
        rev = finbert_mod._resolve_cached_revision(
            model_name, cache_dir, getattr(self.model.config, "_commit_hash", None)
        )
        self.model_id = f"{model_name}@{rev}"
        self.id2label = {}
        for i, lbl in self.model.config.id2label.items():
            low = str(lbl).lower()
            mapped = CRYPTOBERT_ALIAS.get(low, low)
            if mapped not in LABELS:
                raise ValueError(f"Unexpected CryptoBERT label: {lbl}")
            self.id2label[int(i)] = mapped

    def predict(self, text):
        torch = self._torch
        inputs = self.tokenizer(text, truncation=True, max_length=512, return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with torch.inference_mode():
            logits = self.model(**inputs).logits
            probs = torch.softmax(logits, dim=-1)[0].detach().cpu().tolist()
        raw = {self.id2label[i]: probs[i] for i in range(len(probs))}
        return finbert_mod.normalize_probs(raw)


def load_benchmark_with_summaries(benchmark_path=BENCHMARK_PATH, data_dir=DATA):
    """Attach original RSS summaries from data/news_raw.jsonl or data/app.db to the 50 benchmark items."""
    items = [json.loads(l) for l in Path(benchmark_path).read_text(encoding="utf-8").splitlines() if l.strip()]
    summary_by_url = {}

    raw_f = Path(data_dir) / "news_raw.jsonl"
    if raw_f.exists():
        for line in raw_f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
                summary_by_url[rec.get("url", "").strip()] = rec.get("summary")
            except ValueError:
                pass

    db_f = Path(data_dir) / "app.db"
    if db_f.exists():
        conn = sqlite3.connect(f"file:{db_f.resolve().as_posix()}?mode=ro", uri=True)
        try:
            for url, summ in conn.execute("SELECT url, summary FROM news").fetchall():
                if url.strip() not in summary_by_url and summ:
                    summary_by_url[url.strip()] = summ
        finally:
            conn.close()

    enriched = []
    for it in items:
        summ = summary_by_url.get(it["url"].strip())
        has_sum = bool(summ and str(summ).strip())
        txt_all = f"{it['headline']} {summ or ''}"
        text_coins = news_collect.tag_coins(txt_all, extra=())
        enriched.append({
            **it,
            "summary": str(summ).strip() if has_sum else None,
            "has_summary": has_sum,
            "coin_in_text": it["symbol"] in text_coins,
            "text_matched_coins": text_coins,
        })
    return enriched


def evaluate_one_model(name, scorer, items, use_summary=True):
    """Run warm-up + timed inference across all items and return detailed metrics dict."""
    # 1 warm-up call so CUDA kernel init does not skew per-article latency
    scorer.predict(items[0]["headline"])

    y_true, y_pred, confs, latencies_ms, per_item = [], [], [], [], []
    for it in items:
        text = f"{it['headline'].strip()}\n{it['summary']}" if (use_summary and it["has_summary"]) else it["headline"].strip()
        t_start = time.perf_counter()
        lbl, probs = scorer.predict(text)
        dt_ms = (time.perf_counter() - t_start) * 1000.0

        conf = float(probs[lbl])
        y_true.append(it["manual_label"])
        y_pred.append(lbl)
        confs.append(conf)
        latencies_ms.append(dt_ms)
        per_item.append({
            "id": it["id"],
            "symbol": it["symbol"],
            "coin_in_text": it["coin_in_text"],
            "has_summary": it["has_summary"],
            "manual_label": it["manual_label"],
            "pred_label": lbl,
            "confidence": conf,
            "p_positive": probs["positive"],
            "p_neutral": probs["neutral"],
            "p_negative": probs["negative"],
            "latency_ms": round(dt_ms, 2),
            "correct": lbl == it["manual_label"],
        })

    acc = accuracy_score(y_true, y_pred)
    macro_f1 = f1_score(y_true, y_pred, labels=LABELS, average="macro", zero_division=0)
    rep = classification_report(y_true, y_pred, labels=LABELS, output_dict=True, zero_division=0)
    cm = confusion_matrix(y_true, y_pred, labels=LABELS).tolist()

    # Sub-metrics: text_verified only & high-confidence calibration (>=0.80 vs <0.80)
    tv = [r for r in per_item if r["coin_in_text"]]
    tv_acc = (sum(r["correct"] for r in tv) / len(tv)) if tv else 0.0
    hc = [r for r in per_item if r["confidence"] >= 0.80]
    lc = [r for r in per_item if r["confidence"] < 0.80]
    hc_acc = (sum(r["correct"] for r in hc) / len(hc)) if hc else 0.0
    lc_acc = (sum(r["correct"] for r in lc) / len(lc)) if lc else 0.0

    per_coin = {}
    for coin in ("BTC", "ETH", "SOL", "XRP", "HYPE"):
        sub = [r for r in per_item if r["symbol"] == coin]
        ok = sum(r["correct"] for r in sub)
        per_coin[coin] = {"total": len(sub), "correct": ok, "accuracy": round(ok / len(sub), 4) if sub else 0.0}

    return {
        "name": name,
        "model_id": getattr(scorer, "model_id", name),
        "device": getattr(scorer, "device", "cpu"),
        "input_mode": "headline + summary" if use_summary else "headline only",
        "total": len(items),
        "correct": sum(r["correct"] for r in per_item),
        "accuracy": round(float(acc), 4),
        "macro_f1": round(float(macro_f1), 4),
        "text_verified_total": len(tv),
        "text_verified_accuracy": round(float(tv_acc), 4),
        "high_conf_count": len(hc),
        "high_conf_accuracy": round(float(hc_acc), 4),
        "low_conf_count": len(lc),
        "low_conf_accuracy": round(float(lc_acc), 4),
        "latency_mean_ms": round(statistics.mean(latencies_ms), 2),
        "latency_p50_ms": round(statistics.median(latencies_ms), 2),
        "per_class": {
            lbl: {
                "precision": round(float(rep[lbl]["precision"]), 4),
                "recall": round(float(rep[lbl]["recall"]), 4),
                "f1": round(float(rep[lbl]["f1-score"]), 4),
                "support": int(rep[lbl]["support"]),
            }
            for lbl in LABELS
        },
        "per_coin": per_coin,
        "confusion_matrix": cm,
        "per_item": per_item,
    }


def run_evaluation(benchmark_path=BENCHMARK_PATH, evidence_dir=EVIDENCE_DIR, scorer=None, full_4model=True):
    """Run either full 4-model benchmark (default) or single-scorer unit test mode."""
    evidence_dir = Path(evidence_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    items = load_benchmark_with_summaries(benchmark_path=benchmark_path)

    if scorer is not None:
        # Unit test injection mode
        models_spec = [("FinBERT (test)", scorer, False)]
    elif full_4model:
        fb = finbert_mod.FinBertScorer()
        cb = CryptoBertScorer()
        vd = VaderScorer()
        models_spec = [
            ("VADER (headline+summary)", vd, True),
            ("FinBERT (headline only)", fb, False),
            ("FinBERT (headline+summary)", fb, True),
            ("CryptoBERT (headline+summary)", cb, True),
        ]
    else:
        fb = finbert_mod.FinBertScorer()
        models_spec = [
            ("FinBERT (headline only)", fb, False),
            ("FinBERT (headline+summary)", fb, True),
        ]

    results = [evaluate_one_model(name, sc, items, use_summary=use_s) for name, sc, use_s in models_spec]

    # Pick primary production model (FinBERT headline+summary if present, else last)
    primary = next((r for r in results if "FinBERT (headline+summary)" in r["name"]), results[-1])
    ts_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    # 1. Save Confusion Matrix PNG (2x2 grid if 4 models, else single)
    cm_png = evidence_dir / "finbert_confusion_matrix.png"
    if len(results) == 4:
        fig, axes = plt.subplots(2, 2, figsize=(11.5, 9.2), dpi=150)
        for ax, res in zip(axes.flat, results):
            sns.heatmap(
                res["confusion_matrix"],
                annot=True, fmt="d", cmap="Blues", cbar=False,
                xticklabels=[l.capitalize() for l in LABELS],
                yticklabels=[l.capitalize() for l in LABELS],
                ax=ax,
            )
            ax.set_title(
                f"{res['name']}\nAcc={res['accuracy']:.1%}, Macro-F1={res['macro_f1']:.3f} ({res['latency_mean_ms']:.1f} ms/bài)",
                fontsize=10,
            )
            ax.set_xlabel("Dự đoán")
            ax.set_ylabel("Nhãn chuẩn")
        fig.suptitle(f"So sánh Ma trận nhầm lẫn 4 cấu hình Sentiment trên {len(items)} bài báo RSS thực tế", fontsize=12, y=1.01)
        fig.tight_layout()
        fig.savefig(cm_png, bbox_inches="tight")
        plt.close(fig)
    else:
        fig, ax = plt.subplots(figsize=(6.8, 5.2), dpi=150)
        sns.heatmap(
            primary["confusion_matrix"],
            annot=True, fmt="d", cmap="Blues",
            xticklabels=[l.capitalize() for l in LABELS],
            yticklabels=[l.capitalize() for l in LABELS],
            ax=ax,
        )
        ax.set_title(f"{primary['name']} (N={primary['total']}, Acc={primary['accuracy']:.1%}, Macro-F1={primary['macro_f1']:.3f})")
        ax.set_xlabel("Dự đoán")
        ax.set_ylabel("Nhãn chuẩn")
        fig.tight_layout()
        fig.savefig(cm_png, bbox_inches="tight")
        plt.close(fig)

    # 2. Save Comparison Bar Chart PNG
    comp_png = evidence_dir / "sentiment_model_comparison.png"
    fig2, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.8, 4.8), dpi=160)
    names = [r["name"].replace(" (headline+summary)", "\n(headline+sum)").replace(" (", "\n(") for r in results]
    accs = [r["accuracy"] * 100.0 for r in results]
    f1s = [r["macro_f1"] * 100.0 for r in results]
    x = range(len(results))
    w = 0.36
    b1 = ax1.bar([i - w / 2 for i in x], accs, width=w, label="Accuracy (%)", color="#2563eb")
    b2 = ax1.bar([i + w / 2 for i in x], f1s, width=w, label="Macro-F1 (%)", color="#16a34a")
    ax1.set_xticks(list(x))
    ax1.set_xticklabels(names, fontsize=8.5)
    ax1.set_ylim(0, 100)
    ax1.set_ylabel("Điểm (%)")
    ax1.set_title("Độ chính xác (Accuracy) & Macro-F1 giữa các mô hình")
    ax1.legend()
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, h + 1.5, f"{h:.1f}%", ha="center", va="bottom", fontsize=8)

    lats = [r["latency_mean_ms"] for r in results]
    b3 = ax2.bar(list(x), lats, width=0.5, color="#f59e0b")
    ax2.set_xticks(list(x))
    ax2.set_xticklabels(names, fontsize=8.5)
    ax2.set_ylim(0, max(lats) * 1.18 if lats and max(lats) > 0 else 10)
    ax2.set_ylabel("Thời gian trung bình (ms / bài)")
    ax2.set_title("Tốc độ suy luận trung bình mỗi bài báo")
    for bar in b3:
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, h + (max(lats) * 0.025 if max(lats) > 0 else 0.2), f"{h:.1f} ms", ha="center", va="bottom", fontsize=8.5)
    fig2.tight_layout()
    fig2.savefig(comp_png, bbox_inches="tight")
    plt.close(fig2)

    # 3. Export per-article predictions CSV across all models
    pred_csv = evidence_dir / "nv13_predictions_per_article.csv"
    fieldnames = ["id", "symbol", "coin_in_text", "source", "has_summary", "manual_label", "headline", "url"]
    for r in results:
        tag = r["name"].replace(" ", "_").replace("(", "").replace(")", "").replace("+", "_plus_")
        fieldnames.extend([f"{tag}_pred", f"{tag}_conf"])
    with pred_csv.open("w", newline="", encoding="utf-8-sig") as f:
        writer_csv = csv.DictWriter(f, fieldnames=fieldnames)
        writer_csv.writeheader()
        for idx, it in enumerate(items):
            row = {
                "id": it["id"], "symbol": it["symbol"], "coin_in_text": it["coin_in_text"],
                "source": it.get("source", ""), "has_summary": it["has_summary"],
                "manual_label": it["manual_label"], "headline": it["headline"], "url": it["url"],
            }
            for r in results:
                tag = r["name"].replace(" ", "_").replace("(", "").replace(")", "").replace("+", "_plus_")
                pi = r["per_item"][idx]
                row[f"{tag}_pred"] = pi["pred_label"]
                row[f"{tag}_conf"] = round(pi["confidence"], 4)
            writer_csv.writerow(row)

    # 4. Save clean JSON summary for 100% data-driven Word reports
    has_sum_total = sum(1 for it in items if it["has_summary"])
    text_ver_total = sum(1 for it in items if it["coin_in_text"])
    json_payload = {
        "generated_at_utc": ts_str,
        "dataset_path": str(Path(benchmark_path).name),
        "total_articles": len(items),
        "articles_with_summary": has_sum_total,
        "text_verified_articles": text_ver_total,
        "primary_model_name": primary["name"],
        "models": [{k: v for k, v in r.items() if k != "per_item"} for r in results],
    }
    json_path = evidence_dir / "nv13_sentiment_benchmark.json"
    json_path.write_text(json.dumps(json_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 5. Write Markdown report
    lines = [
        f"# Đánh giá & So sánh có kiểm soát 4 cấu hình Phân tích Cảm xúc trên {len(items)} bài báo RSS thực tế",
        "",
        f"- **Thời điểm chạy**: `{ts_str}`",
        f"- **Tập dữ liệu**: `{len(items)}` bài báo thực tế (phục hồi được tóm tắt gốc cho `{has_sum_total}/{len(items)}` bài; `{text_ver_total}/{len(items)}` bài có nhắc trực tiếp tên/ticker coin trong văn bản).",
        "- **Quy tắc ánh xạ**: VADER (`compound >= 0.05` -> `positive`, `<= -0.05` -> `negative`, còn lại `neutral`); FinBERT (`id2label` chuẩn); CryptoBERT (`Bullish` -> `positive`, `Neutral` -> `neutral`, `Bearish` -> `negative`).",
        "",
        "## 1. Bảng so sánh tổng hợp các cấu hình mô hình",
        "",
        f"| Cấu hình mô hình | Phiên bản / Revision | Thiết bị | Accuracy ({len(items)} bài) | Macro-F1 | Accuracy nhóm nhắc coin trực tiếp | Thời gian TB (ms/bài) |",
        "| :--- | :--- | :--- | ---: | ---: | ---: | ---: |",
    ]
    for r in results:
        lines.append(
            f"| **{r['name']}** | `{r['model_id']}` | `{r['device']}` | **`{r['accuracy']:.2%}`** ({r['correct']}/{r['total']}) | "
            f"**`{r['macro_f1']:.4f}`** | `{r['text_verified_accuracy']:.2%}` ({r['text_verified_total']} bài) | `{r['latency_mean_ms']:.1f} ms` |"
        )

    lines.extend([
        "",
        f"## 2. Chỉ số chi tiết theo từng lớp của mô hình sản xuất chính (`{primary['name']}`)",
        "",
        "| Nhãn (Class) | Precision | Recall | F1-Score | Support |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ])
    for lbl in LABELS:
        c = primary["per_class"][lbl]
        lines.append(f"| `{lbl}` | {c['precision']:.4f} | {c['recall']:.4f} | {c['f1']:.4f} | {c['support']} |")

    lines.extend([
        "",
        f"## 3. Hiệu chuẩn độ tin cậy (`{primary['name']}`)",
        "",
        "| Phân nhóm độ tin cậy | Số bài | Accuracy |",
        "| :--- | ---: | ---: |",
        f"| Độ tin cậy cao (`p_max >= 0.80`) | {primary['high_conf_count']} | **`{primary['high_conf_accuracy']:.2%}`** |",
        f"| Độ tin cậy vừa/thấp (`p_max < 0.80`) | {primary['low_conf_count']} | **`{primary['low_conf_accuracy']:.2%}`** |",
        "",
        "## 4. Phân tích các ca bất đồng & lỗi còn lại của mô hình chính",
        "",
        "| ID | Coin | Hiện tượng | Tiêu đề & Link gốc | Thủ công | Dự đoán chính | Các mô hình khác |",
        "| ---: | :--- | :--- | :--- | :--- | :--- | :--- |",
    ])
    for idx, it in enumerate(items):
        p_rec = primary["per_item"][idx]
        if p_rec["correct"]:
            continue
        others = ", ".join(f"{r['name'].split()[0]}={r['per_item'][idx]['pred_label']}" for r in results if r is not primary)
        lines.append(
            f"| {it['id']} | `{it['symbol']}` | {it.get('phenomenon', '—')} | [{it['headline']}]({it['url']}) | "
            f"`{it['manual_label']}` | **`{p_rec['pred_label']}`** (`{p_rec['confidence']:.2f}`) | {others or '—'} |"
        )

    lines.extend([
        "",
        "## 5. Minh chứng tệp xuất",
        "- Bảng dự đoán chi tiết từng bài: `docs/evidence/nv13_predictions_per_article.csv`",
        "- Dữ liệu JSON động cho báo cáo: `docs/evidence/nv13_sentiment_benchmark.json`",
        "- Biểu đồ Ma trận nhầm lẫn & So sánh mô hình: `finbert_confusion_matrix.png`, `sentiment_model_comparison.png`",
    ])
    md_path = evidence_dir / "nv13_finbert_evaluation.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Saved benchmark -> {json_path} & {md_path}")
    for r in results:
        print(f"  - {r['name']}: Acc={r['accuracy']:.2%}, Macro-F1={r['macro_f1']:.4f}, Latency={r['latency_mean_ms']:.1f}ms ({r['model_id']})")
    return {
        "total": primary["total"],
        "accuracy": primary["accuracy"],
        "macro_f1": primary["macro_f1"],
        "high_conf_accuracy": primary["high_conf_accuracy"],
        "models_count": len(results),
    }


if __name__ == "__main__":
    run_evaluation(full_4model="--finbert-only" not in sys.argv)
