# Kiểm toán Chuyên sâu Nghiên cứu Tài chính (Phần IV)

- **Thời điểm kiểm toán**: `2026-12-22 03:57:53 UTC`
- **Tổng mẫu text-verified**: `307` cặp → Khớp `+15m`: **`125`** (`40.7%`) → Đủ `Volume Ratio ±15m`: **`97`** (`31.6%`).

## 1. Giải thích & phân rã nguyên nhân mất mẫu (307 → 125 → 97)
- **Phân rã lý do mất mẫu `+15m`**: `{'p0_missing_candle': 160, 'matched': 125, 'p0_stale_candle': 22}`
- **Phân rã lý do mất mẫu `Volume Ratio`**: `{'insufficient_pre_bars': 210, 'ok': 97}`
- **Vị trí thời gian so với khoảng nến đã kéo**: `{'before_first_candle': 160, 'matched_in_span': 125, 'within_candle_span_gap': 22}`

### Theo đồng coin
| Coin | Tổng cặp | Khớp `+15m` | Mất `+15m` | Tỷ lệ khớp | Đủ `Vol Ratio` |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `BTC` | 115 | 61 | 54 | 53.0% | 49 |
| `ETH` | 66 | 35 | 31 | 53.0% | 28 |
| `HYPE` | 41 | 6 | 35 | 14.6% | 5 |
| `SOL` | 44 | 11 | 33 | 25.0% | 8 |
| `XRP` | 41 | 12 | 29 | 29.3% | 7 |

### Theo nguồn báo chí & nhóm Sentiment
| Phân nhóm | Tổng cặp | Khớp `+15m` | Tỷ lệ khớp | Đủ `Vol Ratio` |
| :--- | ---: | ---: | ---: | ---: |
| `bitcoinist` | 35 | 14 | 40.0% | 9 |
| `coindesk` | 17 | 17 | 100.0% | 17 |
| `cointelegraph` | 175 | 46 | 26.3% | 29 |
| `decrypt` | 25 | 17 | 68.0% | 17 |
| `newsbtc` | 40 | 18 | 45.0% | 12 |
| `theblock` | 15 | 13 | 86.7% | 13 |
| `negative` | 109 | 58 | 53.2% | 41 |
| `neutral` | 109 | 43 | 39.4% | 35 |
| `positive` | 89 | 24 | 27.0% | 21 |

## 2. Kiểm định thiên lệch chọn mẫu (Selection Bias)
- **Chi-square theo Coin**: `chi2 = 29.6692`, `p = 0.0`
- **Chi-square theo Nguồn báo**: `chi2 = 60.9919`, `p = 0.0`
- **Chi-square theo Nhóm Sentiment**: `chi2 = 14.0932`, `p = 0.0009`
- **Mann–Whitney theo thời gian đăng bài**: `p = 0.0` (Trung vị ngày nhóm khớp: `2026-12-17 20:22 UTC` vs nhóm mất: `2026-11-04 14:59 UTC`).
- **Khả năng bổ sung dữ liệu lịch sử**: Nguyên nhân mất mẫu chủ yếu là do backfill_ohlc.py giới hạn max_age_days=10 và max_windows_per_coin=18 để tránh quá tải rate-limit Kraken REST; các bài viết cũ hơn trong khoảng lịch sử Kraken vẫn có thể kéo bổ sung bằng public/Trades (chỉ những bài mới đăng < 15 phút hoặc phút không phát sinh khớp lệnh trên HYPE là thiếu mang tính cấu trúc).

## 3. Kiểm tra độ nhạy `max_lag`: 30s, 60s, 120s, 300s (mốc `+15m`)

| `max_lag` | Cặp (`N`) | Bài duy nhất | Chênh lệch `Pos − Neg` | 95% CI Bootstrap | Spearman `rho` | `p`-value |
| ---: | ---: | ---: | ---: | :--- | ---: | ---: |
| `30s` | 76 | 66 | `+0.1894%` | `[+0.0280%, +0.3397%]` | `+0.2160` | `0.0815` |
| `60s` | 122 | 108 | `+0.1301%` | `[+0.0135%, +0.2516%]` | `+0.1641` | `0.0896` |
| `120s` | 124 | 109 | `+0.1236%` | `[+0.0025%, +0.2481%]` | `+0.1521` | `0.1144` |
| `300s` | 125 | 109 | `+0.1236%` | `[+0.0025%, +0.2481%]` | `+0.1529` | `0.1126` |

## 4. Kiểm tra sự kiện chồng lấn & phụ thuộc quan sát
- Trong `125` cặp khớp `+15m` (`109` bài duy nhất): có `31` cặp thuộc bài đa coin, `9` cặp cách tin trước cùng coin `< 15m`, `16` cặp `< 30m`, `32` cặp `< 60m`.

| Tập con kiểm chứng phụ thuộc | Cặp | Bài duy nhất | Chênh lệch `Pos − Neg` | 95% CI Bootstrap |
| :--- | ---: | ---: | ---: | :--- |
| Toàn bộ mẫu khớp +15m | 125 | 109 | `+0.1236%` | `[+0.0025%, +0.2481%]` |
| Loại sự kiện chồng lấn < 60m cùng coin | 93 | 83 | `+0.0977%` | `[-0.0356%, +0.2375%]` |
| Chỉ bài viết đơn coin (coins_in_article == 1) | 94 | 94 | `+0.1520%` | `[+0.0227%, +0.2857%]` |

## 5. Lý giải sự khác biệt giữa 95% CI Bootstrap và 0/13 kiểm định Holm
- Khoảng tin cậy Bootstrap 95% của chênh lệch Positive − Negative ở +15m ([+0.0025%, +0.2481%]) chỉ vừa chạm mép trên 0 (+0.25 bps) vì: (1) Đây là kiểm định hai nhóm đơn lẻ không hiệu chỉnh đa kiểm định (alpha=0.05) và bỏ qua nhóm Neutral; (2) Kiểm định Kruskal-Wallis xét đồng thời 3 nhóm (nhóm Neutral có TB -0.1151% thấp hơn cả Negative) và Spearman xét đơn điệu toàn mẫu nên p_raw >= 0.10; (3) Hiệu chỉnh Holm-Bonferroni cho 13 kiểm định đồng thời nhân p nhỏ nhất (0.0185) với 13 thành p_Holm = 0.2405 >= 0.05; (4) Khi loại bỏ sự kiện chồng lấn < 60 phút cùng coin, ngay cả Bootstrap 95% CI cũng mở rộng thành [-0.0356%, +0.2375%] và chứa 0.

## 6. Kiểm toán CAR, mốc chuẩn hóa & chuẩn đối chiếu BTC (đơn giản vs Beta-adjusted)
- **Kiểm tra neo `m = 0` bằng `0.0000%` trên mọi quỹ đạo**: `PASS`.
- **Số cặp Altcoin ghép đủ BTC cùng mốc `+15m`**: `64`.

| Nhãn Altcoin | Số cặp đủ ước lượng Beta `[-30m,-1m]` | Beta TB vs BTC | TB `AR` đơn giản (`R_i - R_BTC`) | TB `AR` hiệu chỉnh Beta (`R_i - β·R_BTC`) |
| :--- | ---: | ---: | ---: | ---: |
| `positive` | 8 | `0.843` | `-0.0255%` | `-0.0426%` |
| `neutral` | 10 | `0.754` | `+0.0689%` | `+0.0601%` |
| `negative` | 18 | `0.859` | `-0.0397%` | `-0.0501%` |

## 7. Kiểm toán rò rỉ dữ liệu tương lai trên mô hình dự báo (`published_at` vs `scored_at`)
- **Độ trễ thu tin (`received_at - published_at`)**: P50 = `21525.68 phút`, P95 = `197504.04 phút`.
- **Độ trễ có kết quả AI (`scored_at - published_at`)**: P50 = `21526.88 phút`, P95 = `197505.27 phút`.
- **Kết luận kiểm toán rò rỉ**: Các bài viết RSS ban đầu được thu gom hồi cứu từ feed nên scored_at trễ hơn published_at nhiều phút/giờ. Do đó: (1) Event Study neo tại published_at chỉ hợp lệ để đo phản ứng lịch sử quanh thời điểm tin xuất hiện trên báo chí; (2) Mô hình dự báo giao dịch thực tế (actionable) BẮT BUỘC phải neo tại t_action = max(received_at, scored_at) để không rò rỉ khoảng trễ [published_at, scored_at].
- **Kiểm chứng thực chiến sau `t_action = max(received_at, scored_at)`**: trạng thái = `insufficient_actionable_samples`, số mẫu không chồng lấn đủ nến sau `scored_at` = `10`.
