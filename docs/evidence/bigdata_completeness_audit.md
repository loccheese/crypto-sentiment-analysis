# Kiểm toán Tính đầy đủ Thực nghiệm Big Data & Chống nhiễm dữ liệu giả lập (Mục 4)

- **Thời điểm kiểm toán**: `2026-12-22 05:56:28 UTC`
- **Số mức tải & lượt đo Docker thực**: `5` mức (`10..3.000 tx/s`) × 3 lượt = `15` lượt (`0` mất lệnh, `0` trùng, `0` sai lệch OHLCV; Output Flink cực đại `2,506.9 tx/s`).
- **Phục hồi trực tiếp trên Container Docker**: `5/5 PASS`.
- **Phân rã độ trễ 6 chặng**: `6/6` chặng đã có số đo live.

## 1. Tài nguyên CPU & RAM chi tiết từng Container Docker (đo qua `docker stats` trên 15 lượt tải)

| Container Docker | Số mẫu đo | CPU TB (%) | CPU Max (%) | RAM TB (MB) | RAM Max (MB) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `crypto-sentiment-jobmanager-1` | 15 | 1.96% | 3.03% | 610.8 MB | 611.5 MB |
| `crypto-sentiment-taskmanager-1` | 15 | 5.84% | 49.17% | 765.3 MB | 794.4 MB |
| `redpanda-0` | 15 | 1.21% | 6.54% | 500.9 MB | 506.9 MB |

## 2. Xác minh toàn vẹn & tuyệt đối không trộn dữ liệu giả lập vào dữ liệu thật
- **Quét toàn bộ `data/trades_raw.jsonl` (`27,478` dòng)**: số bản ghi giả lập bị lẫn = **`0`** (`PASS`).
- **Toàn vẹn SQLite `data/app.db`**: `PRAGMA integrity_check = 'ok'`, số nến giá `<= 0` = `0`, số tin tổng xác suất `!= 1` = `0`.
- **Danh sách topic đang tồn tại trên `redpanda-0`**: `['candles_1m', 'candles_1s', 'candles_5s', 'news_raw', 'news_scored', 'trades_raw']` → topic `bench_*` tồn dư = **`0`** (`PASS`).
- **Kết luận chống nhiễm & toàn vẹn**: **`PASS 100%`**.
- **Biểu đồ hiệu năng Docker**: `docs/evidence/bigdata_docker_performance.png`.
