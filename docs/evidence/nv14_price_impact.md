# NV 14 — Khảo sát định lượng biến động giá, biên độ dao động & khối lượng sau tin tức

- **Thời điểm thống kê**: `2026-12-19 07:13:56 UTC`
- **Nguồn dữ liệu**: `app.db` (`5,268` nến 1 phút, `300` cặp tin–coin)

> **Lưu ý phương pháp luận**: Báo cáo này chỉ trình bày **mối liên hệ thống kê thực nghiệm quan sát được** giữa điểm cảm xúc FinBERT và biến động giá/khối lượng ngắn hạn (`+5`, `+15`, `+30` phút), **tuyệt đối không kết luận quan hệ nhân quả** (giá crypto chịu tác động đồng thời của thanh khoản sổ lệnh, đòn bẩy phái sinh, độ trễ xuất bản RSS so với tin on-chain, và yếu tố vĩ mô).

## 1. Độ phủ mẫu theo từng đồng coin

| Đồng coin | Tổng số tin ghi nhận | Khớp giá gốc ($t_0$) | Đủ mẫu `+5m` | Đủ mẫu `+15m` | Đủ mẫu `+30m` | Đánh giá độ đủ dữ liệu |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| `BTC` | 95 | 16 | 16 | 16 | 14 | Đủ mẫu bước đầu |
| `ETH` | 59 | 13 | 13 | 13 | 13 | Đủ mẫu bước đầu |
| `SOL` | 50 | 12 | 12 | 12 | 12 | Đủ mẫu bước đầu |
| `XRP` | 48 | 11 | 11 | 11 | 11 | Đủ mẫu bước đầu |
| `HYPE` | 48 | 7 | 7 | 7 | 7 | Đủ mẫu bước đầu |

## 2. Tỷ suất biến động giá có hướng (`Return %`) theo nhãn Sentiment

| Khung sau tin | Nhãn Sentiment | Số mẫu khớp ($N$) | Trung bình (%) | Trung vị (%) | Độ lệch chuẩn (%) | Tỷ lệ nến tăng (%) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `+5 phút` | `positive` | 8 | -0.0062% | -0.0720% | 0.1965% | 25.0% |
| `+5 phút` | `neutral` | 24 | -0.0474% | -0.0315% | 0.1639% | 33.3% |
| `+5 phút` | `negative` | 27 | -0.0212% | +0.0028% | 0.1793% | 51.9% |
| `+15 phút` | `positive` | 8 | +0.1730% | +0.1971% | 0.2119% | 62.5% |
| `+15 phút` | `neutral` | 24 | -0.1533% | -0.1839% | 0.2390% | 20.8% |
| `+15 phút` | `negative` | 27 | +0.0218% | -0.0440% | 0.3168% | 40.7% |
| `+30 phút` | `positive` | 7 | +0.0021% | +0.0774% | 0.3995% | 57.1% |
| `+30 phút` | `neutral` | 24 | -0.1401% | -0.1830% | 0.4453% | 33.3% |
| `+30 phút` | `negative` | 26 | +0.0074% | -0.0380% | 0.3927% | 42.3% |

## 3. Biên độ biến động tuyệt đối (`|Return %|`), Đột biến Khối lượng & Phân tầng Độ tin cậy

| Nhóm tin tức | Số mẫu (`+15m`) | Trung bình `|Ret +5m|` | Trung bình `|Ret +15m|` | Trung bình `|Ret +30m|` | Trung vị tỷ lệ Volume (`15m sau / 15m trước`) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Tin mang cảm xúc (`positive` + `negative`) | 35 | 0.1392% | 0.2222% | 0.3084% | `0.57x` (N=1) |
| Tin trung lập (`neutral`) | 24 | 0.1366% | 0.2371% | 0.3750% | `2.08x` (N=7) |
| Độ tin cậy FinBERT cao (`p_max >= 0.80`) | 40 | 0.1369% | 0.2243% | 0.3891% | `1.35x` (N=8) |
| Độ tin cậy FinBERT vừa/thấp (`p_max < 0.80`) | 19 | 0.1408% | 0.2365% | 0.2311% | — |

## 4. Hệ số tương quan hạng Spearman ($\rho$) giữa Điểm Sentiment ròng (`p_pos - p_neg`) và Giá

| Tập mẫu khảo sát | Khung thời gian | Số mẫu ($N$) | Hệ số Spearman $\rho$ | Giá trị $p$-value | Nhận xét thống kê |
| :--- | :--- | ---: | ---: | ---: | :--- |
| Toàn bộ sự kiện khớp giá | `+5 phút` | 59 | `-0.1742` | `0.1870` | Tương quan yếu / nhiễu cao ($p \ge 0.05$) |
| Toàn bộ sự kiện khớp giá | `+15 phút` | 59 | `-0.0880` | `0.5076` | Tương quan yếu / nhiễu cao ($p \ge 0.05$) |
| Toàn bộ sự kiện khớp giá | `+30 phút` | 57 | `-0.1521` | `0.2587` | Tương quan yếu / nhiễu cao ($p \ge 0.05$) |
| Riêng nhóm tin Độ tin cậy cao (`>= 0.80`) | `+5 phút` | 40 | `+0.0323` | `0.8432` | Tương quan yếu / nhiễu cao ($p \ge 0.05$) |
| Riêng nhóm tin Độ tin cậy cao (`>= 0.80`) | `+15 phút` | 40 | `+0.1106` | `0.4971` | Tương quan yếu / nhiễu cao ($p \ge 0.05$) |
| Riêng nhóm tin Độ tin cậy cao (`>= 0.80`) | `+30 phút` | 38 | `+0.0616` | `0.7132` | Tương quan yếu / nhiễu cao ($p \ge 0.05$) |

## 5. Biểu đồ thực nghiệm

- Phân phối biến động có hướng: `price_impact_boxplot.png`.
- Tương quan điểm Sentiment ròng & biên độ dao động tuyệt đối: `sentiment_volatility_scatter.png`.
