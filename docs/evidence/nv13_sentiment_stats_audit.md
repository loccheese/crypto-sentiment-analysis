# Kiểm toán Thống kê Mô hình Sentiment (Khoảng tin cậy 95%, McNemar, Tác động Summary & Bao phủ Độ tin cậy)

- **Thời điểm chạy**: `2026-12-22 03:56:21 UTC` · **Tập dữ liệu**: `50` bài báo RSS thực tế (giữ nguyên bộ 50 bài chuẩn).

## 1. Khoảng tin cậy 95% cho Accuracy & Macro-F1 và Tỷ lệ bao phủ nhóm `confidence >= 0.80`

| Cấu hình mô hình | Accuracy | 95% CI Wilson (Acc) | Macro-F1 | 95% CI Bootstrap (F1) | Bao phủ `conf >= 0.80` | Acc nhóm `conf >= 0.80` | Acc nhóm `conf < 0.80` |
| :--- | ---: | :--- | ---: | :--- | ---: | ---: | ---: |
| **VADER (headline+summary)** | `42.00%` | `[29.4%, 55.8%]` | `0.3848` | `[0.2558, 0.5250]` | `3/50` (`6.0%`) | **66.67%** | 40.43% |
| **FinBERT (headline only)** | `54.00%` | `[40.4%, 67.0%]` | `0.5399` | `[0.3897, 0.6787]` | `32/50` (`64.0%`) | **59.38%** | 44.44% |
| **FinBERT (headline+summary)** | `80.00%` | `[67.0%, 88.8%]` | `0.8032` | `[0.6793, 0.9018]` | `39/50` (`78.0%`) | **87.18%** | 54.55% |
| **CryptoBERT (headline+summary)** | `48.00%` | `[34.8%, 61.5%]` | `0.4472` | `[0.2995, 0.5772]` | `10/50` (`20.0%`) | **40.00%** | 50.00% |

## 2. Kiểm định McNemar ghép cặp (Exact two-sided binomial trên các ca bất đồng)

| Cặp mô hình so sánh (`A` vs `B`) | Cả 2 đúng | `A` đúng / `B` sai (`b`) | `A` sai / `B` đúng (`c`) | Cả 2 sai | `p`-value (Exact) | Kết luận (5%) |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| `FinBERT (headline+summary)` vs `FinBERT (headline only)` | 24 | **16** | 3 | 7 | **`0.004425`** | A vượt trội có ý nghĩa thống kê (p < 0.05) |
| `FinBERT (headline+summary)` vs `CryptoBERT (headline+summary)` | 20 | **20** | 4 | 6 | **`0.001544`** | A vượt trội có ý nghĩa thống kê (p < 0.05) |
| `FinBERT (headline+summary)` vs `VADER (headline+summary)` | 18 | **22** | 3 | 7 | **`0.000157`** | A vượt trội có ý nghĩa thống kê (p < 0.05) |

## 3. Phân tích định lượng tác động của `summary` lên FinBERT
- Tổng số bài có `summary` gốc: `50/50`.
- Số bài thay đổi nhãn dự đoán khi thêm `summary`: **`22/50`**.
- Số bài **sửa đúng** (`Sai -> Đúng`): **`+16`** bài.
- Số bài **bị lệch ngược** (`Đúng -> Sai`): **`-3`** bài.
- **Lợi ích ròng**: **`+13` bài (`+26.00` điểm phần trăm Accuracy)**.
