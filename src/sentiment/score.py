"""Consume news_raw, score sentiment once per article with ProsusAI/finbert, and emit news_scored.

Run from the repo root:
    python src/sentiment/score.py              (stream Redpanda: news_raw -> news_scored)
    python src/sentiment/score.py --once       (drain current backlog from Redpanda, then exit)
    python src/sentiment/score.py --from-file  (offline batch: data/news_raw.jsonl -> data/news_scored.jsonl)
"""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
MODELS_DIR = ROOT / "models"
DLQ_PATH = DATA / "sentiment_dlq.jsonl"
BROKERS = os.getenv("REDPANDA_BROKERS", "localhost:19092")
GROUP_ID = os.getenv("SENTIMENT_GROUP_ID", "sentiment-v1")
IN_TOPIC = "news_raw"
OUT_TOPIC = "news_scored"
MODEL_NAME = os.getenv("FINBERT_MODEL", "ProsusAI/finbert")

RAW_VALIDATOR = Draft202012Validator(
    json.loads((ROOT / "contracts" / "news_raw.schema.json").read_text(encoding="utf-8")),
    format_checker=FormatChecker(),
)
SCORED_VALIDATOR = Draft202012Validator(
    json.loads((ROOT / "contracts" / "news_scored.schema.json").read_text(encoding="utf-8")),
    format_checker=FormatChecker(),
)


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def build_input_text(record):
    """Combine headline and optional summary for FinBERT inference."""
    headline = (record.get("headline") or "").strip()
    summary = (record.get("summary") or "").strip()
    return f"{headline}\n{summary}" if summary else headline


def normalize_probs(raw_probs):
    """Round 3 class probabilities to 6 decimals while guaranteeing their exact sum is 1.0."""
    labels = ("positive", "neutral", "negative")
    missing = [k for k in labels if k not in raw_probs]
    if missing:
        raise ValueError(f"model output missing labels: {missing}")
    top = max(labels, key=lambda k: float(raw_probs[k]))
    rounded = {}
    other_sum = 0.0
    for k in labels:
        if k != top:
            val = round(max(0.0, min(1.0, float(raw_probs[k]))), 6)
            rounded[k] = val
            other_sum += val
    rounded[top] = round(max(0.0, min(1.0, 1.0 - other_sum)), 6)
    label = max(labels, key=lambda k: rounded[k])
    return label, rounded


def _resolve_cached_revision(model_name, cache_dir, config_hash=None):
    if config_hash:
        return str(config_hash)[:12]
    ref_file = Path(cache_dir) / f"models--{model_name.replace('/', '--')}" / "refs" / "main"
    if ref_file.exists():
        rev = ref_file.read_text(encoding="utf-8").strip()
        if rev:
            return rev[:12]
    return "main"


class FinBertScorer:
    """Lazy wrapper around ProsusAI/finbert (eval + inference_mode, max_length=512)."""

    def __init__(self, model_name=MODEL_NAME, cache_dir=MODELS_DIR, device=None):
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
        rev = _resolve_cached_revision(
            model_name, cache_dir, getattr(self.model.config, "_commit_hash", None)
        )
        self.model_id = f"{model_name}@{rev}"
        self.id2label = {int(i): str(lbl).lower() for i, lbl in self.model.config.id2label.items()}

    def predict(self, text):
        torch = self._torch
        inputs = self.tokenizer(
            text, truncation=True, max_length=512, return_tensors="pt"
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with torch.inference_mode():
            logits = self.model(**inputs).logits
            probs = torch.softmax(logits, dim=-1)[0].detach().cpu().tolist()
        raw = {self.id2label[i]: probs[i] for i in range(len(probs))}
        return normalize_probs(raw)


def score_record(raw_record, scorer, scored_at=None):
    """Validate one news_raw dict, run scorer once (regardless of symbol count), return news_scored dict."""
    raw_errors = list(RAW_VALIDATOR.iter_errors(raw_record))
    if raw_errors:
        raise ValueError(f"invalid news_raw: {raw_errors[0].message}")

    text = build_input_text(raw_record)
    label, probs = scorer.predict(text)
    scored = {
        "schema_version": 1,
        "source": raw_record["source"],
        "news_key": raw_record["news_key"],
        "symbols": raw_record["symbols"],
        "headline": raw_record["headline"],
        "summary": raw_record["summary"],
        "url": raw_record["url"],
        "published_at": raw_record["published_at"],
        "updated_at": raw_record["updated_at"],
        "received_at": raw_record["received_at"],
        "label": label,
        "p_positive": probs["positive"],
        "p_negative": probs["negative"],
        "p_neutral": probs["neutral"],
        "model_id": scorer.model_id,
        "scored_at": scored_at or utc_now(),
    }
    out_errors = list(SCORED_VALIDATOR.iter_errors(scored))
    if out_errors:
        raise ValueError(f"invalid news_scored: {out_errors[0].message}")
    return scored


def log_dlq(raw_bytes, reason, dlq_path=DLQ_PATH):
    dlq_path = Path(dlq_path)
    dlq_path.parent.mkdir(parents=True, exist_ok=True)
    payload_text = raw_bytes.decode("utf-8", errors="replace") if isinstance(raw_bytes, (bytes, bytearray)) else str(raw_bytes)
    entry = {"logged_at": utc_now(), "reason": str(reason), "payload": payload_text}
    with dlq_path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(entry, ensure_ascii=False) + "\n")


def process_kafka_message(msg, scorer, producer, consumer, dlq_path=DLQ_PATH):
    """Process one Kafka message: produce news_scored and confirm before committing news_raw offset."""
    raw_bytes = msg.value()
    try:
        raw_rec = json.loads(raw_bytes.decode("utf-8"))
        scored = score_record(raw_rec, scorer)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        log_dlq(raw_bytes, exc, dlq_path=dlq_path)
        print(f"[{utc_now()}] invalid news_raw logged to DLQ and skipped: {exc}", file=sys.stderr)
        consumer.commit(message=msg, asynchronous=False)
        return False

    failed = []
    payload = json.dumps(scored, ensure_ascii=False).encode("utf-8")
    producer.produce(
        OUT_TOPIC,
        key=scored["news_key"].encode("utf-8"),
        value=payload,
        on_delivery=lambda err, _m: err and failed.append(err),
    )
    producer.poll(0)
    if producer.flush(10) or failed:
        producer.purge()
        raise ConnectionError(f"news_scored delivery failed: {failed[0] if failed else 'flush timeout'}")

    consumer.commit(message=msg, asynchronous=False)
    return True


def score_file(scorer, in_path=None, out_path=None, dlq_path=DLQ_PATH):
    """Offline mode: score unscored records from data/news_raw.jsonl into data/news_scored.jsonl."""
    in_path = Path(in_path or (DATA / "news_raw.jsonl"))
    out_path = Path(out_path or (DATA / "news_scored.jsonl"))
    if not in_path.exists():
        print(f"[{utc_now()}] {in_path} not found; nothing to score")
        return 0

    done = {}
    if out_path.exists():
        for line in out_path.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
                done[rec["news_key"]] = rec.get("updated_at", "")
            except (ValueError, KeyError):
                pass

    out_path.parent.mkdir(parents=True, exist_ok=True)
    added = 0
    with out_path.open("a", encoding="utf-8") as out:
        for line in in_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                raw_rec = json.loads(line)
                key = raw_rec.get("news_key")
                if key in done and raw_rec.get("updated_at", "") <= done[key]:
                    continue
                scored = score_record(raw_rec, scorer)
            except (json.JSONDecodeError, ValueError) as exc:
                log_dlq(line, exc, dlq_path=dlq_path)
                continue
            out.write(json.dumps(scored, ensure_ascii=False) + "\n")
            out.flush()
            done[scored["news_key"]] = scored["updated_at"]
            added += 1
    print(f"[{utc_now()}] +{added} scored ({len(done)} total) -> {out_path}")
    return added


def stream_kafka(once=False):
    from confluent_kafka import Consumer, Producer

    print(f"[{utc_now()}] loading {MODEL_NAME} (cache: {MODELS_DIR})...")
    scorer = FinBertScorer()
    print(f"[{utc_now()}] loaded {scorer.model_id} on {scorer.device}")

    consumer = Consumer({
        "bootstrap.servers": BROKERS,
        "group.id": GROUP_ID,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
    })
    producer = Producer({
        "bootstrap.servers": BROKERS,
        "enable.idempotence": True,
        "acks": "all",
    })
    consumer.subscribe([IN_TOPIC])
    print(f"[{utc_now()}] consuming {IN_TOPIC} -> {OUT_TOPIC} on {BROKERS} (group={GROUP_ID})")

    count, idle_polls = 0, 0
    try:
        while True:
            msg = consumer.poll(1.0)
            if msg is None:
                idle_polls += 1
                if once and idle_polls >= 3:
                    break
                continue
            if msg.error():
                print(f"[{utc_now()}] kafka error: {msg.error()}", file=sys.stderr)
                continue
            idle_polls = 0
            try:
                if process_kafka_message(msg, scorer, producer, consumer):
                    count += 1
                    if count % 10 == 1 or once:
                        print(f"[{utc_now()}] scored #{count} (last key={msg.key().decode('utf-8', 'replace') if msg.key() else '?'})")
            except Exception as exc:
                # Transient model or broker error: do NOT commit offset; seek back so next poll retries it.
                from confluent_kafka import TopicPartition
                consumer.seek(TopicPartition(msg.topic(), msg.partition(), msg.offset()))
                print(f"[{utc_now()}] transient error ({type(exc).__name__}: {exc}), retrying in 5s", file=sys.stderr)
                time.sleep(5)
    except KeyboardInterrupt:
        print("stopped")
    finally:
        consumer.close()
    return count


if __name__ == "__main__":
    if "--from-file" in sys.argv:
        scorer = FinBertScorer()
        print(f"[{utc_now()}] loaded {scorer.model_id} on {scorer.device}")
        score_file(scorer)
    else:
        stream_kafka(once="--once" in sys.argv)
