# flink_job

`trades_raw` → nến 1 phút → `candles_1m`. Flink 1.20, connector Kafka `3.4.0-1.20`.

- Event time = `trade_time`, có watermark
- Tumbling window 1 phút, nhóm theo `symbol`
- open/close = trade đầu/cuối theo `(trade_time, trade_id)`; high/low; volume = tổng `quantity`; `trade_count`
- Phép tính tham chiếu: `tests/verify_contracts.py`

## TODO
- [ ] **Loại trùng theo `(symbol, trade_id)`**, không chỉ `trade_id` (mã của Kraken chỉ duy nhất trong một cặp)
- [ ] Phút không có giao dịch thì không sinh nến (schema yêu cầu `trade_count ≥ 1`)
- [ ] Giá/khối lượng tính bằng số thập phân, không dùng float
- [ ] Với `fixtures/trades_raw.jsonl` ra đúng `fixtures/candles_1m.jsonl`
