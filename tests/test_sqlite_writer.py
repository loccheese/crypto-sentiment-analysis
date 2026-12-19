"""Unit and contract tests for src/sqlite_writer/writer.py. Run: python tests/test_sqlite_writer.py"""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src" / "sqlite_writer"))
import writer


class FakeMsg:
    def __init__(self, topic, payload_bytes, offset=0):
        self._topic = topic
        self._val = payload_bytes
        self._offset = offset
    def topic(self):
        return self._topic
    def value(self):
        return self._val
    def partition(self):
        return 0
    def offset(self):
        return self._offset


class FakeConsumer:
    def __init__(self):
        self.committed = []
    def commit(self, message, asynchronous=False):
        self.committed.append((message.topic(), message.offset()))


c1m = json.loads((root / "fixtures" / "candles_1m.jsonl").read_text(encoding="utf-8").splitlines()[0])
c5s = json.loads((root / "fixtures" / "candles_5s.jsonl").read_text(encoding="utf-8").splitlines()[0])
c1s = json.loads((root / "fixtures" / "candles_1s.jsonl").read_text(encoding="utf-8").splitlines()[0])
news = json.loads((root / "fixtures" / "news_scored.jsonl").read_text(encoding="utf-8").splitlines()[0])
trades = [json.loads(line) for line in (root / "fixtures" / "trades_raw.jsonl").read_text(encoding="utf-8").splitlines()]

with tempfile.TemporaryDirectory() as tmp:
    db_path = Path(tmp) / "app.db"
    dlq_path = Path(tmp) / "dlq.jsonl"
    conn = writer.open_db(db_path)
    try:
        # 1. WAL mode + foreign keys active
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0].lower()
        fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert mode == "wal" and fk == 1
        print("PASS SQLite WAL mode and foreign_keys=ON")

        # 2. Idempotent replay (writing same 1m/5s/1s candle and multi-coin news twice yields no duplicates)
        consumer = FakeConsumer()
        for i in range(2):
            writer.process_kafka_message(conn, FakeMsg("candles_1m", json.dumps(c1m).encode(), i), consumer, dlq_path)
            writer.process_kafka_message(conn, FakeMsg("candles_5s", json.dumps(c5s).encode(), i), consumer, dlq_path)
            writer.process_kafka_message(conn, FakeMsg("candles_1s", json.dumps(c1s).encode(), i), consumer, dlq_path)
            writer.process_kafka_message(conn, FakeMsg("news_scored", json.dumps(news).encode(), i), consumer, dlq_path)

        counts = [
            conn.execute(f"SELECT count(*) FROM {tbl}").fetchone()[0]
            for tbl in ("candles", "candles_5s", "candles_1s", "news", "news_symbols")
        ]
        assert counts == [1, 1, 1, 1, 2], f"unexpected row counts: {counts}"
        assert len(consumer.committed) == 8
        print("PASS idempotent replay across candles (1s/5s/1m), news, and news_symbols")

        # 3. Newer updated_at overwrites headline, label, and updates news_symbols atomically
        newer = dict(
            news,
            headline="Bitcoin, Ethereum and Solana rally sharply",
            symbols=["BTC", "ETH", "SOL"],
            updated_at="2026-12-15T17:05:00.000000Z",
            label="positive",
            p_positive=0.92,
            p_neutral=0.05,
            p_negative=0.03,
        )
        assert writer.upsert_news(conn, newer) is True
        row = conn.execute("SELECT headline, updated_at, p_positive FROM news WHERE news_key = ?", (news["news_key"],)).fetchone()
        syms = [r[0] for r in conn.execute("SELECT symbol FROM news_symbols WHERE news_key = ? ORDER BY symbol", (news["news_key"],)).fetchall()]
        assert row[0] == newer["headline"] and abs(row[2] - 0.92) < 1e-6
        assert syms == ["BTC", "ETH", "SOL"]
        print("PASS newer updated_at overwrites news and refreshes news_symbols")

        # 4. Stale updated_at is ignored and does not revert newer record
        stale = dict(
            news,
            headline="Old outdated version",
            symbols=["BTC"],
            updated_at="2026-12-15T16:59:00.000000Z",
        )
        assert writer.upsert_news(conn, stale) is False
        row_after = conn.execute("SELECT headline FROM news WHERE news_key = ?", (news["news_key"],)).fetchone()
        syms_after = [r[0] for r in conn.execute("SELECT symbol FROM news_symbols WHERE news_key = ? ORDER BY symbol", (news["news_key"],)).fetchall()]
        assert row_after[0] == newer["headline"]
        assert syms_after == ["BTC", "ETH", "SOL"]
        print("PASS stale updated_at ignored without clobbering newer record")

        # 5. Invalid payload logged to DLQ and offset still committed
        bad_consumer = FakeConsumer()
        assert writer.process_kafka_message(conn, FakeMsg("candles_1m", b'{"bad": 1}', 55), bad_consumer, dlq_path) is False
        assert bad_consumer.committed == [("candles_1m", 55)]
        assert dlq_path.exists()
        print("PASS invalid payload logged to DLQ and skipped safely")

        # 6. Reference trade aggregation matches fixtures/candles_1m.jsonl
        from decimal import Decimal
        built = writer.aggregate_trades_to_candles(trades)
        first_1m = [r for r in built["candles_1m"] if r["minute_start_utc"] == c1m["minute_start_utc"]][0]
        writer.VALIDATORS["candles_1m"].validate(first_1m)
        assert [Decimal(first_1m[k]) for k in ("open", "high", "low", "close", "volume")] == [
            Decimal(c1m[k]) for k in ("open", "high", "low", "close", "volume")
        ]
        assert first_1m["trade_count"] == c1m["trade_count"]
        print("PASS offline trade aggregation matches reference 1m candle fixture")
    finally:
        conn.close()
