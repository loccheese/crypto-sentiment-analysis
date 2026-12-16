"""Ship new lines of data/*.jsonl to Redpanda topics, remembering how far each file has been sent.

The collectors only write files and never need restarting. Run this whenever Redpanda is up:
    python src/shipper/ship.py
It first sends everything written while Redpanda was off, then follows the files (about 1 s behind).
"""
import json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
STATE = DATA / "shipper_offsets.json"
BROKERS = os.getenv("REDPANDA_BROKERS", "localhost:19092")
STREAMS = [("news_raw.jsonl", "news_raw", "news_key"), ("trades_raw.jsonl", "trades_raw", "symbol")]
CHUNK = 8 * 1024 * 1024  # bytes per file per pass, so a large backlog does not fill memory


def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def save_state(state):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    os.replace(tmp, STATE)  # never leaves a half-written state file


def ship_once(producer, state):
    """Send the complete new lines of each file; a file's offset moves only after Redpanda confirmed them."""
    sent = 0
    for name, topic, key_field in STREAMS:
        path = DATA / name
        if not path.exists():
            continue
        offset = state.get(name, 0)
        if path.stat().st_size < offset:
            print(f"{name} is shorter than last time, sending it again from the start", file=sys.stderr)
            offset = 0
        with path.open("rb") as f:
            f.seek(offset)
            chunk = f.read(CHUNK)
        end = chunk.rfind(b"\n") + 1  # a line still being written waits for the next pass
        if not end:
            continue
        failed = []
        for line in chunk[:end].splitlines():
            try:
                key = str(json.loads(line)[key_field])
            except (ValueError, KeyError, TypeError):
                continue  # blank or half-written line left by a crash
            producer.produce(topic, key=key.encode(), value=line,
                             on_delivery=lambda err, msg: err and failed.append(err))
            producer.poll(0)
            sent += 1
        if producer.flush(10) or failed:
            producer.purge()  # drop the rest so the retry does not send it twice
            raise ConnectionError(f"{topic}: {failed[0] if failed else 'Redpanda did not confirm in 10 s'}")
        state[name] = offset + end
        save_state(state)
    return sent


if __name__ == "__main__":
    from confluent_kafka import Producer
    producer = Producer({"bootstrap.servers": BROKERS, "enable.idempotence": True, "linger.ms": 50})
    state, total, last_report = load_state(), 0, time.monotonic()
    print(f"shipping {', '.join(n for n, _, _ in STREAMS)} from {DATA} to {BROKERS}")
    try:
        while True:
            try:
                total += ship_once(producer, state)
                time.sleep(1)
            except ConnectionError as exc:
                print(f"[{time.strftime('%H:%M:%S')}] not sent ({exc}), retrying in 5 s", file=sys.stderr)
                time.sleep(5)
            if total and time.monotonic() - last_report >= 30:
                print(f"[{time.strftime('%H:%M:%S')}] sent {total} records in the last 30 s")
                total, last_report = 0, time.monotonic()
    except KeyboardInterrupt:
        print("stopped")
