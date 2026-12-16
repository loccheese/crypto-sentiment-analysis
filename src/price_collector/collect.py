"""Stream Kraken trades for the 5 coins and append them to data/trades_raw.jsonl (contract: trades_raw).

Run from the repo root:  python src/price_collector/collect.py               (runs until Ctrl+C)
                         python src/price_collector/collect.py --seconds 60  (stop after 60 s, for testing)
"""
import asyncio, json, sys, time
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import websockets
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "trades_raw.jsonl"
URL = "wss://ws.kraken.com/v2"
PAIRS = ["BTC/USD", "ETH/USD", "SOL/USD", "XRP/USD", "HYPE/USD"]
PING_SECONDS = 30  # Kraken closes a connection after about a minute without client messages
VALIDATOR = Draft202012Validator(json.loads((ROOT / "contracts" / "trades_raw.schema.json").read_text(encoding="utf-8")),
                                 format_checker=FormatChecker())


def utc(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def now():
    return utc(datetime.now(timezone.utc))


def decimal_str(value):
    return format(Decimal(str(value)), "f")  # "1e-05" -> "0.00001", never float-rounded


def parse_message(text, received_at):
    """One Kraken v2 message -> trades_raw records; anything that is not a trade gives []."""
    msg = json.loads(text, parse_float=str)  # keep prices exactly as Kraken sent them
    if msg.get("channel") != "trade" or msg.get("type") not in ("update", "snapshot"):
        return []
    return [{
        "schema_version": 1, "source": "kraken", "symbol": t["symbol"].split("/")[0], "quote": "USD",
        "trade_id": str(t["trade_id"]), "price": decimal_str(t["price"]), "quantity": decimal_str(t["qty"]),
        "trade_time": utc(datetime.fromisoformat(t["timestamp"].replace("Z", "+00:00"))),
        "received_at": received_at,
    } for t in msg["data"]]


def end_partial_line():
    """After a crash mid-write, start new records on a fresh line."""
    if OUT.exists() and OUT.stat().st_size:
        with OUT.open("rb") as f:
            f.seek(-1, 2)
            if f.read(1) != b"\n":
                with OUT.open("a", encoding="utf-8") as out:
                    out.write("\n")


async def stream(seconds=None):
    deadline = time.monotonic() + seconds if seconds else None
    running = lambda: deadline is None or time.monotonic() < deadline
    counts, delay = Counter(), 1
    OUT.parent.mkdir(exist_ok=True)
    end_partial_line()
    while running():
        try:
            async with websockets.connect(URL) as ws:
                await ws.send(json.dumps({"method": "subscribe",
                                          "params": {"channel": "trade", "symbol": PAIRS, "snapshot": False}}))
                print(f"[{now()}] connected, subscribing {', '.join(PAIRS)}")
                delay, last_ping = 1, time.monotonic()
                with OUT.open("a", encoding="utf-8") as out:
                    while running():
                        try:
                            text = await asyncio.wait_for(ws.recv(), timeout=5)
                        except asyncio.TimeoutError:
                            text = None
                        if text:
                            if '"error"' in text:  # e.g. a pair Kraken does not know
                                print(f"[{now()}] kraken: {text}", file=sys.stderr)
                            try:
                                records = parse_message(text, now())
                            except (ValueError, KeyError, TypeError) as exc:
                                print(f"[{now()}] unreadable message skipped: {exc}: {text[:200]}", file=sys.stderr)
                                records = []
                            for rec in records:
                                errors = list(VALIDATOR.iter_errors(rec))
                                if errors:
                                    print(f"[{now()}] invalid trade skipped: {errors[0].message}", file=sys.stderr)
                                    continue
                                out.write(json.dumps(rec) + "\n")
                                counts[rec["symbol"]] += 1
                            out.flush()
                        if time.monotonic() - last_ping >= PING_SECONDS:
                            await ws.send(json.dumps({"method": "ping"}))
                            last_ping = time.monotonic()
                            summary = ", ".join(f"{p.split('/')[0]} {counts[p.split('/')[0]]}" for p in PAIRS)
                            print(f"[{now()}] trades in last {PING_SECONDS}s: {summary}")
                            counts.clear()
        except (OSError, asyncio.TimeoutError, websockets.WebSocketException) as exc:
            # shortcut: trades during the outage are lost; fill gaps later from Kraken REST Trades (since=) if needed
            print(f"[{now()}] connection lost ({type(exc).__name__}: {exc}), retrying in {delay}s", file=sys.stderr)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)


if __name__ == "__main__":
    secs = int(sys.argv[sys.argv.index("--seconds") + 1]) if "--seconds" in sys.argv else None
    try:
        asyncio.run(stream(secs))
    except KeyboardInterrupt:
        print("stopped")
