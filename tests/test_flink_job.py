"""Run src/flink_job/candles.sql on local files instead of Redpanda and compare with a Python reference.

Needs PyFlink 1.20 and Java (python -m pip install "apache-flink==1.20.*", Python 3.9-3.11); skips otherwise.
Run: python tests/test_flink_job.py
"""
import json, re, sys, tempfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

try:
    from pyflink.table import EnvironmentSettings, TableEnvironment
except ImportError:
    print("SKIP flink job test (PyFlink not installed)")
    sys.exit(0)

root = Path(__file__).resolve().parent.parent
sql = (root / "src" / "flink_job" / "candles.sql").read_text(encoding="utf-8")


def trade(symbol, trade_id, price, qty, t):
    return {"schema_version": 1, "source": "kraken", "symbol": symbol, "quote": "USD", "trade_id": str(trade_id),
            "price": price, "quantity": qty, "trade_time": t, "received_at": t}


fixture = [json.loads(l) for l in (root / "fixtures" / "trades_raw.jsonl").read_text(encoding="utf-8").splitlines()]
rows = fixture[:1] + [                                                    # in arrival order, as Kraken sends them
    fixture[0],                                                           # duplicate sent twice by the shipper
    trade("HYPE", 9, "25.10", "1.5", "2026-12-15T17:00:30.000000Z"),
    trade("HYPE", 8, "25.00", "0.25", "2026-12-15T17:00:30.000000Z"),     # same time: lower id opens
] + fixture[1:] + [                                                       # fixture: 17:00:47, 17:00:45 (2 s late), dup, 17:01:08
    trade("HYPE", 12, "26", "0.00001", "2026-12-15T17:01:05.000000Z"),
    trade("BTC", 50, "101.5", "2", "2026-12-15T17:03:00.000000Z"),         # pushes the watermark past 17:02
]


def reference(trades, seconds):
    """Same rule as tests/verify_contracts.py: unique by (symbol, trade_id), ordered by (trade_time, trade_id)."""
    unique = {(r["symbol"], r["trade_id"]): r for r in trades}
    buckets = defaultdict(list)
    for r in unique.values():
        t = r["trade_time"]
        second_of_hour = int(t[14:16]) * 60 + int(t[17:19])
        start = second_of_hour // seconds * seconds
        buckets[(r["symbol"], f"{t[:14]}{start // 60:02d}:{start % 60:02d}.000000Z")].append(r)
    out = {}
    for key, rs in buckets.items():
        rs.sort(key=lambda r: (r["trade_time"], int(r["trade_id"])))
        prices = [Decimal(r["price"]) for r in rs]
        out[key] = {"open": rs[0]["price"], "close": rs[-1]["price"], "high": max(prices), "low": min(prices),
                    "volume": sum(Decimal(r["quantity"]) for r in rs), "trade_count": len(rs)}
    return out


SIZES = {"candles_1s": (1, "window_start_utc"), "candles_5s": (5, "window_start_utc"), "candles_1m": (60, "minute_start_utc")}

with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "in"
    src.mkdir()
    (src / "trades.json").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    def files(path):  # swap a table's Kafka options for a local folder, keep everything else
        return lambda m: m.group(1) + f"'connector' = 'filesystem', 'path' = '{path.as_posix()}', 'format' = 'json'" + m.group(2)
    job = re.sub(r"(CREATE TABLE trades_raw .*?\) WITH \().*?(\);)", files(src), sql, count=1, flags=re.S)
    for table in SIZES:
        job = re.sub(rf"(CREATE TABLE {table} .*?\) WITH \().*?(\);)", files(Path(tmp) / table), job, count=1, flags=re.S)
    job = re.sub(r"--[^\n]*", "", job)
    setup, inserts = job.split("EXECUTE STATEMENT SET", 1)
    env = TableEnvironment.create(EnvironmentSettings.in_streaming_mode())
    env.get_config().set("parallelism.default", "1")
    for stmt in (s.strip() for s in setup.split(";") if s.strip()):
        setting = re.fullmatch(r"SET '([^']+)' = '([^']*)'", stmt)
        if setting:  # sql-client syntax; the Table API takes it as config instead
            env.get_config().set(*setting.groups())
        else:
            env.execute_sql(stmt)
    statement_set = env.create_statement_set()
    for stmt in re.findall(r"INSERT INTO .*?;", inserts, flags=re.S):
        statement_set.add_insert_sql(stmt.rstrip(";"))
    statement_set.execute().wait()
    got = {table: [json.loads(l) for f in (Path(tmp) / table).rglob("*") if f.is_file() and not f.name.startswith(".")
                   for l in f.read_text(encoding="utf-8").splitlines()] for table in SIZES}

from jsonschema import Draft202012Validator, FormatChecker
for table, (seconds, start_field) in SIZES.items():
    expected = reference(rows, seconds)
    assert len(got[table]) == len(expected), (table, len(got[table]), len(expected))
    schema = json.loads((root / "contracts" / f"{table}.schema.json").read_text(encoding="utf-8"))
    for c in got[table]:
        e = expected[(c["symbol"], c[start_field])]
        assert c["open"] == e["open"] and c["close"] == e["close"], (table, c, e)
        assert [Decimal(c[k]) for k in ("high", "low", "volume")] == [e["high"], e["low"], e["volume"]], (table, c, e)
        assert c["trade_count"] == e["trade_count"], (table, c, e)
        assert not re.search(r"\.\d*0$", c["high"] + " " + c["low"] + " " + c["volume"]), c   # no trailing zeros
        Draft202012Validator(schema, format_checker=FormatChecker()).validate(c)
    print(f"PASS {table}: {len(got[table])} candles match the reference and the contract")
