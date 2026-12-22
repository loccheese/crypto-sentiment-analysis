# Thực nghiệm đối chứng dự báo xu hướng giá (+15 phút) theo thời gian

- **Thời điểm chạy**: `2026-12-22 05:56:05 UTC`
- **Tập mẫu không chồng lấn (`>= 30 phút` cùng coin, zero-look-ahead)**: `286` sự kiện (`Train: 200` từ `2026-06-22T11:39:19Z -> 2026-12-15T15:54:09Z` | `Test độc lập: 86` từ `2026-12-15T17:15:36Z -> 2026-12-21T15:57:35Z`).
- **Lưu ý cỡ mẫu**: Đạt ngưỡng tối thiểu 30 quan sát kiểm tra độc lập. Không mở rộng sang LSTM do dữ liệu ngắn hạn.

| Mô hình đối chứng | Accuracy | Balanced Acc | F1 (Lớp Tăng) | ROC-AUC |
| :--- | ---: | ---: | ---: | ---: |
| 0. Baseline (Lớp phổ biến nhất) | `48.84%` | `50.00%` | `0.0000` | `0.5000` |
| 1. Logistic Regression A (Giá + Khối lượng) | `47.67%` | `48.48%` | `0.2105` | `0.4702` |
| 2. Logistic Regression B (Giá + KL + Sentiment) | `44.19%` | `44.70%` | `0.2941` | `0.4291` |
| 3. Random Forest (Giá + KL + Sentiment) | `48.84%` | `48.86%` | `0.4884` | `0.4648` |
