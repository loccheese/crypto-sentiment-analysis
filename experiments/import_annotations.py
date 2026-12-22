"""Validate two independent human annotation CSVs, compute real Cohen's Kappa, and export disagreements.

NEVER fabricates labels or simulates human agreement. Requires both annotator sheets to be filled.

Run from repo root:
    .venv\\Scripts\\python experiments/import_annotations.py docs/annotation/sheet_annotator_A.csv docs/annotation/sheet_annotator_B.csv
"""
import csv
import json
from pathlib import Path
import sys
from sklearn.metrics import cohen_kappa_score

VALID_LABELS = {"positive", "neutral", "negative"}


def _read_csv(path: Path):
    text = path.read_text(encoding="utf-8-sig")
    delim = ";" if text.splitlines()[0].count(";") > text.splitlines()[0].count(",") else ","
    return list(csv.DictReader(text.splitlines(), delimiter=delim))


def evaluate_dual_annotations(path_a: Path, path_b: Path, label_col="article_sentiment_label"):
    rows_a = _read_csv(path_a)
    rows_b = _read_csv(path_b)
    by_key_a = {r["news_key"]: r for r in rows_a}
    by_key_b = {r["news_key"]: r for r in rows_b}
    common = sorted(set(by_key_a) & set(by_key_b), key=lambda k: int(by_key_a[k]["item_id"]))

    y_a, y_b, missing, invalid, disagreements = [], [], [], [], []
    for nk in common:
        la = (by_key_a[nk].get(label_col) or "").strip().lower()
        lb = (by_key_b[nk].get(label_col) or "").strip().lower()
        if not la or not lb:
            missing.append(nk)
            continue
        if la not in VALID_LABELS or lb not in VALID_LABELS:
            invalid.append((nk, la, lb))
            continue
        y_a.append(la)
        y_b.append(lb)
        if la != lb:
            disagreements.append({
                "item_id": by_key_a[nk]["item_id"],
                "news_key": nk,
                "primary_coin": by_key_a[nk]["primary_coin"],
                "headline": by_key_a[nk]["headline"],
                "label_A": la,
                "label_B": lb,
                "reconciled_label": "",
            })

    if missing or invalid:
        print(f"INCOMPLETE/INVALID: {len(missing)} missing rows, {len(invalid)} invalid label rows. Fill both sheets completely first.")
        return None

    kappa = float(cohen_kappa_score(y_a, y_b, labels=["positive", "neutral", "negative"]))
    raw_agree = sum(a == b for a, b in zip(y_a, y_b)) / len(y_a) if y_a else 0.0

    out_dir = path_a.parent
    # Each label column gets its own files; the unsuffixed ones belong to article_sentiment_label, used by --stage evaluate
    suffix = "" if label_col == "article_sentiment_label" else f"_{label_col}"
    dis_path = out_dir / f"disagreements_to_reconcile{suffix}.csv"
    with dis_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["item_id", "news_key", "primary_coin", "headline", "label_A", "label_B", "reconciled_label"])
        w.writeheader()
        w.writerows(disagreements)

    summary = {
        "label_column": label_col,
        "total_paired": len(y_a),
        "raw_agreement": round(raw_agree, 4),
        "cohens_kappa": round(kappa, 4),
        "disagreements": len(disagreements),
    }
    (out_dir / f"inter_annotator_kappa{suffix}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Cohen's Kappa ({label_col}): {kappa:.4f} | Raw agreement: {raw_agree:.2%} | Disagreements: {len(disagreements)}/{len(y_a)}")
    return summary


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python experiments/import_annotations.py <sheet_A.csv> <sheet_B.csv> [label_col]")
        raise SystemExit(1)
    col = sys.argv[3] if len(sys.argv) > 3 else "article_sentiment_label"
    evaluate_dual_annotations(Path(sys.argv[1]), Path(sys.argv[2]), label_col=col)
