# Báo cáo Tổng hợp Chạy Streaming Thực tế Liên tục (Mục 1)

- **Trạng thái phiên**: **`RUNNING_IN_PROGRESS`** (`116.59` phút = `1.943` giờ / mục tiêu `12` giờ; `116` mốc log liên tiếp).
- **Bắt đầu → Cập nhật mới nhất**: `2026-12-22T03:59:29Z` → `2026-12-22T05:56:04Z`.
- **Giao dịch Kraken bổ sung trong phiên**: **`+21,236`** giao dịch (`6,191` → `27,427`; trung bình `182.14` lệnh/phút; trùng: `0`, lỗi dòng: `0`).
- **Tin tức RSS bổ sung trong phiên**: `+14` bài (tổng `279` bài duy nhất; nguồn: `{'bitcoinist': 27, 'coindesk': 19, 'cointelegraph': 160, 'decrypt': 23, 'newsbtc': 35, 'theblock': 15}`).
- **Nến hiện có trong SQLite (`data/app.db`)**: `1s = 2,290`, `5s = 1,546`, `1m = 49,768`.

## 1. Phân bố giao dịch Kraken thu thập theo 5 đồng coin

| Coin | Đầu phiên | Mới nhất | Tăng thêm trong phiên |
| :--- | ---: | ---: | ---: |
| `BTC` | 4,009 | 16,299 | **+12,290** |
| `ETH` | 1,011 | 5,463 | **+4,452** |
| `SOL` | 618 | 2,625 | **+2,007** |
| `XRP` | 416 | 2,210 | **+1,794** |
| `HYPE` | 137 | 830 | **+693** |

## 2. Độ trễ, tài nguyên hệ thống và độ ổn định kết nối
- **Độ trễ tiếp nhận (nhóm không lệch NTP âm, n=21,953)**: P50 = `183.33 ms`, P95 = `534.44 ms`, P99 = `855.19 ms`.
- **Tài nguyên máy**: CPU TB = `44.3%` (Max `100.0%`), RAM TB = `6741 MB` (`90.8%`, Max `7400 MB`).
- **Độ ổn định kết nối**: Số lần mất kết nối Kraken WS = `0` (thời gian phục hồi: `[]`); Lỗi RSS = `0`.
- **Biểu đồ minh chứng**: `docs/evidence/continuous_streaming_telemetry.png`.
