# flink_job

`trades_raw` → nến 1 giây, 5 giây, 1 phút → `candles_1s`, `candles_5s`, `candles_1m`, viết bằng Flink SQL (`candles.sql`), chạy thành một job tên `candles`. Flink 1.20, connector Kafka `3.4.0-1.20`.

## Chạy

Redpanda và Flink phải đang bật (`docker compose -f infra/docker-compose.yml up -d`), rồi gửi job:

```
docker compose -f infra/docker-compose.yml exec jobmanager ./bin/sql-client.sh -f /opt/flink/jobs/candles.sql
```

Job chạy tiếp trong Flink sau khi lệnh trên kết thúc. Theo dõi ở http://localhost:8081, xem kết quả:

```
docker exec redpanda-0 rpk topic consume candles_5s -o -5 -n 5
```

Chỉ gửi job một lần (kiểm tra bằng `./bin/flink list`). Flink khởi động lại (`down` rồi `up`) thì gửi lại; job đọc tiếp từ vị trí đã lưu trong Redpanda.

## Cách tính

- Thời gian theo `trade_time` (event time), watermark trễ 5 giây; cửa sổ 1 giây, 5 giây, 1 phút theo từng coin.
- Bước 1 gộp giao dịch trùng theo `(symbol, trade_id)` trong từng giây; bước 2 gom nến cho cả ba khung.
- Nến 1 giây và 5 giây dùng trường `window_start_utc`, nến 1 phút giữ `minute_start_utc` như schema cũ.
- open/close = giao dịch đầu/cuối theo `(trade_time, trade_id)`, giữ nguyên chữ số Kraken gửi; high/low/volume tính bằng DECIMAL, không dùng float.
- Khung không có giao dịch thì không có nến.
- Khung lớn hơn (5 phút, 1 giờ…) ghép từ nến 1 phút ở dashboard, không cần Flink.

## Kiểm thử

`python tests/test_flink_job.py` chạy đúng file SQL này trên dữ liệu mẫu (thay Redpanda bằng file) và so với phép tính tham chiếu. Cần PyFlink 1.20 và Java (Python 3.9–3.11); không có thì bỏ qua.

## Giới hạn
- Giao dịch đến trễ hơn 5 giây so với giao dịch mới nhất bị bỏ.
- Tắt Flink giữa chừng thì cây nến đang dở có thể thiếu giao dịch.
