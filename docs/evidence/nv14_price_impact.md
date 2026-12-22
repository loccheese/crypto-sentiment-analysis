# NV 14 — Nghiên cứu sự kiện (Event Study) & Phân tích định lượng RQ1–RQ5

- **Thời điểm thống kê**: `2026-12-22 05:55:57 UTC`
- **Quy tắc ghép giá (Zero-Look-Ahead dùng chung Dashboard)**: giữ nguyên `published_at` UTC, chỉ chọn nến 1 phút đã đóng có `candle_end <= published_at + h` (`max_lag <= 300s`), loại nến vắt qua `published_at` khỏi cả hai phía của Volume Ratio (`±15 phút`, `min_bars >= 5`).
- **Quy mô dữ liệu**: `49,768` nến 1 phút Kraken; `265` bài báo duy nhất (`338` cặp bài–coin gốc) → mẫu chính nhắc coin trực tiếp trong văn bản (`text_verified`): **`248` bài duy nhất (`307` cặp bài–coin)**.

> **Nguyên tắc khoa học**: Báo cáo chỉ trình bày mối liên hệ thống kê quan sát được, **tuyệt đối không kết luận quan hệ nhân quả**. Mọi kiểm định sử dụng cấp bài báo hoặc Bootstrap phân cụm theo `news_key` nhằm tránh vi phạm giả định độc lập trên tin đa coin.

## 1. RQ4 — Độ phủ mẫu & phân tách theo từng đồng coin (Số bài duy nhất vs Số cặp)

| Coin | Bài duy nhất | Cặp bài–coin | Khớp `+5m` | Khớp `+15m` | Khớp `+30m` | Khớp `+60m` | Đủ `Vol Ratio ±15m` | TB `R(+15m)` | TB `|R(+15m)|` | Phân loại cỡ mẫu |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `BTC` | 115 | 115 | 112 | 111 | 111 | 109 | 111 | -0.0252% | 0.2067% | Đạt ngưỡng tối thiểu (N>=30) |
| `ETH` | 66 | 66 | 66 | 66 | 66 | 66 | 66 | +0.0073% | 0.2076% | Đạt ngưỡng tối thiểu (N>=30) |
| `SOL` | 44 | 44 | 44 | 44 | 44 | 44 | 44 | +0.0273% | 0.3545% | Đạt ngưỡng tối thiểu (N>=30) |
| `XRP` | 41 | 41 | 41 | 41 | 41 | 41 | 41 | -0.0130% | 0.1917% | Đạt ngưỡng tối thiểu (N>=30) |
| `HYPE` | 41 | 41 | 41 | 41 | 41 | 41 | 41 | -0.0618% | 0.3850% | Đạt ngưỡng tối thiểu (N>=30) |

## 2. RQ1 — Lợi suất có hướng $R(h)$ theo nhãn Sentiment & Chênh lệch `Positive − Negative` (Bootstrap phân cụm theo bài báo)

| Mốc $h$ | Nhãn | Cặp ($N$) | Bài duy nhất | TB (%) | Trung vị (%) | Độ lệch chuẩn (%) | Tỷ lệ tăng (%) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `+5m` | `positive` | 88 | 63 | -0.0263% | -0.0362% | 0.1835% | 35.2% |
| `+5m` | `neutral` | 108 | 93 | -0.0310% | -0.0320% | 0.2605% | 45.4% |
| `+5m` | `negative` | 108 | 89 | -0.0077% | -0.0160% | 0.2161% | 41.7% |
| `+15m` | `positive` | 87 | 62 | -0.0152% | -0.0134% | 0.3020% | 44.8% |
| `+15m` | `neutral` | 108 | 93 | -0.0356% | -0.0289% | 0.4650% | 45.4% |
| `+15m` | `negative` | 108 | 89 | +0.0092% | -0.0406% | 0.3326% | 43.5% |
| `+30m` | `positive` | 88 | 63 | -0.0502% | -0.0375% | 0.4082% | 45.5% |
| `+30m` | `neutral` | 108 | 93 | -0.0489% | -0.1349% | 0.5849% | 40.7% |
| `+30m` | `negative` | 107 | 89 | -0.0241% | -0.0208% | 0.4693% | 46.7% |
| `+60m` | `positive` | 88 | 63 | -0.1983% | -0.1166% | 0.9668% | 40.9% |
| `+60m` | `neutral` | 108 | 93 | -0.1297% | -0.1466% | 0.7461% | 39.8% |
| `+60m` | `negative` | 105 | 87 | -0.0077% | +0.0575% | 0.7541% | 52.4% |

**Chênh lệch `Positive − Negative` (Bootstrap phân cụm theo bài báo, 95% CI):**

- **`+5 phút`**: chênh lệch = `-0.0210%`, 95% CI = `[-0.0884%, +0.0434%]` (`N_pos=63`, `N_neg=89` bài).
- **`+15 phút`**: chênh lệch = `-0.0021%`, 95% CI = `[-0.1078%, +0.1015%]` (`N_pos=62`, `N_neg=89` bài).
- **`+30 phút`**: chênh lệch = `-0.0295%`, 95% CI = `[-0.1809%, +0.1139%]` (`N_pos=63`, `N_neg=89` bài).
- **`+60 phút`**: chênh lệch = `-0.1781%`, 95% CI = `[-0.4545%, +0.0890%]` (`N_pos=63`, `N_neg=87` bài).

## 3. RQ2 — Độ mạnh cảm xúc (`|p_pos − p_neg|`) và Biên độ dao động tuyệt đối `|R(h)|`

| Nhóm tin | Cặp (`+15m`) | Bài (`+15m`) | TB `|R+5m|` | TB `|R+15m|` | TB `|R+30m|` | TB `|R+60m|` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Cảm xúc mạnh (`|p_pos - p_neg| >= 0.60`) | 166 | 128 | 0.1412% | 0.2241% | 0.3046% | 0.5393% |
| Cảm xúc yếu / trung tính (`|p_pos - p_neg| < 0.60`) | 137 | 116 | 0.1644% | 0.2824% | 0.3950% | 0.5714% |
| Nhãn cảm xúc (`positive` + `negative`) | 195 | 151 | 0.1356% | 0.2234% | 0.3159% | 0.5569% |
| Nhãn trung lập (`neutral`) | 108 | 93 | 0.1808% | 0.2993% | 0.3989% | 0.5485% |
| Độ tin cậy cao (`p_max >= 0.80`) | 205 | 161 | 0.1432% | 0.2375% | 0.3274% | 0.5371% |
| Độ tin cậy vừa/thấp (`p_max < 0.80`) | 98 | 83 | 0.1694% | 0.2775% | 0.3840% | 0.5893% |

## 4. RQ3 — Biến động Khối lượng theo cặp trước/sau 15 phút (loại nến vắt qua $t_0$)

- **Lý do loại mẫu Volume Ratio**: `{'insufficient_pre_bars': 3, 'insufficient_post_bars': 1}`.

| Nhóm khảo sát | Cặp hợp lệ | Bài duy nhất | Trung vị `VR` | 95% CI Trung vị (Bootstrap) | TB `VR` | Tỷ lệ `VR > 1` |
| :--- | ---: | ---: | ---: | :--- | ---: | ---: |
| Toàn bộ mẫu hợp lệ | 303 | 244 | `1.04x` | [0.93x, 1.21x] | 1.53x | 51.5% |
| Tin mang cảm xúc (`positive` + `negative`) | 195 | 151 | `1.04x` | [0.93x, 1.24x] | 1.41x | 53.3% |
| Tin trung lập (`neutral`) | 108 | 93 | `0.93x` | [0.76x, 1.35x] | 1.75x | 48.1% |
| Độ tin cậy cao (`p_max >= 0.80`) | 205 | 161 | `1.01x` | [0.84x, 1.19x] | 1.60x | 50.2% |

## 5. RQ5 — Lợi suất vượt BTC ($AR_i = R_{\text{coin}} - R_{\text{BTC}}$) trên nhóm Altcoin (`ETH, SOL, XRP, HYPE`)

*(Hạn chế: BTC là đại diện thanh khoản lớn nhất thị trường nhưng cũng chịu tác động trực tiếp từ tin vĩ mô chung của ngành, nên $AR_i$ phản ánh phần vượt trội tương đối so với BTC chứ không loại trừ hoàn toàn yếu tố thị trường.)*

| Mốc $h$ | Nhãn | Cặp ghép được | Bài duy nhất | TB Lợi suất thô $R_i$ | TB Lợi suất vượt BTC ($AR_i$) | Trung vị $AR_i$ |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `+5m` | `positive` | 59 | 48 | -0.0346% | **`-0.0015%`** | +0.0010% |
| `+5m` | `neutral` | 72 | 66 | -0.0463% | **`-0.0067%`** | -0.0080% |
| `+5m` | `negative` | 57 | 51 | +0.0038% | **`+0.0289%`** | +0.0015% |
| `+15m` | `positive` | 59 | 48 | -0.0235% | **`-0.0103%`** | -0.0192% |
| `+15m` | `neutral` | 72 | 66 | -0.0444% | **`+0.0019%`** | -0.0251% |
| `+15m` | `negative` | 57 | 51 | +0.0393% | **`+0.0208%`** | -0.0022% |
| `+30m` | `positive` | 57 | 46 | -0.0911% | **`-0.0480%`** | +0.0037% |
| `+30m` | `neutral` | 71 | 65 | -0.0800% | **`+0.0007%`** | +0.0094% |
| `+30m` | `negative` | 56 | 50 | -0.0277% | **`-0.0257%`** | -0.0096% |
| `+60m` | `positive` | 57 | 46 | -0.1841% | **`-0.0220%`** | -0.0025% |
| `+60m` | `neutral` | 71 | 65 | -0.1395% | **`-0.0044%`** | +0.0058% |
| `+60m` | `negative` | 56 | 50 | -0.0361% | **`-0.0659%`** | -0.0424% |

## 6. Kiểm định thống kê cấp bài báo & Hiệu chỉnh đa kiểm định Holm

| Kiểm định | Số bài ($N$) | Giá trị thống kê | $p$-value gốc | $p$-value Holm | Kết luận ở mức 5% |
| :--- | ---: | ---: | ---: | ---: | :--- |
| Spearman net_sentiment vs R(+5m) [cấp bài báo] | 245 | `+0.0016` | `0.9798` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman |net_sentiment| vs |R(+5m)| [cấp bài báo] | 245 | `-0.0512` | `0.4245` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Kruskal-Wallis 3 nhóm sentiment trên R(+5m) [cấp bài báo] | 245 | `+0.0720` | `0.9646` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman net_sentiment vs R(+15m) [cấp bài báo] | 244 | `+0.0090` | `0.8882` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman |net_sentiment| vs |R(+15m)| [cấp bài báo] | 244 | `-0.0572` | `0.3733` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Kruskal-Wallis 3 nhóm sentiment trên R(+15m) [cấp bài báo] | 244 | `+0.2945` | `0.8631` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman net_sentiment vs R(+30m) [cấp bài báo] | 245 | `-0.0253` | `0.6939` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman |net_sentiment| vs |R(+30m)| [cấp bài báo] | 245 | `-0.1061` | `0.0977` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Kruskal-Wallis 3 nhóm sentiment trên R(+30m) [cấp bài báo] | 245 | `+0.8013` | `0.6699` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman net_sentiment vs R(+60m) [cấp bài báo] | 243 | `-0.1023` | `0.1118` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman |net_sentiment| vs |R(+60m)| [cấp bài báo] | 243 | `-0.1160` | `0.0712` | `0.9256` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Kruskal-Wallis 3 nhóm sentiment trên R(+60m) [cấp bài báo] | 243 | `+2.8401` | `0.2417` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman nhóm độ tin cậy cao (>=0.80) trên R(+15m) [cấp bài báo] | 161 | `+0.0797` | `0.3149` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |

## 7. Kiểm tra độ nhạy (Sensitivity Analysis trên mốc chính `+15 phút`)

| Cấu hình kiểm tra độ nhạy | Cặp (`+15m`) | Bài duy nhất | Chênh lệch `Pos − Neg` (%) | 95% CI Bootstrap |
| :--- | ---: | ---: | ---: | :--- |
| Chính: text-verified, max_lag=300s | 303 | 244 | `-0.0021%` | `[-0.1078%, +0.1015%]` |
| Độ nhạy 1: siết max_lag=120s | 301 | 243 | `-0.0021%` | `[-0.1078%, +0.1015%]` |
| Độ nhạy 2: loại sự kiện chồng lấn < 60 phút cùng coin | 264 | 213 | `-0.0364%` | `[-0.1444%, +0.0689%]` |
| Độ nhạy 3: bao gồm cả tin gắn qua RSS tag-hint | 333 | 261 | `+0.0019%` | `[-0.1005%, +0.1026%]` |

## 8. Biểu đồ xuất kèm
- `docs/evidence/price_impact_boxplot.png` (Phân phối $R(h)$)
- `docs/evidence/sentiment_volatility_scatter.png` (Tương quan & biên độ $|R(h)|$)
- `docs/evidence/event_study_car_curve.png` (Đường lợi suất tích lũy thô & CAR vượt BTC `[-30m → +60m]`)
- Dữ liệu JSON động: `docs/evidence/nv14_event_study_results.json`
