"""Unit and contract tests for src/sentiment/score.py. Run: python tests/test_sentiment.py"""
import json
import sys
import tempfile
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src" / "sentiment"))
import score


class FakeScorer:
    def __init__(self, probs=None, fail=False):
        self.model_id = "ProsusAI/finbert@deadbeef1234"
        self.probs = probs or {"positive": 0.7812344, "neutral": 0.1487656, "negative": 0.0700001}
        self.fail = fail
        self.calls = []

    def predict(self, text):
        self.calls.append(text)
        if self.fail:
            raise RuntimeError("transient CUDA OOM")
        return score.normalize_probs(self.probs)


class FakeMsg:
    def __init__(self, payload_bytes, offset=0):
        self._val = payload_bytes
        self._offset = offset
    def value(self):
        return self._val
    def topic(self):
        return "news_raw"
    def partition(self):
        return 0
    def offset(self):
        return self._offset


class FakeConsumer:
    def __init__(self):
        self.committed = []
    def commit(self, message, asynchronous=False):
        self.committed.append(message.offset())


class FakeProducer:
    def __init__(self, fail=False):
        self.fail = fail
        self.pending = []
        self.sent = []
    def produce(self, topic, key, value, on_delivery):
        self.pending.append((topic, key.decode(), json.loads(value.decode()), on_delivery))
    def poll(self, timeout):
        pass
    def flush(self, timeout):
        for topic, key, val, cb in self.pending:
            cb("broker down" if self.fail else None, None)
            if not self.fail:
                self.sent.append((topic, key, val))
        self.pending = []
        return 0
    def purge(self):
        self.pending = []


validator = Draft202012Validator(
    json.loads((root / "contracts" / "news_scored.schema.json").read_text(encoding="utf-8")),
    format_checker=FormatChecker(),
)
fixture_raw = json.loads((root / "fixtures" / "news_raw.jsonl").read_text(encoding="utf-8").splitlines()[0])

# 1. Single inference for multi-coin article + schema compliance + exact sum = 1
scorer = FakeScorer()
out = score.score_record(fixture_raw, scorer)
validator.validate(out)
assert len(scorer.calls) == 1, "multi-coin article must run FinBERT once"
assert out["symbols"] == ["BTC", "ETH"]
assert out["label"] == "positive"
assert abs(out["p_positive"] + out["p_neutral"] + out["p_negative"] - 1.0) < 1e-6
assert "@" in out["model_id"]
print("PASS single inference per multi-coin article & news_scored schema validation")

# 2. Headline + summary combination
with_summary = dict(fixture_raw, summary="Institutional inflows surge.")
score.score_record(with_summary, scorer)
assert "Institutional inflows surge." in scorer.calls[-1]
print("PASS headline + summary input formatting")

# 3. Kafka offset committed ONLY after successful produce
consumer, producer = FakeConsumer(), FakeProducer()
msg = FakeMsg(json.dumps(fixture_raw).encode("utf-8"), offset=7)
assert score.process_kafka_message(msg, scorer, producer, consumer) is True
assert consumer.committed == [7]
assert len(producer.sent) == 1 and producer.sent[0][1] == "fixture:42"
print("PASS Kafka produce confirmed before offset commit")

# 4. Broker failure prevents offset commit
consumer_fail, producer_fail = FakeConsumer(), FakeProducer(fail=True)
try:
    score.process_kafka_message(msg, scorer, producer_fail, consumer_fail)
    raise AssertionError("delivery failure must raise")
except ConnectionError:
    pass
assert consumer_fail.committed == [], "offset must not be committed when delivery fails"
print("PASS failed delivery preserves Kafka offset for retry")

# 5. Transient model error prevents offset commit
consumer_err, producer_ok = FakeConsumer(), FakeProducer()
try:
    score.process_kafka_message(msg, FakeScorer(fail=True), producer_ok, consumer_err)
    raise AssertionError("model runtime error must propagate for retry")
except RuntimeError:
    pass
assert consumer_err.committed == []
print("PASS transient model error preserves Kafka offset")

# 6. Malformed payload goes to DLQ and advances offset
with tempfile.TemporaryDirectory() as tmp:
    dlq = Path(tmp) / "dlq.jsonl"
    consumer_dlq = FakeConsumer()
    bad_msg = FakeMsg(b'{"broken_json": true}', offset=99)
    assert score.process_kafka_message(bad_msg, scorer, FakeProducer(), consumer_dlq, dlq_path=dlq) is False
    assert consumer_dlq.committed == [99]
    assert dlq.exists() and "invalid news_raw" in dlq.read_text(encoding="utf-8")
    print("PASS invalid schema record logged to DLQ and skipped safely")

    # 7. Offline file scoring & idempotent skip
    in_f, out_f = Path(tmp) / "news_raw.jsonl", Path(tmp) / "news_scored.jsonl"
    in_f.write_text(json.dumps(fixture_raw) + "\n", encoding="utf-8")
    assert score.score_file(FakeScorer(), in_f, out_f, dlq_path=dlq) == 1
    assert score.score_file(FakeScorer(), in_f, out_f, dlq_path=dlq) == 0
    print("PASS offline file scoring and duplicate skip")

if "--live-model" in sys.argv:
    real_scorer = score.FinBertScorer()
    live_out = score.score_record(fixture_raw, real_scorer)
    validator.validate(live_out)
    print(f"PASS live FinBERT ({live_out['model_id']}): label={live_out['label']}, pos={live_out['p_positive']}")
