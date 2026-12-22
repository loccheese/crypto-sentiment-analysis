# PHẦN III. ỨNG DỤNG BIG DATA VÀ AI TRONG PHÂN TÍCH BIẾN ĐỘNG GIÁ VÀ CẢM XÚC TIN TỨC CRYPTO GẦN THỜI GIAN THỰC

*(Đồng bộ 100% động từ SQLite & JSON thực nghiệm lúc `2026-12-22 04:29:59 UTC` với bản Word chuẩn A4 `docs/Bao_cao_Phan_III.docx`)*

## 3.1. Tổng quan dữ liệu thực tế
- **SQLite (`data/app.db`)**: `17,831` nến 1 phút, `1,546` nến 5s, `2,290` nến 1s; `265` bài tin RSS (`67` positive, `103` neutral, `95` negative; `338` liên kết coin).
- **Mô hình sản xuất chính**: `FinBERT (headline+summary)` (`ProsusAI/finbert@0bc2ac10dda6`) — Accuracy = **`80.00%`**, Macro-F1 = **`0.8032`**, tốc độ `32.6 ms/bài`.

## 3.2. Tóm tắt kết quả đối chứng 4 mô hình Sentiment (NV 13)

| Mô hình | Checkpoint | Accuracy | Macro-F1 | Tốc độ TB |
| :--- | :--- | ---: | ---: | ---: |
| **VADER (headline+summary)** | `vaderSentiment@3.3.2` | `42.00%` | `0.3848` | `3.6 ms` |
| **FinBERT (headline only)** | `ProsusAI/finbert@0bc2ac10dda6` | `54.00%` | `0.5399` | `33.0 ms` |
| **FinBERT (headline+summary)** | `ProsusAI/finbert@0bc2ac10dda6` | `80.00%` | `0.8032` | `32.6 ms` |
| **CryptoBERT (headline+summary)** | `ElKulako/cryptobert@9e37c910fe87` | `48.00%` | `0.4472` | `34.4 ms` |

## 3.3. Tóm tắt kiểm thử tải & chịu lỗi Big Data (NV 12)
- **Kiểm thử tải TÍCH HỢP THỰC TẾ trên Docker (`Redpanda + Apache Flink 1.20.6`, `10..3000 tx/s` x 3 lượt)**: 0 mất lệnh, 0 trùng, 0 sai lệch OHLCV; thông lượng đầu ra Flink đạt tới `2,506.9 tx/s`, E2E P95 `1,256–1,850 ms` (`docs/evidence/bigdata_live_docker_benchmark.md`).
- **Kiểm thử phục hồi TRỰC TIẾP trên Container Docker**: `5/5 PASS` (`FT_LIVE_1..5`: `docker stop/start redpanda-0`, `docker restart taskmanager` + 8 checkpoint, khử trùng 3x & watermark 5s sống — `docs/evidence/bigdata_live_docker_fault_tolerance.md`).
- **Kiểm thử mô phỏng thành phần cục bộ (tách biệt)**: `6/6 PASS`, ghi SQLite WAL P95 `1,36–2,53 ms` (`docs/evidence/bigdata_fault_tolerance.md`).

## 3.4. Tóm tắt Event Study RQ1–RQ5 & Đối chứng Học máy (NV 14)
- **Mẫu chính (Zero-Look-Ahead, text-verified)**: `248` bài duy nhất (`307` cặp); `0/13` kiểm định đạt ý nghĩa 5% sau hiệu chỉnh Holm (*chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại*).
- **Chênh lệch Pos − Neg (+15m, Bootstrap phân cụm theo bài)**: `—` (95% CI: `[—, —]`).
- **Trung vị Volume Ratio (±15m, loại nến vắt t0)**: `1.10x` (`N=97` cặp hợp lệ).
- **Đối chứng phân loại theo thời gian (`nv14_forecast_control.md`)**: Train `58` / Test `25` sự kiện không chồng lấn.

## 3.5. Danh mục tệp minh chứng động
- `docs/evidence/audit_50_articles_discrepancy.md` & `docs/evidence/coin_tagging_audit.md`
- `docs/evidence/nv12_data_and_streaming_audit.md`, `bigdata_benchmark_results.md`, `bigdata_fault_tolerance.md`
- `docs/evidence/nv13_finbert_evaluation.md`, `sentiment_model_comparison.png`, `finbert_confusion_matrix.png`
- `docs/evidence/nv14_price_impact.md`, `nv14_forecast_control.md`, `event_study_car_curve.png`, `price_impact_boxplot.png`, `sentiment_volatility_scatter.png`
