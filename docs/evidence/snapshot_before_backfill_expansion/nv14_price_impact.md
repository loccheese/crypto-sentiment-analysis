# NV 14 — Nghiên cứu sự kiện (Event Study) & Phân tích định lượng RQ1–RQ5

- **Thời điểm thống kê**: `2026-12-22 03:29:21 UTC`
- **Quy tắc ghép giá (Zero-Look-Ahead dùng chung Dashboard)**: giữ nguyên `published_at` UTC, chỉ chọn nến 1 phút đã đóng có `candle_end <= published_at + h` (`max_lag <= 300s`), loại nến vắt qua `published_at` khỏi cả hai phía của Volume Ratio (`±15 phút`, `min_bars >= 5`).
- **Quy mô dữ liệu**: `17,594` nến 1 phút Kraken; `265` bài báo duy nhất (`338` cặp bài–coin gốc) → mẫu chính nhắc coin trực tiếp trong văn bản (`text_verified`): **`248` bài duy nhất (`307` cặp bài–coin)**.

> **Nguyên tắc khoa học**: Báo cáo chỉ trình bày mối liên hệ thống kê quan sát được, **tuyệt đối không kết luận quan hệ nhân quả**. Mọi kiểm định sử dụng cấp bài báo hoặc Bootstrap phân cụm theo `news_key` nhằm tránh vi phạm giả định độc lập trên tin đa coin.

## 1. RQ4 — Độ phủ mẫu & phân tách theo từng đồng coin (Số bài duy nhất vs Số cặp)

| Coin | Bài duy nhất | Cặp bài–coin | Khớp `+5m` | Khớp `+15m` | Khớp `+30m` | Khớp `+60m` | Đủ `Vol Ratio ±15m` | TB `R(+15m)` | TB `|R(+15m)|` | Phân loại cỡ mẫu |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `BTC` | 115 | 115 | 61 | 61 | 60 | 47 | 49 | -0.0441% | 0.2066% | Đạt ngưỡng tối thiểu (N>=30) |
| `ETH` | 66 | 66 | 35 | 35 | 35 | 28 | 28 | -0.0260% | 0.1909% | Đạt ngưỡng tối thiểu (N>=30) |
| `SOL` | 44 | 44 | 11 | 11 | 11 | 8 | 8 | -0.0310% | 0.2837% | Thăm dò (N=11 < 30) |
| `XRP` | 41 | 41 | 12 | 12 | 12 | 7 | 7 | -0.1569% | 0.2045% | Thăm dò (N=12 < 30) |
| `HYPE` | 41 | 41 | 6 | 6 | 6 | 5 | 5 | +0.0405% | 0.3893% | Thăm dò (N=6 < 30) |

## 2. RQ1 — Lợi suất có hướng $R(h)$ theo nhãn Sentiment & Chênh lệch `Positive − Negative` (Bootstrap phân cụm theo bài báo)

| Mốc $h$ | Nhãn | Cặp ($N$) | Bài duy nhất | TB (%) | Trung vị (%) | Độ lệch chuẩn (%) | Tỷ lệ tăng (%) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `+5m` | `positive` | 24 | 21 | -0.0087% | -0.0179% | 0.1568% | 37.5% |
| `+5m` | `neutral` | 43 | 38 | -0.0496% | -0.0327% | 0.2631% | 44.2% |
| `+5m` | `negative` | 58 | 50 | -0.0520% | -0.0398% | 0.1453% | 32.8% |
| `+15m` | `positive` | 24 | 21 | +0.0547% | +0.0359% | 0.2307% | 58.3% |
| `+15m` | `neutral` | 43 | 38 | -0.1151% | -0.0754% | 0.3569% | 39.5% |
| `+15m` | `negative` | 58 | 50 | -0.0335% | -0.0416% | 0.2568% | 41.4% |
| `+30m` | `positive` | 23 | 20 | +0.0054% | -0.0287% | 0.2903% | 43.5% |
| `+30m` | `neutral` | 43 | 38 | -0.1565% | -0.1828% | 0.4314% | 30.2% |
| `+30m` | `negative` | 58 | 50 | -0.0502% | -0.0600% | 0.3715% | 43.1% |
| `+60m` | `positive` | 21 | 18 | +0.1879% | +0.0647% | 0.8375% | 57.1% |
| `+60m` | `neutral` | 35 | 32 | -0.2731% | -0.2341% | 0.5637% | 31.4% |
| `+60m` | `negative` | 39 | 33 | +0.0086% | -0.0182% | 0.7651% | 48.7% |

**Chênh lệch `Positive − Negative` (Bootstrap phân cụm theo bài báo, 95% CI):**

- **`+5 phút`**: chênh lệch = `+0.0503%`, 95% CI = `[-0.0305%, +0.1331%]` (`N_pos=21`, `N_neg=50` bài).
- **`+15 phút`**: chênh lệch = `+0.1236%`, 95% CI = `[+0.0025%, +0.2481%]` (`N_pos=21`, `N_neg=50` bài).
- **`+30 phút`**: chênh lệch = `+0.1044%`, 95% CI = `[-0.0599%, +0.2798%]` (`N_pos=20`, `N_neg=50` bài).
- **`+60 phút`**: chênh lệch = `+0.1286%`, 95% CI = `[-0.2749%, +0.5802%]` (`N_pos=18`, `N_neg=33` bài).

## 3. RQ2 — Độ mạnh cảm xúc (`|p_pos − p_neg|`) và Biên độ dao động tuyệt đối `|R(h)|`

| Nhóm tin | Cặp (`+15m`) | Bài (`+15m`) | TB `|R+5m|` | TB `|R+15m|` | TB `|R+30m|` | TB `|R+60m|` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Cảm xúc mạnh (`|p_pos - p_neg| >= 0.60`) | 71 | 60 | 0.1232% | 0.1922% | 0.2719% | 0.5334% |
| Cảm xúc yếu / trung tính (`|p_pos - p_neg| < 0.60`) | 54 | 49 | 0.1616% | 0.2509% | 0.3391% | 0.5009% |
| Nhãn cảm xúc (`positive` + `negative`) | 82 | 71 | 0.1168% | 0.1893% | 0.2612% | 0.5501% |
| Nhãn trung lập (`neutral`) | 43 | 38 | 0.1836% | 0.2716% | 0.3764% | 0.4639% |
| Độ tin cậy cao (`p_max >= 0.80`) | 82 | 71 | 0.1267% | 0.2030% | 0.2984% | 0.4887% |
| Độ tin cậy vừa/thấp (`p_max < 0.80`) | 43 | 38 | 0.1647% | 0.2453% | 0.3063% | 0.5767% |

## 4. RQ3 — Biến động Khối lượng theo cặp trước/sau 15 phút (loại nến vắt qua $t_0$)

- **Lý do loại mẫu Volume Ratio**: `{'insufficient_pre_bars': 210}`.

| Nhóm khảo sát | Cặp hợp lệ | Bài duy nhất | Trung vị `VR` | 95% CI Trung vị (Bootstrap) | TB `VR` | Tỷ lệ `VR > 1` |
| :--- | ---: | ---: | ---: | :--- | ---: | ---: |
| Toàn bộ mẫu hợp lệ | 97 | 85 | `1.10x` | [0.93x, 1.52x] | 1.71x | 55.7% |
| Tin mang cảm xúc (`positive` + `negative`) | 62 | 53 | `1.20x` | [0.96x, 1.56x] | 1.57x | 61.3% |
| Tin trung lập (`neutral`) | 35 | 32 | `0.81x` | [0.64x, 2.34x] | 1.94x | 45.7% |
| Độ tin cậy cao (`p_max >= 0.80`) | 64 | 55 | `1.06x` | [0.92x, 1.50x] | 1.73x | 54.7% |

## 5. RQ5 — Lợi suất vượt BTC ($AR_i = R_{\text{coin}} - R_{\text{BTC}}$) trên nhóm Altcoin (`ETH, SOL, XRP, HYPE`)

*(Hạn chế: BTC là đại diện thanh khoản lớn nhất thị trường nhưng cũng chịu tác động trực tiếp từ tin vĩ mô chung của ngành, nên $AR_i$ phản ánh phần vượt trội tương đối so với BTC chứ không loại trừ hoàn toàn yếu tố thị trường.)*

| Mốc $h$ | Nhãn | Cặp ghép được | Bài duy nhất | TB Lợi suất thô $R_i$ | TB Lợi suất vượt BTC ($AR_i$) | Trung vị $AR_i$ |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `+5m` | `positive` | 8 | 7 | -0.0367% | **`+0.0190%`** | -0.0003% |
| `+5m` | `neutral` | 12 | 9 | -0.0755% | **`-0.0269%`** | -0.0359% |
| `+5m` | `negative` | 20 | 18 | -0.0528% | **`+0.0096%`** | -0.0038% |
| `+15m` | `positive` | 8 | 7 | -0.0749% | **`-0.0255%`** | -0.0183% |
| `+15m` | `neutral` | 12 | 9 | -0.0664% | **`+0.0285%`** | +0.0280% |
| `+15m` | `negative` | 20 | 18 | -0.0268% | **`-0.0562%`** | -0.0535% |
| `+30m` | `positive` | 8 | 7 | -0.1651% | **`-0.0662%`** | +0.0187% |
| `+30m` | `neutral` | 12 | 9 | -0.1433% | **`+0.0128%`** | -0.0782% |
| `+30m` | `negative` | 20 | 18 | -0.1000% | **`-0.0958%`** | -0.0898% |
| `+60m` | `positive` | 6 | 6 | -0.2880% | **`-0.0968%`** | +0.0626% |
| `+60m` | `neutral` | 10 | 8 | -0.2613% | **`-0.0823%`** | -0.0145% |
| `+60m` | `negative` | 17 | 16 | +0.0298% | **`-0.0694%`** | -0.1375% |

## 6. Kiểm định thống kê cấp bài báo & Hiệu chỉnh đa kiểm định Holm

| Kiểm định | Số bài ($N$) | Giá trị thống kê | $p$-value gốc | $p$-value Holm | Kết luận ở mức 5% |
| :--- | ---: | ---: | ---: | ---: | :--- |
| Spearman net_sentiment vs R(+5m) [cấp bài báo] | 109 | `+0.0697` | `0.4714` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman |net_sentiment| vs |R(+5m)| [cấp bài báo] | 109 | `+0.0077` | `0.9370` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Kruskal-Wallis 3 nhóm sentiment trên R(+5m) [cấp bài báo] | 109 | `+0.6775` | `0.7126` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman net_sentiment vs R(+15m) [cấp bài báo] | 109 | `+0.1529` | `0.1126` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman |net_sentiment| vs |R(+15m)| [cấp bài báo] | 109 | `+0.0122` | `0.9001` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Kruskal-Wallis 3 nhóm sentiment trên R(+15m) [cấp bài báo] | 109 | `+4.6016` | `0.1002` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman net_sentiment vs R(+30m) [cấp bài báo] | 108 | `+0.0266` | `0.7846` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman |net_sentiment| vs |R(+30m)| [cấp bài báo] | 108 | `-0.1326` | `0.1712` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Kruskal-Wallis 3 nhóm sentiment trên R(+30m) [cấp bài báo] | 108 | `+4.2310` | `0.1206` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman net_sentiment vs R(+60m) [cấp bài báo] | 83 | `+0.0224` | `0.8407` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman |net_sentiment| vs |R(+60m)| [cấp bài báo] | 83 | `-0.0117` | `0.9162` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Kruskal-Wallis 3 nhóm sentiment trên R(+60m) [cấp bài báo] | 83 | `+3.0860` | `0.2137` | `1.0000` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |
| Spearman nhóm độ tin cậy cao (>=0.80) trên R(+15m) [cấp bài báo] | 71 | `+0.2788` | `0.0185` | `0.2405` | Chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại (p >= 0.05) |

## 7. Kiểm tra độ nhạy (Sensitivity Analysis trên mốc chính `+15 phút`)

| Cấu hình kiểm tra độ nhạy | Cặp (`+15m`) | Bài duy nhất | Chênh lệch `Pos − Neg` (%) | 95% CI Bootstrap |
| :--- | ---: | ---: | ---: | :--- |
| Chính: text-verified, max_lag=300s | 125 | 109 | `+0.1236%` | `[+0.0025%, +0.2481%]` |
| Độ nhạy 1: siết max_lag=120s | 124 | 109 | `+0.1236%` | `[+0.0025%, +0.2481%]` |
| Độ nhạy 2: loại sự kiện chồng lấn < 60 phút cùng coin | 93 | 83 | `+0.0977%` | `[-0.0356%, +0.2375%]` |
| Độ nhạy 3: bao gồm cả tin gắn qua RSS tag-hint | 135 | 116 | `+0.1246%` | `[+0.0011%, +0.2478%]` |

## 8. Biểu đồ xuất kèm
- `docs/evidence/price_impact_boxplot.png` (Phân phối $R(h)$)
- `docs/evidence/sentiment_volatility_scatter.png` (Tương quan & biên độ $|R(h)|$)
- `docs/evidence/event_study_car_curve.png` (Đường lợi suất tích lũy thô & CAR vượt BTC `[-30m → +60m]`)
- Dữ liệu JSON động: `docs/evidence/nv14_event_study_results.json`
