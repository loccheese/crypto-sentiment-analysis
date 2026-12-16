"""Validate handoff examples and the reference first-minute result."""
from pathlib import Path
from decimal import Decimal
import sqlite3
import json
from jsonschema import Draft202012Validator, FormatChecker

root = Path(__file__).resolve().parent.parent
records = {}
for path in sorted((root / 'contracts').glob('*.schema.json')):
    topic = path.name.split('.')[0]
    schema = json.loads(path.read_text())
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    records[topic] = [json.loads(line) for line in (root / 'fixtures' / (topic + '.jsonl')).read_text().splitlines()]
    for row in records[topic]:
        validator.validate(row)
    print('PASS schema', topic)
expected = records['candles_1m'][0]
start = expected['minute_start_utc'][:16]
unique = {row['trade_id']: row for row in records['trades_raw'] if row['trade_time'].startswith(start)}
ordered = sorted(unique.values(), key=lambda r: (r['trade_time'], int(r['trade_id'])))
prices = [Decimal(row['price']) for row in ordered]
actual = [prices[0], max(prices), min(prices), prices[-1], sum(Decimal(r['quantity']) for r in ordered)]
assert actual == [Decimal(expected[k]) for k in ('open','high','low','close','volume')]
assert len(ordered) == expected['trade_count']
print('PASS first-minute reference calculation')
db = sqlite3.connect(':memory:')
db.executescript((root / 'sql/init.sql').read_text())
for _ in range(2):
    c = {k:v for k,v in expected.items() if k != 'schema_version'}
    db.execute('INSERT OR REPLACE INTO candles ('+','.join(c)+') VALUES ('+','.join('?' for _ in c)+')', tuple(c.values()))
    for row in records['news_scored']:
        assert abs(sum(row[k] for k in ('p_positive','p_neutral','p_negative'))-1)<1e-5
        data = {k:v for k,v in row.items() if k not in ('symbols','schema_version')}
        db.execute('INSERT OR REPLACE INTO news ('+','.join(data)+') VALUES ('+','.join('?' for _ in data)+')',tuple(data.values()))
        db.executemany('INSERT INTO news_symbols VALUES (?,?)', [(row['news_key'],s) for s in row['symbols']])
assert [db.execute('SELECT count(*) FROM '+table).fetchone()[0] for table in ('candles','news','news_symbols')] == [1,1,2]
print('PASS SQLite DDL and fixture replay')
