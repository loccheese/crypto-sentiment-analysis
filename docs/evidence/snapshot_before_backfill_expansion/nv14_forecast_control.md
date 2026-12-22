# Thực nghiệm đối chứng dự báo xu hướng giá (+15 phút) theo thời gian

- **Thời điểm chạy**: `2026-12-22 03:29:27 UTC`
- **Tập mẫu không chồng lấn (`>= 30 phút` cùng coin, zero-look-ahead)**: `83` sự kiện (`Train: 58` từ `2026-12-13T07:07:00Z -> 2026-12-20T06:34:21Z` | `Test độc lập: 25` từ `2026-12-20T09:05:00Z -> 2026-12-21T15:57:35Z`).
- **Lưu ý cỡ mẫu**: Cỡ mẫu tập kiểm tra độc lập nhỏ (< 30 sự kiện), kết quả chỉ mang tính thăm dò kiểm chứng quy trình đối chứng có/không có sentiment theo thời gian. Không mở rộng sang LSTM do dữ liệu ngắn hạn.

| Mô hình đối chứng | Accuracy | Balanced Acc | F1 (Lớp Tăng) | ROC-AUC |
| :--- | ---: | ---: | ---: | ---: |
| 0. Baseline (Lớp phổ biến nhất) | `40.00%` | `50.00%` | `0.5714` | `0.5000` |
| 1. Logistic Regression A (Giá + Khối lượng) | `44.00%` | `50.00%` | `0.5333` | `0.5533` |
| 2. Logistic Regression B (Giá + KL + Sentiment) | `52.00%` | `55.00%` | `0.5385` | `0.5067` |
| 3. Random Forest (Giá + KL + Sentiment) | `44.00%` | `46.67%` | `0.4615` | `0.4800` |
