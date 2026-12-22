# NV 12 — Báo cáo kiểm thử dữ liệu & luồng Streaming

- **Thời điểm kiểm tra**: `2026-12-22 05:56:21 UTC`

## 1. Độ trễ & độ dài quan sát thu thập giao dịch thực (Kraken `trade_time` → `received_at`)

- **Tổng số giao dịch đo từ `data/trades_raw.jsonl`**: `27,471` (khóa duy nhất: `27,471`, trùng trên JSONL thô: `0`)
- **Khoảng quan sát thực tế**: `2026-12-19 06:03:49 UTC` → `2026-12-22 05:56:21 UTC` (`4312.53` phút — báo cáo đúng thời lượng thực tế, không ngoại suy)
- **Phân bố theo 5 coin**: `BTC`=16,320, `ETH`=5,478, `SOL`=2,629, `XRP`=2,213, `HYPE`=831
- **Mẫu có `received_at >= trade_time` (không bị lệch đồng hồ NTP âm)**: `21,997/27,471` mẫu (có `5,474` mẫu ghi nhận độ lệch đồng hồ hệ thống cục bộ chậm hơn máy chủ Kraken, trung vị có dấu toàn bộ = `+135.29 ms`).
- **Độ trễ trung vị (P50, nhóm không lệch đồng hồ âm)**: `183.87 ms`
- **Độ trễ P95**: `534.44 ms`
- **Độ trễ P99**: `855.19 ms`
- **Độ trễ tối đa**: `3919.68 ms`

## 2. Thống kê bản ghi trong SQLite (`data/app.db`)

| Bảng | Tổng số bản ghi | Trạng thái khóa chính / Chống trùng |
| :--- | ---: | :--- |
| `candles_1s` | 2,290 | `PASS (0 bản ghi trùng PK)` |
| `candles_5s` | 1,546 | `PASS (0 bản ghi trùng PK)` |
| `candles` | 49,768 | `PASS (0 bản ghi trùng PK)` |
| `news` | 265 | `PASS (0 bản ghi trùng PK)` |
| `news_symbols` | 338 | `PASS (0 bản ghi trùng PK)` |

## 3. Phân bố dữ liệu theo 5 đồng coin

| Coin | Nến `1s` | Nến `5s` | Nến `1m` | Số tin tức đã chấm FinBERT | Khoảng thời gian nến `1m` |
| :--- | ---: | ---: | ---: | ---: | :--- |
| `BTC` | 1,065 | 535 | 21,216 | 116 | `2026-06-22T11:04:00Z` → `2026-12-22T05:26:00Z` |
| `ETH` | 471 | 366 | 8,143 | 70 | `2026-06-28T22:24:00Z` → `2026-12-22T05:26:00Z` |
| `SOL` | 425 | 343 | 7,067 | 51 | `2026-09-02T11:25:00Z` → `2026-12-22T05:26:00Z` |
| `XRP` | 266 | 240 | 6,960 | 50 | `2026-06-22T11:04:00Z` → `2026-12-22T05:26:00Z` |
| `HYPE` | 63 | 62 | 6,382 | 51 | `2026-07-20T11:45:00Z` → `2026-12-22T05:26:00Z` |

## 4. Kiểm tra toàn vẹn xác suất & độ trễ chấm điểm FinBERT

- **Số bản tin vi phạm tổng xác suất $\neq 1$**: `0` (`PASS`)
- **Thời gian từ lúc thu tin (`received_at`) đến lúc chấm xong (`scored_at`)**: P50 = `73.37 s`, P95 = `148.92 s`
