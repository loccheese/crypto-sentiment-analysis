"""Section 4: Isolated Fault-Tolerance & Resilience Test Suite (6 scenarios).

STRICT ISOLATION: Runs entirely inside TemporaryDirectory; never interrupts live collectors
or modifies data/app.db.

Scenarios tested:
  1. Redpanda broker outage / pause & full backlog catch-up via shipper byte-offset persistence
  2. Crash mid-write (truncated JSONL line) recovery in news_collector & shipper
  3. Duplicate trade replay (3x) deduplication & exact Decimal OHLCV verification
  4. Late-arriving trades around 5-second Flink watermark boundary (+3s accepted vs +7s dropped)
  5. Duplicate RSS item across multiple feeds & repeated poll cycles
  6. SQLite writer restart + duplicate & stale out-of-order updated_at news replay

Outputs:
  - docs/evidence/bigdata_fault_tolerance.json
  - docs/evidence/bigdata_fault_tolerance.md

Run from repo root:
    .venv\\Scripts\\python experiments/fault_tolerance_test.py
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "evidence"
sys.path.insert(0, str(ROOT / "src" / "shipper"))
sys.path.insert(0, str(ROOT / "src" / "sqlite_writer"))
sys.path.insert(0, str(ROOT / "src" / "news_collector"))
import ship
import writer
import collect as news_collect


class SwitchableFakeBroker:
    """Simulates a Redpanda broker that can be paused (outage) and restarted cleanly."""

    def __init__(self, online=True):
        self.online = online
        self.pending = []
        self.delivered = []

    def produce(self, topic, key, value, on_delivery):
        self.pending.append((topic, key.decode(), json.loads(value.decode()), on_delivery))

    def poll(self, timeout):
        pass

    def flush(self, timeout):
        for topic, key, val, cb in self.pending:
            cb(None if self.online else "broker_down", None)
            if self.online:
                self.delivered.append((topic, key, val))
        self.pending = []
        return 0

    def purge(self):
        self.pending = []


def simulate_watermark_filter(stream_events, watermark_delay_s=5):
    """Reference implementation of Flink's `WATERMARK FOR ts AS ts - INTERVAL '5' SECOND`."""
    max_event_ts = None
    accepted, late_dropped = [], []
    for ev in stream_events:
        ev_dt = datetime.fromisoformat(ev["trade_time"].replace("Z", "+00:00"))
        if max_event_ts is None or ev_dt > max_event_ts:
            max_event_ts = ev_dt
        watermark = max_event_ts - timedelta(seconds=watermark_delay_s)
        if ev_dt < watermark:
            late_dropped.append(ev)
        else:
            accepted.append(ev)
    return accepted, late_dropped


def run_fault_tolerance_suite():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    scenarios = []

    # 1. Broker Outage & Backlog Catch-up
    with tempfile.TemporaryDirectory() as tmp:
        orig_data, orig_state = ship.DATA, ship.STATE
        try:
            ship.DATA = Path(tmp)
            ship.STATE = Path(tmp) / "shipper_offsets.json"
            tf = ship.DATA / "trades_raw.jsonl"
            # Write 500 trades while broker is ONLINE -> ship
            t_online = [json.dumps({"symbol": "BTC", "trade_id": str(i)}) for i in range(500)]
            tf.write_text("\n".join(t_online) + "\n", encoding="utf-8")
            broker = SwitchableFakeBroker(online=True)
            state = ship.load_state()
            ship.ship_once(broker, state)
            assert len(broker.delivered) == 500

            # Broker PAUSED while 1,500 new trades accumulate in backlog
            broker.online = False
            backlog = [json.dumps({"symbol": "BTC", "trade_id": str(500 + i)}) for i in range(1500)]
            with tf.open("a", encoding="utf-8") as f:
                f.write("\n".join(backlog) + "\n")
            try:
                ship.ship_once(broker, ship.load_state())
                raise AssertionError("outage must raise ConnectionError")
            except ConnectionError:
                pass
            assert len(broker.delivered) == 500  # offset preserved!

            # Broker RESTARTED -> measure catch-up time and exact zero loss / zero duplicate
            broker.online = True
            t0 = time.perf_counter()
            ship.ship_once(broker, ship.load_state())
            catchup_ms = (time.perf_counter() - t0) * 1000.0
            ids = [x[2]["trade_id"] for x in broker.delivered]
            assert len(ids) == 2000 and len(set(ids)) == 2000
            scenarios.append({
                "id": "FT1",
                "scenario": "Tạm dừng & khởi động lại Broker (Backlog 1.500 bản ghi)",
                "passed": True,
                "recovery_ms": round(catchup_ms, 2),
                "lost": 0,
                "duplicates": 0,
                "detail": "Offset byte giữ nguyên trong suốt thời gian broker tắt; khi bật lại gửi bù đủ 1.500/1.500 bản ghi (tổng 2.000/2.000 duy nhất).",
            })
        finally:
            ship.DATA, ship.STATE = orig_data, orig_state

    # 2. Crash Mid-Write JSONL Recovery
    with tempfile.TemporaryDirectory() as tmp:
        orig_data, orig_state = ship.DATA, ship.STATE
        try:
            ship.DATA = Path(tmp)
            ship.STATE = Path(tmp) / "shipper_offsets.json"
            nf = ship.DATA / "news_raw.jsonl"
            nf.write_text('{"news_key": "k1"}\n{"news_key": "corrupted_half_line\n{"news_key": "k2"}\n', encoding="utf-8")
            broker = SwitchableFakeBroker(online=True)
            t0 = time.perf_counter()
            ship.ship_once(broker, ship.load_state())
            rec_ms = (time.perf_counter() - t0) * 1000.0
            keys = [x[1] for x in broker.delivered]
            assert keys == ["k1", "k2"]
            scenarios.append({
                "id": "FT2",
                "scenario": "Sập nguồn giữa lúc ghi dòng JSONL (dòng hỏng nửa chừng)",
                "passed": True,
                "recovery_ms": round(rec_ms, 2),
                "lost": 0,
                "duplicates": 0,
                "detail": "Bỏ qua an toàn dòng JSON hỏng và tiếp tục xử lý đầy đủ 2/2 bản ghi hợp lệ xung quanh.",
            })
        finally:
            ship.DATA, ship.STATE = orig_data, orig_state

    # 3. Duplicate Trade Replay (3x) Deduplication & Exact OHLCV
    base_trades = [
        {"schema_version": 1, "source": "kraken", "symbol": "BTC", "quote": "USD", "trade_id": "101", "price": "50000", "quantity": "0.25", "trade_time": "2026-12-22T01:00:10.000000Z", "received_at": "2026-12-22T01:00:10.050000Z"},
        {"schema_version": 1, "source": "kraken", "symbol": "BTC", "quote": "USD", "trade_id": "102", "price": "50200", "quantity": "0.75", "trade_time": "2026-12-22T01:00:25.000000Z", "received_at": "2026-12-22T01:00:25.050000Z"},
        {"schema_version": 1, "source": "kraken", "symbol": "BTC", "quote": "USD", "trade_id": "103", "price": "49900", "quantity": "0.50", "trade_time": "2026-12-22T01:00:40.000000Z", "received_at": "2026-12-22T01:00:40.050000Z"},
    ]
    replayed_3x = base_trades * 3
    t0 = time.perf_counter()
    built = writer.aggregate_trades_to_candles(replayed_3x)
    dedup_ms = (time.perf_counter() - t0) * 1000.0
    c1m = built["candles_1m"][0]
    assert c1m["trade_count"] == 3 and Decimal(c1m["volume"]) == Decimal("1.5")
    assert (c1m["open"], c1m["high"], c1m["low"], c1m["close"]) == ("50000", "50200", "49900", "49900")
    scenarios.append({
        "id": "FT3",
        "scenario": "Phát lại giao dịch trùng lặp gấp 3 lần (9 dòng -> 3 giao dịch duy nhất)",
        "passed": True,
        "recovery_ms": round(dedup_ms, 2),
        "lost": 0,
        "duplicates": 0,
        "detail": "Khử trùng 6/6 bản sao theo (symbol, trade_id); giữ nguyên trade_count=3 và volume=1.500000 BTC (0 sai lệch OHLCV).",
    })

    # 4. Late-Arriving Trades around 5-second Flink Watermark Boundary
    wm_stream = [
        {"trade_id": "1", "trade_time": "2026-12-22T01:00:10.000000Z"},  # wm=05
        {"trade_id": "2", "trade_time": "2026-12-22T01:00:12.000000Z"},  # wm=07
        {"trade_id": "3", "trade_time": "2026-12-22T01:00:09.000000Z"},  # late by 3s (within 5s wm=07) -> ACCEPTED
        {"trade_id": "4", "trade_time": "2026-12-22T01:00:04.000000Z"},  # late by 8s (behind wm=07) -> DROPPED
        {"trade_id": "5", "trade_time": "2026-12-22T01:00:06.999000Z"},  # late by 5.001s (just behind wm=07) -> DROPPED
    ]
    t0 = time.perf_counter()
    acc, dropped = simulate_watermark_filter(wm_stream, watermark_delay_s=5)
    wm_ms = (time.perf_counter() - t0) * 1000.0
    assert [e["trade_id"] for e in acc] == ["1", "2", "3"]
    assert [e["trade_id"] for e in dropped] == ["4", "5"]
    scenarios.append({
        "id": "FT4",
        "scenario": "Giao dịch đến muộn quanh ngưỡng Watermark 5 giây",
        "passed": True,
        "recovery_ms": round(wm_ms, 2),
        "lost": 0,
        "duplicates": 0,
        "detail": "Giao dịch trễ 3s được chấp nhận; 2 giao dịch trễ > 5s (5,001s và 8s) bị loại đúng quy tắc watermark `INTERVAL '5' SECOND`.",
    })

    # 5. Duplicate RSS across feeds & repeated poll cycles
    with tempfile.TemporaryDirectory() as tmp:
        orig_out, orig_feeds, orig_fetch = news_collect.OUT, news_collect.FEEDS, news_collect.fetch
        try:
            xml = (ROOT / "fixtures" / "rss_sample.xml").read_bytes()
            news_collect.OUT = Path(tmp) / "news_raw.jsonl"
            news_collect.FEEDS = [("coindesk", "u1", None), ("coindesk", "u2", "SOL")]
            news_collect.fetch = lambda u: xml
            seen = set()
            t0 = time.perf_counter()
            news_collect.poll_once(seen)
            news_collect.poll_once(seen)  # repeated poll must add 0
            rss_ms = (time.perf_counter() - t0) * 1000.0
            lines = [json.loads(l) for l in news_collect.OUT.read_text(encoding="utf-8").splitlines()]
            assert len(lines) == 3 and len({r["news_key"] for r in lines}) == 3
            scenarios.append({
                "id": "FT5",
                "scenario": "Tin RSS trùng lặp qua nhiều feed & nhiều lượt quét liên tiếp",
                "passed": True,
                "recovery_ms": round(rss_ms, 2),
                "lost": 0,
                "duplicates": 0,
                "detail": "Lượt 1 gộp coin từ 2 feed thành 3 bản ghi duy nhất; lượt 2 thêm 0 bản ghi trùng.",
            })
        finally:
            news_collect.OUT, news_collect.FEEDS, news_collect.fetch = orig_out, orig_feeds, orig_fetch

    # 6. SQLite Writer Restart + Duplicate & Stale updated_at Replay
    with tempfile.TemporaryDirectory() as tmp:
        dbp = Path(tmp) / "ft.db"
        news_v1 = json.loads((ROOT / "fixtures" / "news_scored.jsonl").read_text(encoding="utf-8").splitlines()[0])
        news_v2 = dict(news_v1, headline="Updated headline v2", updated_at="2026-12-15T17:10:00.000000Z")
        t0 = time.perf_counter()
        c1 = writer.open_db(dbp)
        writer.upsert_news(c1, news_v2)
        c1.close()  # simulate restart
        c2 = writer.open_db(dbp)
        writer.upsert_news(c2, news_v2)  # duplicate replay
        stale_res = writer.upsert_news(c2, news_v1)  # stale replay (older updated_at)
        cnt_news = c2.execute("SELECT COUNT(*) FROM news").fetchone()[0]
        cnt_syms = c2.execute("SELECT COUNT(*) FROM news_symbols").fetchone()[0]
        stored_hl = c2.execute("SELECT headline FROM news WHERE news_key=?", (news_v1["news_key"],)).fetchone()[0]
        c2.close()
        sql_ms = (time.perf_counter() - t0) * 1000.0
        assert stale_res is False and cnt_news == 1 and cnt_syms == 2 and stored_hl == "Updated headline v2"
        scenarios.append({
            "id": "FT6",
            "scenario": "Khởi động lại SQLite Writer + phát lại bản trùng & bản cũ (`updated_at` cũ hơn)",
            "passed": True,
            "recovery_ms": round(sql_ms, 2),
            "lost": 0,
            "duplicates": 0,
            "detail": "Giữ đúng 1 bản ghi tin & 2 liên kết coin sau khởi động lại; bản cũ bị từ chối ghi đè.",
        })

    payload = {
        "generated_at_utc": ts,
        "total_scenarios": len(scenarios),
        "passed_scenarios": sum(1 for s in scenarios if s["passed"]),
        "scenarios": scenarios,
    }
    (EVIDENCE / "bigdata_fault_tolerance.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    md = [
        "# Kết quả kiểm thử khả năng chịu lỗi & phục hồi hệ thống (Mục 4)",
        "",
        f"- **Thời điểm chạy**: `{ts}` (chạy trên môi trường cô lập, không ảnh hưởng dữ liệu thật).",
        f"- **Kết quả tổng thể**: **`{payload['passed_scenarios']}/{payload['total_scenarios']}` kịch bản ĐẠT (PASS)**.",
        "",
        "| Mã | Kịch bản chịu lỗi | Thời gian xử lý/phục hồi | Mất / Trùng | Kết quả | Chi tiết kiểm chứng |",
        "| :--- | :--- | ---: | :---: | :---: | :--- |",
    ]
    for s in scenarios:
        md.append(
            f"| `{s['id']}` | {s['scenario']} | `{s['recovery_ms']} ms` | `{s['lost']} / {s['duplicates']}` | **PASS** | {s['detail']} |"
        )
    (EVIDENCE / "bigdata_fault_tolerance.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Fault tolerance suite: {payload['passed_scenarios']}/{payload['total_scenarios']} PASS -> {EVIDENCE / 'bigdata_fault_tolerance.md'}")
    return payload


if __name__ == "__main__":
    run_fault_tolerance_suite()
