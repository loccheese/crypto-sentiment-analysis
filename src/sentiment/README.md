# sentiment

`news_raw` → FinBERT (`ProsusAI/finbert`, không huấn luyện lại) → `news_scored`.

- Đầu vào mô hình: `headline` (+ `summary` nếu có)
- Mỗi tin chạy mô hình **một lần**, dù tin nhắc nhiều coin
- Ra: `label`, `p_positive`, `p_neutral`, `p_negative` (tổng = 1), `model_id`, `scored_at`

Service Python riêng, không chạy trong Flink. Weights tải về `models/` (đã gitignore).

## TODO
- [ ] Bản ghi ra qua được `contracts/news_scored.schema.json`
- [ ] Ghi `model_id` đúng tên + revision mô hình
