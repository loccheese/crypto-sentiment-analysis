"""Offline check of the shipper with a fake Redpanda. Run: python tests/test_shipper.py"""
import json
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src" / "shipper"))
import ship


class FakeProducer:
    def __init__(self, fail=False):
        self.fail, self.sent, self.pending = fail, [], []
    def produce(self, topic, key, value, on_delivery):
        self.pending.append((topic, key.decode(), json.loads(value), on_delivery))
    def poll(self, timeout):
        pass
    def flush(self, timeout):
        for topic, key, rec, cb in self.pending:
            cb("broker down" if self.fail else None, None)
            if not self.fail:
                self.sent.append((topic, key))
        self.pending = []
        return 0
    def purge(self):
        self.pending = []


def news(k):
    return json.dumps({"news_key": k}) + "\n"


with tempfile.TemporaryDirectory() as tmp:
    ship.DATA = Path(tmp)
    ship.STATE = ship.DATA / "offsets.json"
    news_file, trades_file = ship.DATA / "news_raw.jsonl", ship.DATA / "trades_raw.jsonl"
    news_file.write_text(news("a") + '{"news_ke\n' + news("b") + '{"news_key": "c"', encoding="utf-8")
    trades_file.write_text(json.dumps({"symbol": "BTC", "trade_id": "1"}) + "\n", encoding="utf-8")

    p = FakeProducer()
    assert ship.ship_once(p, ship.load_state()) == 3
    assert p.sent == [("news_raw", "a"), ("news_raw", "b"), ("trades_raw", "BTC")]  # crash line skipped, "c" not finished
    print("PASS ship complete lines, skip broken and unfinished ones")

    with news_file.open("a", encoding="utf-8") as f:
        f.write("}\n" + news("d"))  # "c" gets finished, "d" arrives
    p = FakeProducer()
    ship.ship_once(p, ship.load_state())  # fresh state from disk = a restarted shipper
    assert p.sent == [("news_raw", "c"), ("news_raw", "d")]
    print("PASS resume after restart without resending")

    with news_file.open("a", encoding="utf-8") as f:
        f.write(news("e"))
    state = ship.load_state()
    try:
        ship.ship_once(FakeProducer(fail=True), state)
        raise AssertionError("a failed delivery must raise")
    except ConnectionError:
        pass
    p = FakeProducer()
    ship.ship_once(p, ship.load_state())
    assert p.sent == [("news_raw", "e")]
    print("PASS failed delivery is retried, not skipped")

    news_file.write_text(news("x"), encoding="utf-8")  # file replaced by a shorter one
    p = FakeProducer()
    ship.ship_once(p, ship.load_state())
    assert p.sent == [("news_raw", "x")]
    print("PASS shorter file is sent again from the start")
