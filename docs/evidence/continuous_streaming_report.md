# Báo cáo Tổng hợp Chạy Streaming Thực tế Liên tục (Mục 1)

- **Trạng thái phiên**: **`RUNNING_IN_PROGRESS`** (`150.60` phút = `2.510` giờ / mục tiêu `12` giờ; `149` mốc log liên tiếp).
- **Bắt đầu → Cập nhật mới nhất**: `2026-12-22T03:59:29Z` → `2026-12-22T06:30:04Z`.
- **Giao dịch Kraken bổ sung trong phiên**: **`+26,650`** giao dịch (`6,191` → `32,841`; trung bình `176.96` lệnh/phút; trùng: `0`, lỗi dòng: `0`).
- **Tin tức RSS bổ sung trong phiên**: `+15` bài (tổng `280` bài duy nhất; nguồn: `{'bitcoinist': 28, 'coindesk': 19, 'cointelegraph': 160, 'decrypt': 23, 'newsbtc': 35, 'theblock': 15}`).
- **Nến hiện có trong SQLite (`data/app.db`)**: `1s = 2,290`, `5s = 1,546`, `1m = 49,768`.

## 1. Phân bố giao dịch Kraken thu thập theo 5 đồng coin

| Coin | Đầu phiên | Mới nhất | Tăng thêm trong phiên |
| :--- | ---: | ---: | ---: |
| `BTC` | 4,009 | 19,578 | **+15,569** |
| `ETH` | 1,011 | 6,206 | **+5,195** |
| `SOL` | 618 | 3,255 | **+2,637** |
| `XRP` | 416 | 2,605 | **+2,189** |
| `HYPE` | 137 | 1,197 | **+1,060** |

## 2. Độ trễ, tài nguyên hệ thống và độ ổn định kết nối
- **Độ trễ tiếp nhận (nhóm không lệch NTP âm, n=27,367)**: P50 = `213.47 ms`, P95 = `490.58 ms`, P99 = `818.14 ms`.
- **Tài nguyên máy**: CPU TB = `49.0%` (Max `100.0%`), RAM TB = `6800 MB` (`91.6%`, Max `7415 MB`).
- **Độ ổn định kết nối**: Số lần mất kết nối Kraken WS = `0` (thời gian phục hồi: `[]`); Lỗi RSS = `0`.
- **Biểu đồ minh chứng**: `docs/evidence/continuous_streaming_telemetry.png`.
