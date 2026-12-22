# Giám sát Chạy Streaming Thực tế Liên tục (Mục III — Mục tiêu 12–24 giờ)

- **Thời điểm bắt đầu phiên giám sát**: `2026-12-22T03:59:29Z`
- **Thời điểm cập nhật mới nhất**: `2026-12-22T05:59:11Z`
- **Tổng thời lượng hoạt động thực đo của phiên hiện tại**: **`119.71 phút` (`1.995 giờ`)** / mục tiêu `12.0 giờ` *(đang tiếp tục chạy nền liên tục, tuyệt đối không ngoại suy)*.
- **Trạng thái tiến trình nền**: Price Collector = `STOPPED` | News Collector = `STOPPED`.

## 1. Thống kê giao dịch, nến & tin tức thực đo
- **Giao dịch Kraken (`data/trades_raw.jsonl`)**: `27,824` duy nhất (trùng: `0`, dòng lỗi: `0`).
- **Giao dịch theo 5 coin**: `BTC`=16,566, `ETH`=5,511, `SOL`=2,653, `XRP`=2,246, `HYPE`=848
- **Nến trong SQLite (`data/app.db`)**: `1s` = `2,290`, `5s` = `1,546`, `1m` = `49,768`.
- **Tin tức (`data/news_raw.jsonl` / SQLite)**: `279` tin duy nhất (trùng: `0`), đã chấm FinBERT trong SQLite: `265`.
- **Tin tức theo nguồn RSS**: `bitcoinist`=27, `coindesk`=19, `cointelegraph`=160, `decrypt`=23, `newsbtc`=35, `theblock`=15

## 2. Độ trễ, tài nguyên & độ ổn định kết nối
- **Độ trễ tiếp nhận Kraken (nhóm không lệch NTP âm, n=22,350)**: P50 = `186.16 ms`, P95 = `531.01 ms`, P99 = `855.19 ms` (nhóm lệch NTP âm: `5,474` mẫu, trung vị có dấu = `137.31 ms`).
- **Tài nguyên máy**: CPU = `89.7%`, RAM = `7366 MB` (`99.3%`).
- **Mất kết nối / phục hồi**: Price Collector reconnects = `0` (thời gian phục hồi: `[]`); News Collector errors = `0`.
- **Tệp nhật ký theo phút**: `continuous_streaming_log.jsonl`.
