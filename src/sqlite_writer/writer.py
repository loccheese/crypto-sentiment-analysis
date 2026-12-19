"""Single SQLite writer: consume candles_{1s,5s,1m} + news_scored and upsert into data/app.db.

Run from the repo root:
    python src/sqlite_writer/writer.py               (stream Redpanda -> data/app.db)
    python src/sqlite_writer/writer.py --once        (drain current Redpanda backlog, then exit)
    python src/sqlite_writer/writer.py --from-files  (offline ingest from data/*.jsonl into data/app.db)
"""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
DEFAULT_DB = Path(os.getenv("SQLITE_DB_PATH", str(DATA / "app.db")))
INIT_SQL = ROOT / "sql" / "init.sql"
DLQ_PATH = DATA / "writer_dlq.jsonl"
BROKERS = os.getenv("REDPANDA_BROKERS", "localhost:19092")
GROUP_ID = os.getenv("WRITER_GROUP_ID", "sqlite-writer-v1")
TOPICS = ["candles_1m", "candles_5s", "candles_1s", "news_scored"]

VALIDATORS = {
    topic: Draft202012Validator(
        json.loads((ROOT / "contracts" / f"{topic}.schema.json").read_text(encoding="utf-8")),
        format_checker=FormatChecker(),
    )
    for topic in ("candles_1m", "candles_5s", "candles_1s", "news_scored", "trades_raw")
}

CANDLE_TARGET = {
    "candles_1m": ("candles", "minute_start_utc"),
    "candles_5s": ("candles_5s", "window_start_utc"),
    "candles_1s": ("candles_1s", "window_start_utc"),
}


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def open_db(db_path=DEFAULT_DB):
    """Open SQLite database in WAL mode with foreign_keys=ON, busy_timeout=5000, and init DDL."""
    if str(db_path) != ":memory:":
        db_path = Path(db_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.executescript(INIT_SQL.read_text(encoding="utf-8"))
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def upsert_candle(conn, topic, record):
    errors = list(VALIDATORS[topic].iter_errors(record))
    if errors:
        raise ValueError(f"invalid {topic}: {errors[0].message}")
    table, ts_col = CANDLE_TARGET[topic]
    with conn:
        conn.execute(
            f"""
            INSERT OR REPLACE INTO {table}
                (symbol, {ts_col}, open, high, low, close, volume, trade_count)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["symbol"],
                record[ts_col],
                record["open"],
                record["high"],
                record["low"],
                record["close"],
                record["volume"],
                int(record["trade_count"]),
            ),
        )
    return True


def upsert_news(conn, record):
    """Upsert news_scored atomically; ignore stale records whose updated_at is older than stored."""
    errors = list(VALIDATORS["news_scored"].iter_errors(record))
    if errors:
        raise ValueError(f"invalid news_scored: {errors[0].message}")

    existing = conn.execute(
        "SELECT updated_at FROM news WHERE news_key = ?", (record["news_key"],)
    ).fetchone()
    if existing is not None and record["updated_at"] < existing[0]:
        return False

    with conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO news (
                news_key, source, headline, summary, url,
                published_at, updated_at, received_at,
                label, p_positive, p_neutral, p_negative, model_id, scored_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["news_key"],
                record["source"],
                record["headline"],
                record["summary"],
                record["url"],
                record["published_at"],
                record["updated_at"],
                record["received_at"],
                record["label"],
                float(record["p_positive"]),
                float(record["p_neutral"]),
                float(record["p_negative"]),
                record["model_id"],
                record["scored_at"],
            ),
        )
        conn.execute("DELETE FROM news_symbols WHERE news_key = ?", (record["news_key"],))
        conn.executemany(
            "INSERT INTO news_symbols (news_key, symbol) VALUES (?, ?)",
            [(record["news_key"], sym) for sym in record["symbols"]],
        )
    return True


def apply_record(conn, topic, record):
    if topic in CANDLE_TARGET:
        return upsert_candle(conn, topic, record)
    if topic == "news_scored":
        return upsert_news(conn, record)
    raise ValueError(f"unsupported topic: {topic}")


def log_dlq(topic, raw_bytes, reason, dlq_path=DLQ_PATH):
    dlq_path = Path(dlq_path)
    dlq_path.parent.mkdir(parents=True, exist_ok=True)
    text = raw_bytes.decode("utf-8", errors="replace") if isinstance(raw_bytes, (bytes, bytearray)) else str(raw_bytes)
    entry = {"logged_at": utc_now(), "topic": topic, "reason": str(reason), "payload": text}
    with dlq_path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(entry, ensure_ascii=False) + "\n")


def process_kafka_message(conn, msg, consumer, dlq_path=DLQ_PATH):
    """Write record to SQLite first, then commit Kafka offset. Rollback and preserve offset on DB error."""
    topic = msg.topic()
    raw_bytes = msg.value()
    try:
        rec = json.loads(raw_bytes.decode("utf-8"))
        written = apply_record(conn, topic, rec)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        log_dlq(topic, raw_bytes, exc, dlq_path=dlq_path)
        print(f"[{utc_now()}] invalid {topic} logged to DLQ and skipped: {exc}", file=sys.stderr)
        consumer.commit(message=msg, asynchronous=False)
        return False
    except sqlite3.Error:
        conn.rollback()
        raise

    consumer.commit(message=msg, asynchronous=False)
    return written


def _fmt_dec(val):
    s = format(val, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def aggregate_trades_to_candles(trades):
    """Reference OHLCV aggregation (1s, 5s, 1m) matching Flink candles.sql and tests/verify_contracts.py."""
    buckets = {"candles_1s": defaultdict(dict), "candles_5s": defaultdict(dict), "candles_1m": defaultdict(dict)}
    for row in trades:
        if list(VALIDATORS["trades_raw"].iter_errors(row)):
            continue
        dt = datetime.fromisoformat(row["trade_time"].replace("Z", "+00:00")).astimezone(timezone.utc)
        w1s = dt.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%S.000000Z")
        w5s = dt.replace(second=(dt.second // 5) * 5, microsecond=0).strftime("%Y-%m-%dT%H:%M:%S.000000Z")
        w1m = dt.replace(second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M:00.000000Z")
        sym, tid = row["symbol"], row["trade_id"]
        buckets["candles_1s"][(sym, w1s)][tid] = row
        buckets["candles_5s"][(sym, w5s)][tid] = row
        buckets["candles_1m"][(sym, w1m)][tid] = row

    out = {"candles_1s": [], "candles_5s": [], "candles_1m": []}
    for topic, grouped in buckets.items():
        _, ts_col = CANDLE_TARGET[topic]
        for (sym, win_start), by_id in sorted(grouped.items()):
            ordered = sorted(by_id.values(), key=lambda r: (r["trade_time"], int(r["trade_id"]) if r["trade_id"].isdigit() else r["trade_id"]))
            prices = [Decimal(r["price"]) for r in ordered]
            vol = sum(Decimal(r["quantity"]) for r in ordered)
            out[topic].append({
                "schema_version": 1,
                "symbol": sym,
                ts_col: win_start,
                "open": _fmt_dec(prices[0]),
                "high": _fmt_dec(max(prices)),
                "low": _fmt_dec(min(prices)),
                "close": _fmt_dec(prices[-1]),
                "volume": _fmt_dec(vol),
                "trade_count": len(ordered),
            })
    return out


def ingest_files(conn, data_dir=DATA, dlq_path=DLQ_PATH):
    """Offline ingest of data/*.jsonl (plus trades_raw.jsonl aggregation if candle files are absent)."""
    data_dir = Path(data_dir)
    counts = CounterDict()

    for topic in TOPICS:
        f = data_dir / f"{topic}.jsonl"
        if not f.exists():
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                if apply_record(conn, topic, json.loads(line)):
                    counts[topic] += 1
            except (json.JSONDecodeError, ValueError) as exc:
                log_dlq(topic, line, exc, dlq_path=dlq_path)

    trades_file = data_dir / "trades_raw.jsonl"
    if trades_file.exists() and not (data_dir / "candles_1m.jsonl").exists():
        trades = []
        for line in trades_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                trades.append(json.loads(line))
            except json.JSONDecodeError:
                pass
        built = aggregate_trades_to_candles(trades)
        for topic, rows in built.items():
            for rec in rows:
                if apply_record(conn, topic, rec):
                    counts[topic] += 1

    print(f"[{utc_now()}] offline ingest complete: {dict(counts)}")
    return dict(counts)


class CounterDict(dict):
    def __missing__(self, key):
        return 0


def stream_kafka(db_path=DEFAULT_DB, once=False):
    from confluent_kafka import Consumer, TopicPartition

    conn = open_db(db_path)
    consumer = Consumer({
        "bootstrap.servers": BROKERS,
        "group.id": GROUP_ID,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
    })
    consumer.subscribe(TOPICS)
    print(f"[{utc_now()}] writing {', '.join(TOPICS)} from {BROKERS} -> {db_path} (group={GROUP_ID})")

    totals = CounterDict()
    idle_polls, last_report = 0, time.monotonic()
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
                if process_kafka_message(conn, msg, consumer):
                    totals[msg.topic()] += 1
            except sqlite3.Error as exc:
                consumer.seek(TopicPartition(msg.topic(), msg.partition(), msg.offset()))
                print(f"[{utc_now()}] sqlite error ({exc}), offset preserved; retrying in 3s", file=sys.stderr)
                time.sleep(3)

            if sum(totals.values()) and (time.monotonic() - last_report >= 15 or once):
                print(f"[{utc_now()}] upserted so far: {dict(totals)}")
                last_report = time.monotonic()
    except KeyboardInterrupt:
        print("stopped")
    finally:
        consumer.close()
        conn.close()
    return dict(totals)


if __name__ == "__main__":
    if "--from-files" in sys.argv:
        connection = open_db(DEFAULT_DB)
        try:
            ingest_files(connection)
        finally:
            connection.close()
    else:
        stream_kafka(DEFAULT_DB, once="--once" in sys.argv)
