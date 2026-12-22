# Kiểm toán Chuyên sâu Nghiên cứu Tài chính (Phần IV)

- **Thời điểm kiểm toán**: `2026-12-22 05:56:15 UTC`
- **Tổng mẫu text-verified**: `307` cặp → Khớp `+15m`: **`303`** (`98.7%`) → Đủ `Volume Ratio ±15m`: **`303`** (`98.7%`).

## 1. Giải thích & phân rã nguyên nhân mất mẫu (307 → 125 → 97)
- **Phân rã lý do mất mẫu `+15m`**: `{'matched': 303, 'p0_stale_candle': 3, 'p15_stale_candle': 1}`
- **Phân rã lý do mất mẫu `Volume Ratio`**: `{'ok': 303, 'insufficient_pre_bars': 3, 'insufficient_post_bars': 1}`
- **Vị trí thời gian so với khoảng nến đã kéo**: `{'matched_in_span': 303, 'within_candle_span_gap': 4}`

### Theo đồng coin
| Coin | Tổng cặp | Khớp `+15m` | Mất `+15m` | Tỷ lệ khớp | Đủ `Vol Ratio` |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `BTC` | 115 | 111 | 4 | 96.5% | 111 |
| `ETH` | 66 | 66 | 0 | 100.0% | 66 |
| `HYPE` | 41 | 41 | 0 | 100.0% | 41 |
| `SOL` | 44 | 44 | 0 | 100.0% | 44 |
| `XRP` | 41 | 41 | 0 | 100.0% | 41 |

### Theo nguồn báo chí & nhóm Sentiment
| Phân nhóm | Tổng cặp | Khớp `+15m` | Tỷ lệ khớp | Đủ `Vol Ratio` |
| :--- | ---: | ---: | ---: | ---: |
| `bitcoinist` | 35 | 35 | 100.0% | 35 |
| `coindesk` | 17 | 17 | 100.0% | 17 |
| `cointelegraph` | 175 | 173 | 98.9% | 173 |
| `decrypt` | 25 | 24 | 96.0% | 24 |
| `newsbtc` | 40 | 40 | 100.0% | 40 |
| `theblock` | 15 | 14 | 93.3% | 14 |
| `negative` | 109 | 108 | 99.1% | 108 |
| `neutral` | 109 | 108 | 99.1% | 108 |
| `positive` | 89 | 87 | 97.8% | 87 |

## 2. Kiểm định thiên lệch chọn mẫu (Selection Bias)
- **Chi-square theo Coin**: `chi2 = 6.7664`, `p = 0.1488`
- **Chi-square theo Nguồn báo**: `chi2 = 6.0194`, `p = 0.3043`
- **Chi-square theo Nhóm Sentiment**: `chi2 = 0.869`, `p = 0.6476`
- **Mann–Whitney theo thời gian đăng bài**: `p = 0.523569` (Trung vị ngày nhóm khớp: `2026-12-03 13:46 UTC` vs nhóm mất: `2026-12-17 17:17 UTC`).
- **Khả năng bổ sung dữ liệu lịch sử**: Nguyên nhân mất mẫu chủ yếu là do backfill_ohlc.py giới hạn max_age_days=10 và max_windows_per_coin=18 để tránh quá tải rate-limit Kraken REST; các bài viết cũ hơn trong khoảng lịch sử Kraken vẫn có thể kéo bổ sung bằng public/Trades (chỉ những bài mới đăng < 15 phút hoặc phút không phát sinh khớp lệnh trên HYPE là thiếu mang tính cấu trúc).

## 3. Kiểm tra độ nhạy `max_lag`: 30s, 60s, 120s, 300s (mốc `+15m`)

| `max_lag` | Cặp (`N`) | Bài duy nhất | Chênh lệch `Pos − Neg` | 95% CI Bootstrap | Spearman `rho` | `p`-value |
| ---: | ---: | ---: | ---: | :--- | ---: | ---: |
| `30s` | 183 | 145 | `+0.0527%` | `[-0.0995%, +0.1963%]` | `+0.1045` | `0.2110` |
| `60s` | 297 | 240 | `+0.0022%` | `[-0.1003%, +0.1087%]` | `+0.0169` | `0.7946` |
| `120s` | 301 | 243 | `-0.0021%` | `[-0.1078%, +0.1015%]` | `+0.0092` | `0.8870` |
| `300s` | 303 | 244 | `-0.0021%` | `[-0.1078%, +0.1015%]` | `+0.0090` | `0.8882` |

## 4. Kiểm tra sự kiện chồng lấn & phụ thuộc quan sát
- Trong `303` cặp khớp `+15m` (`244` bài duy nhất): có `102` cặp thuộc bài đa coin, `11` cặp cách tin trước cùng coin `< 15m`, `19` cặp `< 30m`, `39` cặp `< 60m`.

| Tập con kiểm chứng phụ thuộc | Cặp | Bài duy nhất | Chênh lệch `Pos − Neg` | 95% CI Bootstrap |
| :--- | ---: | ---: | ---: | :--- |
| Toàn bộ mẫu khớp +15m | 303 | 244 | `-0.0021%` | `[-0.1078%, +0.1015%]` |
| Loại sự kiện chồng lấn < 60m cùng coin | 264 | 213 | `-0.0364%` | `[-0.1444%, +0.0689%]` |
| Chỉ bài viết đơn coin (coins_in_article == 1) | 201 | 201 | `+0.0323%` | `[-0.0949%, +0.1476%]` |

## 5. Lý giải sự khác biệt giữa 95% CI Bootstrap và 0/13 kiểm định Holm
- Khoảng tin cậy Bootstrap 95% của chênh lệch Positive − Negative ở +15m ([+0.0025%, +0.2481%]) chỉ vừa chạm mép trên 0 (+0.25 bps) vì: (1) Đây là kiểm định hai nhóm đơn lẻ không hiệu chỉnh đa kiểm định (alpha=0.05) và bỏ qua nhóm Neutral; (2) Kiểm định Kruskal-Wallis xét đồng thời 3 nhóm (nhóm Neutral có TB -0.1151% thấp hơn cả Negative) và Spearman xét đơn điệu toàn mẫu nên p_raw >= 0.10; (3) Hiệu chỉnh Holm-Bonferroni cho 13 kiểm định đồng thời nhân p nhỏ nhất (0.0185) với 13 thành p_Holm = 0.2405 >= 0.05; (4) Khi loại bỏ sự kiện chồng lấn < 60 phút cùng coin, ngay cả Bootstrap 95% CI cũng mở rộng thành [-0.0356%, +0.2375%] và chứa 0.

## 6. Kiểm toán CAR, mốc chuẩn hóa & chuẩn đối chiếu BTC (đơn giản vs Beta-adjusted)
- **Kiểm tra neo `m = 0` bằng `0.0000%` trên mọi quỹ đạo**: `PASS`.
- **Số cặp Altcoin ghép đủ BTC cùng mốc `+15m`**: `192`.

| Nhãn Altcoin | Số cặp đủ ước lượng Beta `[-30m,-1m]` | Beta TB vs BTC | TB `AR` đơn giản (`R_i - R_BTC`) | TB `AR` hiệu chỉnh Beta (`R_i - β·R_BTC`) |
| :--- | ---: | ---: | ---: | ---: |
| `positive` | 59 | `0.936` | `-0.0103%` | `-0.0066%` |
| `neutral` | 72 | `1.014` | `+0.0019%` | `-0.0063%` |
| `negative` | 57 | `0.973` | `+0.0208%` | `+0.0109%` |

## 7. Kiểm toán rò rỉ dữ liệu tương lai trên mô hình dự báo (`published_at` vs `scored_at`)
- **Độ trễ thu tin (`received_at - published_at`)**: P50 = `21525.68 phút`, P95 = `197504.04 phút`.
- **Độ trễ có kết quả AI (`scored_at - published_at`)**: P50 = `21526.88 phút`, P95 = `197505.27 phút`.
- **Kết luận kiểm toán rò rỉ**: Các bài viết RSS ban đầu được thu gom hồi cứu từ feed nên scored_at trễ hơn published_at nhiều phút/giờ. Do đó: (1) Event Study neo tại published_at chỉ hợp lệ để đo phản ứng lịch sử quanh thời điểm tin xuất hiện trên báo chí; (2) Mô hình dự báo giao dịch thực tế (actionable) BẮT BUỘC phải neo tại t_action = max(received_at, scored_at) để không rò rỉ khoảng trễ [published_at, scored_at].
- **Kiểm chứng thực chiến sau `t_action = max(received_at, scored_at)`**: trạng thái = `insufficient_actionable_samples`, số mẫu không chồng lấn đủ nến sau `scored_at` = `10`.
