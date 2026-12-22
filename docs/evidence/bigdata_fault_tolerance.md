# Kết quả kiểm thử khả năng chịu lỗi & phục hồi hệ thống (Mục 4)

- **Thời điểm chạy**: `2026-12-22 03:22:48 UTC` (chạy trên môi trường cô lập, không ảnh hưởng dữ liệu thật).
- **Kết quả tổng thể**: **`6/6` kịch bản ĐẠT (PASS)**.

| Mã | Kịch bản chịu lỗi | Thời gian xử lý/phục hồi | Mất / Trùng | Kết quả | Chi tiết kiểm chứng |
| :--- | :--- | ---: | :---: | :---: | :--- |
| `FT1` | Tạm dừng & khởi động lại Broker (Backlog 1.500 bản ghi) | `38.31 ms` | `0 / 0` | **PASS** | Offset byte giữ nguyên trong suốt thời gian broker tắt; khi bật lại gửi bù đủ 1.500/1.500 bản ghi (tổng 2.000/2.000 duy nhất). |
| `FT2` | Sập nguồn giữa lúc ghi dòng JSONL (dòng hỏng nửa chừng) | `27.88 ms` | `0 / 0` | **PASS** | Bỏ qua an toàn dòng JSON hỏng và tiếp tục xử lý đầy đủ 2/2 bản ghi hợp lệ xung quanh. |
| `FT3` | Phát lại giao dịch trùng lặp gấp 3 lần (9 dòng -> 3 giao dịch duy nhất) | `5.81 ms` | `0 / 0` | **PASS** | Khử trùng 6/6 bản sao theo (symbol, trade_id); giữ nguyên trade_count=3 và volume=1.500000 BTC (0 sai lệch OHLCV). |
| `FT4` | Giao dịch đến muộn quanh ngưỡng Watermark 5 giây | `0.02 ms` | `0 / 0` | **PASS** | Giao dịch trễ 3s được chấp nhận; 2 giao dịch trễ > 5s (5,001s và 8s) bị loại đúng quy tắc watermark `INTERVAL '5' SECOND`. |
| `FT5` | Tin RSS trùng lặp qua nhiều feed & nhiều lượt quét liên tiếp | `9.86 ms` | `0 / 0` | **PASS** | Lượt 1 gộp coin từ 2 feed thành 3 bản ghi duy nhất; lượt 2 thêm 0 bản ghi trùng. |
| `FT6` | Khởi động lại SQLite Writer + phát lại bản trùng & bản cũ (`updated_at` cũ hơn) | `53.97 ms` | `0 / 0` | **PASS** | Giữ đúng 1 bản ghi tin & 2 liên kết coin sau khởi động lại; bản cũ bị từ chối ghi đè. |
