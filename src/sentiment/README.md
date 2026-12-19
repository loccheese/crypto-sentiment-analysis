# sentiment

`news_raw` → FinBERT (`ProsusAI/finbert`, không huấn luyện lại) → `news_scored`.

- File triển khai: `src/sentiment/score.py`
- Đầu vào mô hình: `headline` (+ `summary` nếu có), `truncation=True, max_length=512`
- Mỗi tin chạy mô hình **một lần**, dù tin nhắc nhiều coin
- Ra: `label`, `p_positive`, `p_neutral`, `p_negative` (tổng = 1), `model_id` (kèm revision), `scored_at`
- Service Python riêng, không chạy trong Flink. Weights tải về `models/` (đã gitignore).

## Đã hoàn thành
- [x] Bản ghi ra qua được `contracts/news_scored.schema.json`
- [x] Ghi `model_id` đúng tên + revision mô hình (`ProsusAI/finbert@<rev>`)
- [x] Xác nhận gửi `news_scored` thành công trước khi commit offset `news_raw`; bản ghi sai schema lưu vào `data/sentiment_dlq.jsonl`
