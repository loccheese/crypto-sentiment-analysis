# price_collector

Kraken WebSocket v2, kênh `trade` → topic Redpanda `trades_raw`.

- Vào: `BTC/USD, ETH/USD, SOL/USD, XRP/USD, HYPE/USD`
- Ra: mỗi giao dịch một bản ghi đúng `contracts/trades_raw.schema.json`
- Key của message: `symbol` (để cùng coin vào cùng partition)

## TODO
- [ ] Nhận trade đủ 5 coin, chạy liên tục ≥ 30 phút
- [ ] Mất kết nối thì tự nối lại, có log
- [ ] Mọi bản ghi qua được schema trước khi gửi
- [ ] Mã coin chuẩn hóa ở đây (Kraken REST dùng `XBT` cho BTC)
- [ ] Thời gian dạng `YYYY-MM-DDTHH:MM:SS.ffffffZ`
