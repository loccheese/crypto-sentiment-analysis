-- Flink SQL job: trades_raw -> OHLCV candles of 1 s, 5 s and 1 min -> candles_1s, candles_5s, candles_1m.
-- Submit (Redpanda + Flink running), once:
--   docker compose -f infra/docker-compose.yml exec jobmanager ./bin/sql-client.sh -f /opt/flink/jobs/candles.sql
-- Open/close follow tests/verify_contracts.py: first/last trade by (trade_time, trade_id).

SET 'table.local-time-zone' = 'UTC';
SET 'pipeline.name' = 'candles';
SET 'execution.checkpointing.interval' = '30s';

CREATE TABLE trades_raw (
  symbol STRING,
  trade_id STRING,
  price STRING,
  quantity STRING,
  trade_time STRING,
  ts AS TO_TIMESTAMP(SUBSTRING(REPLACE(trade_time, 'T', ' ') FROM 1 FOR 23), 'yyyy-MM-dd HH:mm:ss.SSS'),
  -- shortcut: a trade arriving more than 5 s behind newer ones is dropped; raise this if candles miss trades
  WATERMARK FOR ts AS ts - INTERVAL '5' SECOND
) WITH (
  'connector' = 'kafka',
  'topic' = 'trades_raw',
  'properties.bootstrap.servers' = 'redpanda-0:9092',
  -- name kept from the first 1-minute-only job, so this job resumes where that one stopped
  'properties.group.id' = 'flink-candles-1m',
  'scan.startup.mode' = 'group-offsets',
  'properties.auto.offset.reset' = 'earliest',
  'format' = 'json',
  'json.ignore-parse-errors' = 'true'
);

CREATE TABLE candles_1m (
  schema_version INT,
  symbol STRING,
  minute_start_utc STRING,
  `open` STRING,
  high STRING,
  low STRING,
  `close` STRING,
  volume STRING,
  trade_count BIGINT
) WITH (
  'connector' = 'kafka',
  'topic' = 'candles_1m',
  'properties.bootstrap.servers' = 'redpanda-0:9092',
  'key.format' = 'raw',
  'key.fields' = 'symbol',
  'value.format' = 'json',
  'sink.delivery-guarantee' = 'at-least-once'
);

CREATE TABLE candles_1s (
  schema_version INT,
  symbol STRING,
  window_start_utc STRING,
  `open` STRING,
  high STRING,
  low STRING,
  `close` STRING,
  volume STRING,
  trade_count BIGINT
) WITH (
  'connector' = 'kafka',
  'topic' = 'candles_1s',
  'properties.bootstrap.servers' = 'redpanda-0:9092',
  'key.format' = 'raw',
  'key.fields' = 'symbol',
  'value.format' = 'json',
  'sink.delivery-guarantee' = 'at-least-once'
);

CREATE TABLE candles_5s (
  schema_version INT,
  symbol STRING,
  window_start_utc STRING,
  `open` STRING,
  high STRING,
  low STRING,
  `close` STRING,
  volume STRING,
  trade_count BIGINT
) WITH (
  'connector' = 'kafka',
  'topic' = 'candles_5s',
  'properties.bootstrap.servers' = 'redpanda-0:9092',
  'key.format' = 'raw',
  'key.fields' = 'symbol',
  'value.format' = 'json',
  'sink.delivery-guarantee' = 'at-least-once'
);

-- Step 1: one row per (symbol, trade_id) per second. A trade sent twice has the same trade_time,
-- so both copies land in the same second and collapse here. The candles below build on this.
CREATE TEMPORARY VIEW trades_unique AS
SELECT symbol, trade_id, window_time AS rowtime,
       MIN(trade_time) AS trade_time, MIN(price) AS price, MIN(quantity) AS quantity
FROM TABLE(TUMBLE(TABLE trades_raw, DESCRIPTOR(ts), INTERVAL '1' SECOND))
GROUP BY symbol, trade_id, window_start, window_end, window_time;

-- Step 2: candles, one INSERT per size, run as one job that reads trades_raw once.
-- trade_time is fixed-width ISO text, so the smallest "time|id|price" string is the first trade and the
-- largest is the last, whatever order the rows arrive in.
-- DECIMAL(38, 18) prints 18 decimals; trimming zeros then the dot turns 103.000... into 103.
EXECUTE STATEMENT SET
BEGIN
INSERT INTO candles_1s
SELECT
  1,
  symbol,
  DATE_FORMAT(window_start, 'yyyy-MM-dd''T''HH:mm:ss') || '.000000Z',
  SPLIT_INDEX(MIN(CONCAT(trade_time, LPAD(trade_id, 20, '0'), '|', price)), '|', 1),
  TRIM(TRAILING '.' FROM TRIM(TRAILING '0' FROM CAST(MAX(CAST(price AS DECIMAL(38, 18))) AS STRING))),
  TRIM(TRAILING '.' FROM TRIM(TRAILING '0' FROM CAST(MIN(CAST(price AS DECIMAL(38, 18))) AS STRING))),
  SPLIT_INDEX(MAX(CONCAT(trade_time, LPAD(trade_id, 20, '0'), '|', price)), '|', 1),
  TRIM(TRAILING '.' FROM TRIM(TRAILING '0' FROM CAST(SUM(CAST(quantity AS DECIMAL(38, 18))) AS STRING))),
  COUNT(*)
FROM TABLE(TUMBLE(TABLE trades_unique, DESCRIPTOR(rowtime), INTERVAL '1' SECOND))
GROUP BY symbol, window_start, window_end;

INSERT INTO candles_5s
SELECT
  1,
  symbol,
  DATE_FORMAT(window_start, 'yyyy-MM-dd''T''HH:mm:ss') || '.000000Z',
  SPLIT_INDEX(MIN(CONCAT(trade_time, LPAD(trade_id, 20, '0'), '|', price)), '|', 1),
  TRIM(TRAILING '.' FROM TRIM(TRAILING '0' FROM CAST(MAX(CAST(price AS DECIMAL(38, 18))) AS STRING))),
  TRIM(TRAILING '.' FROM TRIM(TRAILING '0' FROM CAST(MIN(CAST(price AS DECIMAL(38, 18))) AS STRING))),
  SPLIT_INDEX(MAX(CONCAT(trade_time, LPAD(trade_id, 20, '0'), '|', price)), '|', 1),
  TRIM(TRAILING '.' FROM TRIM(TRAILING '0' FROM CAST(SUM(CAST(quantity AS DECIMAL(38, 18))) AS STRING))),
  COUNT(*)
FROM TABLE(TUMBLE(TABLE trades_unique, DESCRIPTOR(rowtime), INTERVAL '5' SECOND))
GROUP BY symbol, window_start, window_end;

INSERT INTO candles_1m
SELECT
  1,
  symbol,
  DATE_FORMAT(window_start, 'yyyy-MM-dd''T''HH:mm:ss') || '.000000Z',
  SPLIT_INDEX(MIN(CONCAT(trade_time, LPAD(trade_id, 20, '0'), '|', price)), '|', 1),
  TRIM(TRAILING '.' FROM TRIM(TRAILING '0' FROM CAST(MAX(CAST(price AS DECIMAL(38, 18))) AS STRING))),
  TRIM(TRAILING '.' FROM TRIM(TRAILING '0' FROM CAST(MIN(CAST(price AS DECIMAL(38, 18))) AS STRING))),
  SPLIT_INDEX(MAX(CONCAT(trade_time, LPAD(trade_id, 20, '0'), '|', price)), '|', 1),
  TRIM(TRAILING '.' FROM TRIM(TRAILING '0' FROM CAST(SUM(CAST(quantity AS DECIMAL(38, 18))) AS STRING))),
  COUNT(*)
FROM TABLE(TUMBLE(TABLE trades_unique, DESCRIPTOR(rowtime), INTERVAL '1' MINUTE))
GROUP BY symbol, window_start, window_end;
END;
