"""Side experiment: does crypto-news training data beat the production FinBERT? Changes nothing in the pipeline.

Data: ExponentialScience/DLT-Sentiment-News (CryptoPanic votes, 2021 - May 2025, CC-BY-NC-4.0). It ends before the
first test article, so no test article can leak into training.
Settings are fixed up front; the 104 agreed articles are only used once, for the final score.

Run from repo root (about 1 hour on a laptop CPU):
    .venv\\Scripts\\python experiments/finetune_crypto_news.py
"""
import json
from pathlib import Path
import random
import sys
import time

import pandas as pd
import torch
from huggingface_hub import HfApi, hf_hub_download
from sklearn.metrics import accuracy_score, f1_score
from transformers import AutoModelForSequenceClassification, AutoTokenizer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments"))
import eval_sentiment
from sentiment_stats_audit import mcnemar_exact

MODELS_DIR = ROOT / "models"
TEST_PATH = ROOT / "docs" / "annotation" / "gold_agreed_articles.jsonl"
OUT_PATH = ROOT / "docs" / "evidence" / "eval_121" / "finetune_experiment.json"
DATASET = "ExponentialScience/DLT-Sentiment-News"
FINBERT = "ProsusAI/finbert"
LEDGERBERT = "ExponentialScience/LedgerBERT-Market-Sentiment"
DIRECTION = ["neutral", "negative", "positive"]  # dataset order: neutral, bearish, bullish
PER_CLASS, EPOCHS, BATCH, LR, MAX_LEN, SEED = 1000, 2, 16, 2e-5, 128, 2026
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


def to_label(name):
    n = name.lower()
    return "positive" if n in ("positive", "bullish") else "negative" if n in ("negative", "bearish") else "neutral" if n == "neutral" else None


def load(model_id):
    tok = AutoTokenizer.from_pretrained(model_id, cache_dir=str(MODELS_DIR))
    model = AutoModelForSequenceClassification.from_pretrained(model_id, cache_dir=str(MODELS_DIR)).to(DEVICE)
    labels = [to_label(model.config.id2label[i]) for i in range(model.config.num_labels)]
    if None in labels:  # generic LABEL_0..2: the model was trained with the dataset's own order
        labels = DIRECTION
    print(f"{model_id}: {model.config.id2label} -> {labels}")
    return tok, model, labels


def text_of(headline, summary):
    return f"{headline.strip()}\n{summary}" if summary else headline.strip()


@torch.no_grad()
def predict(tok, model, labels, texts):
    model.eval()
    out = []
    for i in range(0, len(texts), 32):
        enc = tok(texts[i:i + 32], padding=True, truncation=True, max_length=512, return_tensors="pt").to(DEVICE)
        out += [labels[j] for j in model(**enc).logits.argmax(-1).tolist()]
    return out


def training_rows():
    files = [f for f in HfApi().list_repo_files(DATASET, repo_type="dataset") if f.endswith(".parquet")]
    df = pd.concat([pd.read_parquet(hf_hub_download(DATASET, f, repo_type="dataset", cache_dir=str(MODELS_DIR))) for f in files])
    print("dataset:", len(df), "rows,", df["market_direction"].value_counts().to_dict())
    rows = []
    for idx, label in enumerate(DIRECTION):
        for r in df[df["market_direction"] == idx].sample(PER_CLASS, random_state=SEED).itertuples():
            rows.append((text_of(r.title, r.description), label))
    random.Random(SEED).shuffle(rows)
    return rows


def finetune(tok, model, labels, rows):
    torch.manual_seed(SEED)
    opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.01)
    total = EPOCHS * ((len(rows) + BATCH - 1) // BATCH)
    warmup = max(1, total // 10)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min((s + 1) / warmup, (total - s) / (total - warmup)))
    step, t0 = 0, time.time()
    for _ in range(EPOCHS):
        model.train()
        random.shuffle(rows)
        for i in range(0, len(rows), BATCH):
            batch = rows[i:i + BATCH]
            enc = tok([t for t, _ in batch], padding=True, truncation=True, max_length=MAX_LEN, return_tensors="pt").to(DEVICE)
            loss = model(**enc, labels=torch.tensor([labels.index(y) for _, y in batch], device=DEVICE)).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad()
            step += 1
            if step % 20 == 0 or step == total:
                print(f"  step {step}/{total} loss={loss.item():.3f}, about {(time.time() - t0) / step * (total - step) / 60:.0f} min left", flush=True)


def main():
    random.seed(SEED)
    if not TEST_PATH.exists():
        raise SystemExit(f"Missing {TEST_PATH}. Run eval_121_after_annotation.py --stage evaluate --agreed-only first.")
    test = [json.loads(line) for line in TEST_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    dev = eval_sentiment.load_benchmark_with_summaries()
    sets = {f"old_{len(dev)}": dev, f"agreed_{len(test)}": test}
    main_set = f"agreed_{len(test)}"
    results, preds = {}, {}

    def score(name, tok, model, labels):
        results[name] = {}
        for sname, items in sets.items():
            y = [it["manual_label"] for it in items]
            p = predict(tok, model, labels, [text_of(it["headline"], it.get("summary")) for it in items])
            preds[(name, sname)] = p
            results[name][sname] = {"correct": sum(a == b for a, b in zip(y, p)), "total": len(y),
                                    "accuracy": round(accuracy_score(y, p), 4),
                                    "macro_f1": round(f1_score(y, p, average="macro", zero_division=0), 4)}
        print(f"RESULT {name}: {results[name]}", flush=True)

    score("LedgerBERT-Market-Sentiment", *load(LEDGERBERT))
    rows = training_rows()
    tok, model, labels = load(FINBERT)
    score("FinBERT (production)", tok, model, labels)
    print(f"fine-tuning on {len(rows)} articles, {EPOCHS} epochs, device={DEVICE}")
    finetune(tok, model, labels, rows)
    score("FinBERT fine-tuned on crypto news", tok, model, labels)

    y = [it["manual_label"] for it in test]
    base = preds[("FinBERT (production)", main_set)]
    for name in results:
        if name != "FinBERT (production)":
            results[name]["mcnemar_vs_production"] = mcnemar_exact(y, preds[(name, main_set)], base)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps({
        "training_data": DATASET, "license": "CC-BY-NC-4.0", "train_articles": len(rows), "epochs": EPOCHS, "learning_rate": LR,
        "batch_size": BATCH, "max_length": MAX_LEN, "seed": SEED, "device": DEVICE, "results": results,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    print(f"Saved -> {OUT_PATH}")


if __name__ == "__main__":
    main()
