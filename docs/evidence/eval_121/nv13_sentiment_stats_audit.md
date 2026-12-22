# Kiểm toán Thống kê Mô hình Sentiment (Khoảng tin cậy 95%, McNemar, Tác động Summary & Bao phủ Độ tin cậy)

- **Thời điểm chạy**: `2026-12-22 17:39:43 UTC` · **Tập dữ liệu**: `104` bài báo RSS thực tế.

## 1. Khoảng tin cậy 95% cho Accuracy & Macro-F1 và Tỷ lệ bao phủ nhóm `confidence >= 0.80`

| Cấu hình mô hình | Accuracy | 95% CI Wilson (Acc) | Macro-F1 | 95% CI Bootstrap (F1) | Bao phủ `conf >= 0.80` | Acc nhóm `conf >= 0.80` | Acc nhóm `conf < 0.80` |
| :--- | ---: | :--- | ---: | :--- | ---: | ---: | ---: |
| **VADER (headline+summary)** | `43.27%` | `[34.2%, 52.9%]` | `0.4071` | `[0.3123, 0.4974]` | `14/104` (`13.5%`) | **50.00%** | 42.22% |
| **FinBERT (headline only)** | `56.73%` | `[47.1%, 65.8%]` | `0.5476` | `[0.4426, 0.6473]` | `75/104` (`72.1%`) | **61.33%** | 44.83% |
| **FinBERT (headline+summary)** | `61.54%` | `[51.9%, 70.3%]` | `0.6141` | `[0.5114, 0.7091]` | `61/104` (`58.7%`) | **68.85%** | 51.16% |
| **CryptoBERT (headline+summary)** | `39.42%` | `[30.6%, 49.0%]` | `0.3099` | `[0.2194, 0.4045]` | `13/104` (`12.5%`) | **15.38%** | 42.86% |

## 2. Kiểm định McNemar ghép cặp (Exact two-sided binomial trên các ca bất đồng)

| Cặp mô hình so sánh (`A` vs `B`) | Cả 2 đúng | `A` đúng / `B` sai (`b`) | `A` sai / `B` đúng (`c`) | Cả 2 sai | `p`-value (Exact) | Kết luận (5%) |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| `FinBERT (headline+summary)` vs `FinBERT (headline only)` | 48 | **16** | 11 | 29 | **`0.442068`** | Chưa đủ bằng chứng khác biệt (p >= 0.05) |
| `FinBERT (headline+summary)` vs `CryptoBERT (headline+summary)` | 25 | **39** | 16 | 24 | **`0.002667`** | A vượt trội có ý nghĩa thống kê (p < 0.05) |
| `FinBERT (headline+summary)` vs `VADER (headline+summary)` | 28 | **36** | 17 | 23 | **`0.012660`** | A vượt trội có ý nghĩa thống kê (p < 0.05) |

## 3. Phân tích định lượng tác động của `summary` lên FinBERT
- Tổng số bài có `summary` gốc: `104/104`.
- Số bài thay đổi nhãn dự đoán khi thêm `summary`: **`30/104`**.
- Số bài **sửa đúng** (`Sai -> Đúng`): **`+16`** bài.
- Số bài **bị lệch ngược** (`Đúng -> Sai`): **`-11`** bài.
- **Lợi ích ròng**: **`+5` bài (`+4.81` điểm phần trăm Accuracy)**.
