# Kiểm thử Khả năng Phục hồi TRỰC TIẾP trên Docker (Redpanda + Apache Flink 1.20)

- **Thời điểm thực nghiệm**: `2026-12-22 04:23:22 UTC`
- **Kết quả tích hợp thực tế**: **`5/5 PASS`** (tách biệt hoàn toàn với 6/6 kiểm thử mô phỏng thành phần cục bộ tại `bigdata_fault_tolerance.md`).

| Mã | Kịch bản sự cố trực tiếp trên Container | Kết quả | Thời gian phục hồi | Mất / Trùng | Bằng chứng thực đo |
| :--- | :--- | :--- | ---: | :--- | :--- |
| `FT_LIVE_1` | Gửi giao dịch trùng lặp gấp 3 lần (90 bản tin -> 30 giao dịch duy nhất) qua Redpanda + Flink sống | `PASS` | `0.82 s` | `0 / 0` | Flink trades_unique khử trùng thành công: trade_count=30 (kỳ vọng 30), volume=3 BTC (kỳ vọng 3). |
| `FT_LIVE_2` | Giao dịch đến muộn quá ngưỡng Watermark 5 giây trên Flink sống (trễ 8 giây) | `PASS` | `2.79 s` | `0 / 0` | Nến tại cửa sổ gốc giữ đúng trade_count=1, high=1500 (giao dịch trễ 8s giá 9999 bị Flink loại bỏ đúng quy tắc watermark 5s). |
| `FT_LIVE_3` | Khởi động lại container Apache Flink TaskManager & kiểm tra phục hồi Checkpoint | `PASS` | `26.53 s` | `0 / 0` | Checkpoints hoàn tất trước restart=8; job phục hồi RUNNING=True sau 26.53s; nến SOL sau restart khớp chính xác volume=2.5 (có). |
| `FT_LIVE_4` | Dừng (docker stop) & khởi động lại (docker start) Redpanda broker sống | `PASS` | `11.12 s` | `0 / 0` | Redpanda healthy lại sau 2.11s (tổng thời gian kiểm thử phục hồi end-to-end 11.12s); Flink tự kết nối lại và xuất chính xác nến XRP volume=100. |
| `FT_LIVE_5` | Toàn vẹn dữ liệu SQLite WAL & chống trùng PK sau toàn bộ sự cố phục hồi | `PASS` | `0.094 s` | `0 / 0` | PRAGMA integrity_check='ok', lưu chính xác 4 nến duy nhất sau phát lại trùng lặp 2 lần (0 bản ghi trùng PK). |
