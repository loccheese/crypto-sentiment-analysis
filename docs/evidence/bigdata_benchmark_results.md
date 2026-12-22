# Kiểm thử tải cô lập & Đo tách 6 chặng độ trễ hệ thống (Mục 4)

- **Thời điểm chạy**: `2026-12-22 03:22:55 UTC`
- **Phần cứng đo thực tế**: `16` luồng CPU, `7.2 GB` RAM.
- **Trạng thái Docker Desktop lúc đo**: Redpanda (`:19092`) = `False`, Flink (`:8081`) = `False`.
- **Nguyên tắc cô lập**: Toàn bộ giao dịch mô phỏng chạy trong thư mục tạm & SQLite tách biệt, **tuyệt đối không trộn vào `data/app.db` hay tập Event Study tài chính**.

## 1. Kết quả kiểm thử tải cô lập (3 lượt/mức trên pipeline JSONL -> OHLCV Decimal -> SQLite WAL)

| Tốc độ yêu cầu | Tốc độ vào thực đạt | Thông lượng xử lý (tx/s) | Ghi SQLite P50 / P95 / P99 (ms) | CPU TB (%) | RAM TB (MB) | Thiếu / Trùng / Sai lệch OHLCV |
| ---: | ---: | ---: | :--- | ---: | ---: | :--- |
| `10` tx/s | `10.0` tx/s | **`397.9`** tx/s | `1.376` / `1.626` / `1.759` | 2.0% | 99.9 MB | `0 / 0 / 0` |
| `100` tx/s | `100.0` tx/s | **`1,712.5`** tx/s | `1.49` / `2.527` / `2.688` | 5.4% | 100.5 MB | `0 / 0 / 0` |
| `500` tx/s | `499.8` tx/s | **`3,007.7`** tx/s | `1.161` / `1.423` / `1.563` | 14.7% | 99.5 MB | `0 / 0 / 0` |
| `1,000` tx/s | `999.7` tx/s | **`2,831.6`** tx/s | `1.121` / `1.365` / `1.528` | 26.3% | 96.9 MB | `0 / 0 / 0` |
| `3,000` tx/s | `2,999.0` tx/s | **`3,009.9`** tx/s | `1.245` / `1.533` / `1.696` | 51.0% | 103.2 MB | `0 / 0 / 0` |

- **Kiểm thử bùng nổ (Burst `25,000` giao dịch liên tiếp)**: tổng hợp OHLCV `1s/5s/1m` bằng `Decimal` trong `8.01 s` → thông lượng **`3,121.2` tx/s**, 0 sai lệch OHLCV.

## 2. Phân tách độ trễ theo 6 chặng độc lập (không lấy chặng đầu làm độ trễ toàn hệ thống)

| Chặng luồng dữ liệu | Đã đo trực tiếp | Số mẫu ($N$) | P50 (ms) | P95 (ms) | P99 (ms) | Ghi chú kỹ thuật & Đồng bộ thời gian |
| :--- | :---: | ---: | ---: | ---: | ---: | :--- |
| 1. Kraken WS -> Collector (`trades_raw.jsonl`) | Có | 1885 | `0.0` | `165.069` | `709.423` | Độ trễ mạng + tiếp nhận sự kiện (`received_at - trade_time`, có ảnh hưởng sai lệch đồng hồ client/server). |
| 2. Collector -> Redpanda (`shipper/ship.py`) | Chờ Docker | 0 | — | — | — | Chu kỳ quét file `ship.py` mặc định 1.000 ms + `linger.ms=50` (Docker Desktop đang tắt trên máy nên chưa đo thực trên broker sống). |
| 3. Kết thúc cửa sổ -> Flink xuất nến (`candles.sql`) | Chờ Docker | 0 | — | — | — | Thiết kế Watermark trễ chủ ý `5.000 ms` (`INTERVAL '5' SECOND`) để chờ giao dịch đến muộn; cần bật Docker Desktop để đo thêm phần trễ xử lý thực trên Flink. |
| 4. Writer -> SQLite WAL (`upsert_candle`) | Có | 200 | `1.347` | `1.678` | `1.858` | Đo trực tiếp trên SQLite WAL cô lập (`PRAGMA journal_mode=WAL`, `busy_timeout=5000`). |
| 5. SQLite -> Dashboard (`fetch_candles + fetch_news`) | Có | 30 | `40.773` | `57.564` | `172.405` | Độ trễ truy vấn đọc chỉ đọc (`mode=ro`) trên `data/app.db`. Lưu ý phân biệt: nến nhỏ nhất là `1 giây`, nhưng giao diện Streamlit mặc định làm mới mỗi `10 giây` (`st.fragment`). |
| 6. RSS -> FinBERT (suy luận GPU + độ trễ hàng đợi) | Có | 265 | `73367.1` | `148915.0` | `149276.0` | Thuần suy luận GPU FinBERT ~32.63 ms/bài; độ trễ `scored_at - received_at` bao gồm khoảng chờ chạy batch/poll RSS mỗi 3 phút. |

## 3. Điều kiện tái hiện phần đo trực tiếp trên cụm Docker Redpanda + Flink
Hiện tại Docker Desktop daemon đang tắt trên máy chủ Windows (`//./pipe/dockerDesktopLinuxEngine` không phản hồi). Khi bật Docker Desktop, chạy đúng 2 lệnh sau để đo thêm chặng 2 & chặng 3 trực tiếp qua Redpanda + Flink:
```powershell
docker compose -f infra/docker-compose.yml up -d
.venv\Scripts\python experiments/benchmark_streaming.py
```
