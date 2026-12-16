"""Offline check of price_collector parsing. Run: python tests/test_price_collector.py"""
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src" / "price_collector"))
import collect
from collect import VALIDATOR, parse_message

received = "2026-12-16T16:00:00.000000Z"
update = ('{"channel":"trade","type":"update","data":['
          '{"symbol":"BTC/USD","side":"buy","price":97000.1,"qty":0.00012345,"ord_type":"market","trade_id":123,"timestamp":"2026-12-16T15:59:59.708706Z"},'
          '{"symbol":"HYPE/USD","side":"sell","price":25,"qty":1e-05,"ord_type":"limit","trade_id":7,"timestamp":"2026-12-16T15:59:59.7Z"}]}')
recs = parse_message(update, received)
assert [r["symbol"] for r in recs] == ["BTC", "HYPE"]
assert recs[0]["price"] == "97000.1" and recs[0]["quantity"] == "0.00012345"  # exact, no float rounding
assert recs[1]["price"] == "25" and recs[1]["quantity"] == "0.00001"           # int and 1e-05 normalised
assert recs[0]["trade_id"] == "123"
assert recs[1]["trade_time"] == "2026-12-16T15:59:59.700000Z"                 # padded to 6 digits
for r in recs:
    VALIDATOR.validate(r)
print("PASS trade parsing")

for other in ('{"channel":"heartbeat"}',
              '{"channel":"status","type":"update","data":[{"system":"online"}]}',
              '{"method":"subscribe","result":{"channel":"trade","symbol":"BTC/USD"},"success":true}',
              '{"method":"pong","time_in":"2026-12-16T16:00:00.000000Z"}'):
    assert parse_message(other, received) == []
print("PASS non-trade messages ignored")

with tempfile.TemporaryDirectory() as tmp:
    collect.OUT = Path(tmp) / "trades_raw.jsonl"
    collect.OUT.write_text('{"trade_id": "1"}\n{"trade_', encoding="utf-8")
    collect.end_partial_line()
    collect.end_partial_line()  # second call must not add another blank line
    assert collect.OUT.read_text(encoding="utf-8") == '{"trade_id": "1"}\n{"trade_\n'
print("PASS recovery after crash")

# whole loop against a fake Kraken on localhost: subscribe, receive trades, write them
import asyncio, json
import websockets

async def fake_kraken(ws):
    sub = json.loads(await ws.recv())
    assert sub["params"] == {"channel": "trade", "symbol": collect.PAIRS, "snapshot": False}
    await ws.send('{"channel":"heartbeat"}')
    await ws.send(update)
    await asyncio.sleep(10)

async def run_against_fake():
    async with websockets.serve(fake_kraken, "127.0.0.1", 0) as server:
        collect.URL = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        await collect.stream(seconds=2)

with tempfile.TemporaryDirectory() as tmp:
    collect.OUT = Path(tmp) / "trades_raw.jsonl"
    asyncio.run(run_against_fake())
    rows = [json.loads(l) for l in collect.OUT.read_text(encoding="utf-8").splitlines()]
assert [(r["symbol"], r["trade_id"]) for r in rows] == [("BTC", "123"), ("HYPE", "7")]
print("PASS stream to file")
