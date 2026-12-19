# NV 12 — Báo cáo kiểm thử dữ liệu & luồng Streaming

- **Thời điểm kiểm tra**: `2026-12-19 06:33:08 UTC`

## 1. Độ trễ thu thập giao dịch (Kraken `trade_time` → `received_at`)

- **Số giao dịch đo**: `62`
- **Độ trễ trung vị (P50)**: `54.4 ms`
- **Độ trễ P95**: `73.5 ms`
- **Độ trễ tối đa**: `104.3 ms`

## 2. Thống kê bản ghi trong SQLite (`data/app.db`)

| Bảng | Tổng số bản ghi | Trạng thái khóa chính / Chống trùng |
| :--- | ---: | :--- |
| `candles_1s` | 22 | `PASS (0 bản ghi trùng PK)` |
| `candles_5s` | 13 | `PASS (0 bản ghi trùng PK)` |
| `candles` | 5,268 | `PASS (0 bản ghi trùng PK)` |
| `news` | 232 | `PASS (0 bản ghi trùng PK)` |
| `news_symbols` | 300 | `PASS (0 bản ghi trùng PK)` |

## 3. Phân bố dữ liệu theo 5 đồng coin

| Coin | Nến `1s` | Nến `5s` | Nến `1m` | Số tin tức đã chấm FinBERT | Khoảng thời gian nến `1m` |
| :--- | ---: | ---: | ---: | ---: | :--- |
| `BTC` | 10 | 4 | 1,110 | 95 | `2026-12-08T04:38:00Z` → `2026-12-19T06:30:00Z` |
| `ETH` | 3 | 3 | 1,131 | 59 | `2026-12-08T00:55:00Z` → `2026-12-19T06:30:00Z` |
| `SOL` | 5 | 4 | 1,103 | 50 | `2026-12-08T08:10:00Z` → `2026-12-19T06:30:00Z` |
| `XRP` | 4 | 2 | 1,073 | 48 | `2026-12-06T18:15:00Z` → `2026-12-19T06:30:00Z` |
| `HYPE` | 0 | 0 | 851 | 48 | `2026-12-08T03:58:00Z` → `2026-12-19T06:30:00Z` |

## 4. Kiểm tra toàn vẹn xác suất & độ trễ chấm điểm FinBERT

- **Số bản tin vi phạm tổng xác suất $\neq 1$**: `0` (`PASS`)
- **Thời gian từ lúc thu tin (`received_at`) đến lúc chấm xong (`scored_at`)**: P50 = `72.84 s`, P95 = `76.19 s`
