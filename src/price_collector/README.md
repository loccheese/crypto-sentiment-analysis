# price_collector

Kraken WebSocket v2, kênh `trade` → `data/trades_raw.jsonl` (sau này → topic Redpanda `trades_raw`, key = `symbol`).

Cặp: `BTC/USD, ETH/USD, SOL/USD, XRP/USD, HYPE/USD`. Không cần API key.

## Chạy

```
python src/price_collector/collect.py               # chạy liên tục, Ctrl+C để dừng
python src/price_collector/collect.py --seconds 60  # chạy 60 giây để thử
python tests/test_price_collector.py                # kiểm thử offline
```

Mỗi 30 giây in số giao dịch nhận được của từng coin.

## Cách làm
- Mỗi giao dịch thành một bản ghi theo `contracts/trades_raw.schema.json`; giá và khối lượng giữ nguyên chữ số Kraken gửi (không qua float).
- Mất kết nối thì tự nối lại (chờ 1, 2, 4… tối đa 60 giây).
- Gửi `ping` mỗi 30 giây để Kraken không đóng kết nối khi coin ít giao dịch.
- Không lấy snapshot 50 giao dịch cũ khi kết nối, nên nối lại không sinh bản ghi trùng.

## TODO
- [ ] Gửi vào topic `trades_raw` khi Redpanda chạy
- [ ] Giao dịch trong lúc mất kết nối bị thiếu; cần thì bù bằng Kraken REST `Trades` (tham số `since`)
