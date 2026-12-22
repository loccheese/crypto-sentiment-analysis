# Kiểm thử tải Big Data TÍCH HỢP THỰC TẾ (Producer → Redpanda → Apache Flink 1.20 → SQLite WAL)

- **Thời điểm thực nghiệm**: `2026-12-22 04:23:22 UTC`
- **Môi trường thực**: Docker Desktop (`redpanda-0` + Apache Flink `1.20.6`, `1` TaskManager, `2` slots) trên máy `16` luồng CPU, `7.25 GB` RAM.
- **Cô lập dữ liệu**: Sử dụng topic riêng (`bench_trades_*`, `bench_c1s_*`) và SQLite WAL tạm, tự động hủy job & xóa topic sau khi đo xong; không trộn vào `data/app.db`.
- **Phân biệt rõ**: Đây là số đo **tích hợp thực tế qua Redpanda + Flink**, tách biệt hoàn toàn với benchmark cục bộ Python/SQLite trước đó (`bigdata_benchmark_results.json`).

| Mức tải mục tiêu | Input TB (tx/s) | Output Flink TB (tx/s) | E2E P50 (ms) | E2E P95 (ms) | E2E P99 (ms) | Thời gian xả tồn đọng (s) | Lag sau xả | CPU / RAM máy | Mất / Trùng / Lệch OHLCV |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| `10 tx/s` (3 lượt) | 10.0 | **8.4** | 877.8 | 1850.0 | 1850.0 | 0.381s | 21 | 53.6% / 6630 MB | `0 / 0 / 0` |
| `100 tx/s` (3 lượt) | 99.7 | **90.0** | 279.7 | 1256.6 | 1256.6 | 0.216s | 244 | 39.7% / 6630 MB | `0 / 0 / 0` |
| `500 tx/s` (3 lượt) | 497.5 | **444.1** | 271.5 | 1256.0 | 1256.0 | 0.242s | 1232 | 33.9% / 6670 MB | `0 / 0 / 0` |
| `1,000 tx/s` (3 lượt) | 987.1 | **826.7** | 444.4 | 1427.9 | 1427.9 | 0.399s | 2842 | 36.9% / 6730 MB | `0 / 0 / 0` |
| `3,000 tx/s` (3 lượt) | 2,944.6 | **2,506.9** | 414.1 | 1398.3 | 1398.3 | 0.358s | 9062 | 50.3% / 6816 MB | `0 / 0 / 0` |
