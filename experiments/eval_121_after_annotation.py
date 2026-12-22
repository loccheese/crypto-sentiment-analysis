"""Section V: Automated End-to-End 121-Article Dual-Annotation & 4-Model Re-Evaluation Workflow.

NEVER fabricates human labels or simulates Cohen's Kappa!
Workflow steps once two human team members fill docs/annotation/sheet_annotator_A.csv and sheet_annotator_B.csv:

Stage 1 (Pre-reconciliation audit & Cohen's Kappa):
    .venv\\Scripts\\python experiments/eval_121_after_annotation.py --stage kappa

    -> Validates both CSVs (refuses incomplete/invalid rows)
    -> Computes real pre-reconciliation Cohen's Kappa & raw agreement for BOTH:
         (a) article_sentiment_label
         (b) coin_impact_label
    -> Exports docs/annotation/disagreements_to_reconcile.csv for human reconciliation
    -> Saves docs/annotation/inter_annotator_kappa.json

Stage 2 (Post-reconciliation 4-model evaluation with Bootstrap 95% CI, McNemar & Summary Impact):
    .venv\\Scripts\\python experiments/eval_121_after_annotation.py --stage evaluate

    -> Reads sheet_annotator_A.csv + sheet_annotator_B.csv + reconciled disagreements_to_reconcile.csv
    -> Builds docs/annotation/gold_121_articles.jsonl
    -> Automatically runs all 4 models (VADER, FinBERT headline, FinBERT headline+summary, CryptoBERT)
       on the 121 reconciled gold articles, computing Bootstrap 95% CIs, paired McNemar tests,
       summary impact, and confidence >= 0.80 coverage!
    -> Outputs docs/evidence/nv13_121_re_evaluation.{json,md}
"""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
ANN_DIR = ROOT / "docs" / "annotation"
EVIDENCE_DIR = ROOT / "docs" / "evidence"

sys.path.insert(0, str(ROOT / "experiments"))
import import_annotations
import eval_sentiment
import sentiment_stats_audit


def run_kappa_stage(sheet_a=ANN_DIR / "sheet_annotator_A.csv", sheet_b=ANN_DIR / "sheet_annotator_B.csv"):
    res_art = import_annotations.evaluate_dual_annotations(Path(sheet_a), Path(sheet_b), label_col="article_sentiment_label")
    if res_art is None:
        print("STOPPED: Human annotator sheets are not yet completely filled. Never fabricates labels.")
        return None
    res_coin = import_annotations.evaluate_dual_annotations(Path(sheet_a), Path(sheet_b), label_col="coin_impact_label")
    combined = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "article_sentiment": res_art,
        "coin_impact": res_coin,
        "next_step": "Fill 'reconciled_label' in docs/annotation/disagreements_to_reconcile.csv, then run --stage evaluate",
    }
    out_p = Path(sheet_a).parent / "inter_annotator_kappa_full.json"
    out_p.write_text(json.dumps(combined, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved pre-reconciliation dual-label Kappa -> {out_p}")
    return combined


def run_evaluate_stage(
    sheet_a=ANN_DIR / "sheet_annotator_A.csv",
    sheet_b=ANN_DIR / "sheet_annotator_B.csv",
    reconcile_csv=ANN_DIR / "disagreements_to_reconcile.csv",
    evidence_dir=EVIDENCE_DIR,
    agreed_only=False,
):
    rows_a = import_annotations._read_csv(Path(sheet_a))
    rows_b = import_annotations._read_csv(Path(sheet_b))
    by_a = {r["news_key"]: r for r in rows_a}
    by_b = {r["news_key"]: r for r in rows_b}
    rec_map = {}
    if Path(reconcile_csv).exists():
        for r in import_annotations._read_csv(Path(reconcile_csv)):
            lbl = (r.get("reconciled_label") or "").strip().lower()
            if lbl in import_annotations.VALID_LABELS:
                rec_map[r["news_key"]] = lbl

    gold_items = []
    unresolved = []
    for nk, ra in sorted(by_a.items(), key=lambda kv: int(kv[1]["item_id"])):
        rb = by_b.get(nk)
        if not rb:
            continue
        la = (ra.get("article_sentiment_label") or "").strip().lower()
        lb = (rb.get("article_sentiment_label") or "").strip().lower()
        if la not in import_annotations.VALID_LABELS or lb not in import_annotations.VALID_LABELS:
            unresolved.append((nk, "missing_raw_human_label"))
            continue
        if la == lb:
            final_lbl = la
        elif nk in rec_map:
            final_lbl = rec_map[nk]
        elif agreed_only:
            continue
        else:
            unresolved.append((nk, f"unreconciled_disagreement:{la}_vs_{lb}"))
            continue
        gold_items.append({
            "id": int(ra["item_id"]),
            "news_key": nk,
            "symbol": ra["primary_coin"],
            "source": ra["source"],
            "headline": ra["headline"],
            "summary": ra.get("summary", ""),
            "url": ra["url"],
            "manual_label": final_lbl,
            "phenomenon": "gold_agreed" if agreed_only else "gold_121_reconciled",
        })

    if unresolved:
        print(f"STOPPED: {len(unresolved)} unresolved items remain before 121-article evaluation (first 5: {unresolved[:5]}).")
        return None

    gold_path = Path(sheet_a).parent / ("gold_agreed_articles.jsonl" if agreed_only else "gold_121_articles.jsonl")
    gold_path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in gold_items) + "\n", encoding="utf-8")
    print(f"Built gold dataset ({len(gold_items)} articles) -> {gold_path}")

    out_121 = Path(evidence_dir) / "eval_121"
    eval_sentiment.run_evaluation(benchmark_path=gold_path, evidence_dir=out_121, full_4model=True)
    stats = sentiment_stats_audit.run_sentiment_stats_audit(
        pred_csv=out_121 / "nv13_predictions_per_article.csv",
        bench_json=out_121 / "nv13_sentiment_benchmark.json",
        out_dir=out_121,
    )
    print(f"Completed 4-model re-evaluation on {len(gold_items)} human-annotated articles -> {out_121}")
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=("kappa", "evaluate"), default="kappa")
    ap.add_argument("--agreed-only", action="store_true", help="evaluate only articles where both annotators agree, skipping unreconciled ones")
    args = ap.parse_args()
    if args.stage == "kappa":
        run_kappa_stage()
    else:
        run_evaluate_stage(agreed_only=args.agreed_only)


if __name__ == "__main__":
    main()
