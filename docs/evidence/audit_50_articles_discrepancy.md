# Kiểm toán chênh lệch 50 bài: đánh giá độc lập và nhãn lưu trong SQLite

- **Thời điểm kiểm toán**: `2026-12-22 03:16:55 UTC`
- **Mô hình kiểm chứng**: `ProsusAI/finbert@0bc2ac10dda6` (thiết bị: `cuda`)
- **Số bài trong `finbert_eval_benchmark.jsonl` phục hồi được tóm tắt gốc từ `data/news_raw.jsonl` / `app.db`**: `50/50`

## 1. Kết quả đối chiếu có kiểm soát trên đúng 50 bài ban đầu

| Cấu hình đầu vào (cùng mô hình, cùng 50 nhãn chuẩn) | Số bài đúng / 50 | Accuracy (%) | Riêng nhóm có `summary` |
| :--- | ---: | ---: | ---: |
| **A. FinBERT — Chỉ tiêu đề (`headline`)** | 27/50 | `54.00%` | `27/50` (`54.00%`) |
| **B. FinBERT — Tiêu đề + Tóm tắt (`headline + summary`)** | 40/50 | `80.00%` | `40/50` (`80.00%`) |
| **Nhãn lưu sẵn trong `data/app.db` (từ `score.py`)** | 40/50 | `80.00%` | Khớp tái lập 100% với cấu hình B: `50/50` |

- **Số bài có nhãn dự đoán thay đổi giữa `headline` và `headline + summary`**: **`22/50`**.
- **Xác minh nguyên nhân**: 100% các trường hợp sai khác giữa báo cáo đánh giá cũ (`eval_sentiment.py` chỉ truyền `headline`) và nhãn lưu trong SQLite (`score.py` truyền `headline + summary`) được tái lập chính xác và xuất phát từ việc bổ sung văn bản tóm tắt (`summary`).
- Bảng chi tiết từng bài được lưu tại `docs/evidence/audit_50_articles_discrepancy.csv`.
