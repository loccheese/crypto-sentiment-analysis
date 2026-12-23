# dashboard

`app.py` (giao diện Streamlit), `queries.py` (truy vấn, chỉ báo, dữ liệu biểu đồ) và `tv_chart/` (component vẽ bằng TradingView Lightweight Charts, giấy phép Apache-2.0).

- SQLite chỉ mở ở chế độ đọc (`mode=ro`, `PRAGMA query_only=ON`), giờ lưu theo UTC và hiển thị theo giờ Việt Nam (UTC+7).
- 9 khung nến `1d/4h/1h/30m/15m/5m/1m/5s/1s`. Khung `1s`, `5s` là nến của Flink. Từ `1m` trở lên lấy nến đầy đủ từ Kraken (tối đa 720 nến), cây nến đang chạy được cập nhật bằng nến `1s` của Flink; khi mất mạng thì ghép từ nến `1m` trong SQLite, không tạo nến giả.
- Chỉ báo: EMA, SMA, Bollinger, VWAP, RSI, MACD. Công cụ vẽ: đường ngang, xu hướng, Fibonacci (lưu trên trình duyệt).
- Khoảng không có tin hiển thị "Thiếu dữ liệu", không gán trung lập hay điểm `0`.
- Tab Volatility Forecast cần `src/analytics/volatility_now.joblib`; tạo lại bằng `experiments/train_volatility_now.py`.
