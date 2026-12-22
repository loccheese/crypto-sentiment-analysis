# Báo cáo độ phủ dữ liệu trước và sau khi mở rộng cửa sổ Backfill (`[-35m, +65m]`)

- **Thời điểm chạy**: `2026-12-22 05:55:14 UTC`
- **Cửa sổ thu thập mới**: `35` phút trước và `65` phút sau mỗi mốc `published_at` (phủ trọn `[-30m, +60m]` cho CAR + đệm 5 phút cho nến gốc đóng cửa và `[-15m, +15m]` cho Volume Ratio).
- **Quy tắc khớp**: Zero-look-ahead (`candle_end <= t`, `max_lag <= 300s`), loại bỏ nến vắt qua `published_at` khỏi cả hai phía của Volume Ratio (`min_bars >= 5` mỗi phía).

| Coin | Cặp tin–coin | Nến 1m (Trước -> Sau) | Đủ `+15m` (Trước -> Sau) | Đủ `+60m` (Trước -> Sau) | Đủ `Volume Ratio 15m` (Trước -> Sau) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `BTC` | 116 | 11,706 -> **21,216** | 83 -> **112** | 70 -> **110** | 71 -> **112** |
| `ETH` | 70 | 4,439 -> **8,143** | 37 -> **70** | 30 -> **70** | 30 -> **70** |
| `SOL` | 51 | 3,137 -> **7,067** | 13 -> **51** | 9 -> **51** | 9 -> **51** |
| `XRP` | 50 | 2,975 -> **6,960** | 13 -> **49** | 8 -> **50** | 8 -> **49** |
| `HYPE` | 51 | 2,292 -> **6,382** | 10 -> **51** | 6 -> **51** | 6 -> **51** |

- **Tổng hợp toàn 5 coin**: Mẫu hợp lệ `+15m` tăng từ `156` -> **`333`**; mẫu hợp lệ `Volume Ratio (±15m)` tăng từ `124` -> **`333`**.
