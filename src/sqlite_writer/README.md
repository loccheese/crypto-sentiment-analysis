# sqlite_writer

`candles_1m` + `candles_5s` + `candles_1s` + `news_scored` → SQLite (`data/app.db`, bảng theo `sql/init.sql`).

- File triển khai: `src/sqlite_writer/writer.py`
- Đây là tiến trình **duy nhất** ghi vào SQLite (`WAL`, `foreign_keys=ON`, `busy_timeout=5000`); dashboard chỉ đọc.
- `candles`, `candles_5s`, `candles_1s`: `INSERT OR REPLACE` theo `(symbol, *_start_utc)`
- `news`: chỉ ghi đè khi `updated_at` không cũ hơn bản đã lưu; cập nhật `news` + `news_symbols` trong cùng một transaction.

## Đã hoàn thành
- [x] Ghi lại cùng một bản ghi hai lần không sinh dòng trùng
- [x] Tin được sửa (`updated_at` mới) ghi đè bản cũ và làm mới `news_symbols`
