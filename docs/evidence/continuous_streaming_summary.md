# Giám sát Chạy Streaming Thực tế Liên tục (Mục III — Mục tiêu 12–24 giờ)

- **Thời điểm bắt đầu phiên giám sát**: `2026-12-22T03:59:29Z`
- **Thời điểm cập nhật mới nhất**: `2026-12-22T06:30:04Z`
- **Tổng thời lượng hoạt động thực đo của phiên hiện tại**: **`150.60 phút` (`2.510 giờ`)** / mục tiêu `12.0 giờ` *(đang tiếp tục chạy nền liên tục, tuyệt đối không ngoại suy)*.
- **Trạng thái tiến trình nền**: Price Collector = `STOPPED` | News Collector = `STOPPED`.

## 1. Thống kê giao dịch, nến & tin tức thực đo
- **Giao dịch Kraken (`data/trades_raw.jsonl`)**: `32,841` duy nhất (trùng: `0`, dòng lỗi: `0`).
- **Giao dịch theo 5 coin**: `BTC`=19,578, `ETH`=6,206, `SOL`=3,255, `XRP`=2,605, `HYPE`=1,197
- **Nến trong SQLite (`data/app.db`)**: `1s` = `2,290`, `5s` = `1,546`, `1m` = `49,768`.
- **Tin tức (`data/news_raw.jsonl` / SQLite)**: `280` tin duy nhất (trùng: `0`), đã chấm FinBERT trong SQLite: `265`.
- **Tin tức theo nguồn RSS**: `bitcoinist`=28, `coindesk`=19, `cointelegraph`=160, `decrypt`=23, `newsbtc`=35, `theblock`=15

## 2. Độ trễ, tài nguyên & độ ổn định kết nối
- **Độ trễ tiếp nhận Kraken (nhóm không lệch NTP âm, n=27,367)**: P50 = `213.47 ms`, P95 = `490.58 ms`, P99 = `818.14 ms` (nhóm lệch NTP âm: `5,474` mẫu, trung vị có dấu = `182.83 ms`).
- **Tài nguyên máy**: CPU = `62.2%`, RAM = `7162 MB` (`96.5%`).
- **Mất kết nối / phục hồi**: Price Collector reconnects = `0` (thời gian phục hồi: `[]`); News Collector errors = `0`.
- **Tệp nhật ký theo phút**: `continuous_streaming_log.jsonl`.
