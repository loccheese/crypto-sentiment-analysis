# dashboard

Streamlit + Plotly (`src/dashboard/app.py` + `src/dashboard/queries.py`), chỉ đọc SQLite (`mode=ro`, `PRAGMA query_only=ON`).

## Đã hoàn thành
- [x] Bộ chọn 5 coin (`BTC`, `ETH`, `SOL`, `XRP`, `HYPE`)
- [x] Đủ 6 khung nến: `1s`, `5s`, `1m` (từ Flink) và `5m`, `15m`, `1h` (ghép chính xác từ nến `1m`, không tạo nến giả)
- [x] Biểu đồ Plotly 3 tầng đồng trục thời gian: **Candlestick OHLC + điểm tin tức**, **Khối lượng giao dịch**, và **Điểm Sentiment tổng hợp FinBERT** (`p_positive - p_negative`)
- [x] Hệ thống cảnh báo thông minh (dữ liệu chậm cập nhật, biến động giá mạnh, đột biến khối lượng, tin tức cảm xúc mạnh độ tin cậy $\ge 85\%$)
- [x] Danh sách tin kèm nhãn sentiment, điểm tin cậy và link gốc
- [x] Ghi rõ thời điểm cập nhật gần nhất; tự làm mới bằng `st.fragment(run_every=...)`
- [x] Lưu UTC, hiển thị giờ Việt Nam (`UTC+7`)
- [x] Khoảng không có tin: hiển thị `"Thiếu dữ liệu"`, không gán trung lập hay điểm `0`
