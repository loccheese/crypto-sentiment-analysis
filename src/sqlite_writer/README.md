# sqlite_writer

`candles_1m` + `news_scored` → SQLite (`data/app.db`, bảng theo `sql/init.sql`).

Đây là tiến trình **duy nhất** ghi vào SQLite; dashboard chỉ đọc.

- `candles`: `INSERT OR REPLACE` theo `(symbol, minute_start_utc)`
- `news`: `INSERT OR REPLACE` theo `news_key`; `news_symbols`: một dòng cho mỗi coin của tin
- Cách ghi mẫu: phần cuối `tests/verify_contracts.py`

## TODO
- [ ] Ghi lại cùng một bản ghi hai lần không sinh dòng trùng
- [ ] Tin được sửa (`updated_at` mới) ghi đè bản cũ
