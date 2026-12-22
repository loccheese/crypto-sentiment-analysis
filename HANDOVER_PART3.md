# TÀI LIỆU BÀN GIAO KỸ THUẬT PHẦN III (`HANDOVER_PART3.md`)

Tài liệu này hướng dẫn thành viên tiếp nhận mã nguồn, dữ liệu, kết quả thực nghiệm, biểu đồ, quy trình chạy lại trên máy mới và các đầu việc còn lại cần con người thực hiện cho **Phần III — Hệ thống Big Data và Phân tích Cảm xúc Tin tức Crypto gần thời gian thực**.

> **Phạm vi tuyệt đối**: Chỉ bao gồm Phần III. Không chỉnh sửa Phần I, Phần II, dữ liệu gốc hay công việc của các thành viên khác. Không tự commit/push lên GitHub.

---

## 1. Cấu trúc mã nguồn chính Phần III

| Thư mục / Tệp | Chức năng kỹ thuật |
| :--- | :--- |
| `infra/docker-compose.yml`, `infra/flink/Dockerfile` | Cụm Docker gồm `redpanda-0` (`:19092`), `console` (`:8080`), `jobmanager` (`:8081`), `taskmanager` (Apache Flink `1.20.6` + Kafka SQL connector `3.4.0-1.20`). |
| `src/price_collector/collect.py` | Thu thập luồng giao dịch Kraken WebSocket v2 (`BTC, ETH, SOL, XRP, HYPE`) ra `data/trades_raw.jsonl` (chuẩn `Decimal`, tự nối lại, chống hỏng dòng). |
| `src/price_collector/backfill_ohlc.py` | Kéo 720 nến 1m gần nhất + backfill cửa sổ `[-35m, +65m]` quanh tin tức từ Kraken `public/Trades` (cờ `--news-windows`, `--all-history`). |
| `src/news_collector/collect.py` | Quét 15 nguồn RSS từ 6 tòa soạn mỗi 3 phút ra `data/news_raw.jsonl`, khử trùng theo `news_key`. |
| `src/shipper/ship.py` | Đọc nối tiếp JSONL theo byte offset (`data/shipper_offsets.json`) đẩy idempotent lên Redpanda. |
| `src/flink_job/candles.sql` | Job Flink SQL: watermark `5 giây`, khử trùng `(symbol, trade_id)`, xuất đồng thời `candles_1s`, `candles_5s`, `candles_1m` từ 1 lần đọc `trades_raw`. |
| `src/sentiment/score.py` | Worker chấm cảm xúc `ProsusAI/finbert@0bc2ac10dda6` (`headline + summary`, 1 lần/bài, chuẩn hóa tổng 3 xác suất = 1.0, có DLQ). |
| `src/sqlite_writer/writer.py`, `sql/init.sql` | Single-writer SQLite WAL (`data/app.db`), lũy đẳng (idempotent) theo khóa chính và bảo vệ `updated_at`. |
| `src/analytics/alignment.py` | **Thư viện ghép giá chuẩn Zero-Look-Ahead dùng chung 100%** giữa `experiments/price_impact.py` và `src/dashboard/queries.py` (`candle_end <= t`, loại nến vắt `t0` khỏi Volume Ratio, tính `AR_i`, quỹ đạo CAR `[-30m, +60m]`). |
| `src/dashboard/app.py`, `src/dashboard/queries.py` | Dashboard Streamlit 4 Tab chỉ đọc (`mode=ro`, giờ Việt Nam `UTC+7`, `@st.cache_data` tối ưu Tab 3 Event Study). |
| `scripts/start_news.ps1`, `scripts/start_streaming.ps1` | Script khởi chạy nhanh trên Windows PowerShell (tách riêng luồng thu tin chạy liên tục và luồng streaming/offline). |
| `tests/*.py` (9 bộ kiểm thử) | Kiểm thử hợp đồng JSON Schema, collectors, shipper, FinBERT, SQLite writer, hồi quy alignment (9 ca), Dashboard 4 Tab + parity `1e-9` với `price_impact.py`, và kiểm thử thực nghiệm/McNemar/121-article guard. |

---

## 2. Danh mục đầy đủ kết quả thực nghiệm, biểu đồ & log minh chứng (`docs/evidence/`)

### A. Big Data Streaming, Tải thực tế trên Docker & Giám sát chạy liên tục 12h
- `docs/evidence/bigdata_live_docker_benchmark.{json,md}`: Kết quả kiểm thử tải **tích hợp thực tế** qua Docker (`Producer → Redpanda → Apache Flink 1.20.6 → SQLite WAL`) ở 5 mức `10, 100, 500, 1000, 3000 tx/s` × 3 lượt/mức trên topic cô lập (Output Flink đạt tới `2.506,9 tx/s`, `0` mất / `0` trùng / `0` lệch OHLCV).
- `docs/evidence/bigdata_live_docker_fault_tolerance.{json,md}`: Kết quả **5/5 PASS** kiểm thử phục hồi trực tiếp trên container Docker (`docker stop/start redpanda-0`, `docker restart taskmanager` + 8 checkpoint, khử trùng 3× & watermark 5s sống).
- `docs/evidence/bigdata_completeness_audit.{json,md}`: Bảng CPU/RAM từng container (`docker stats`) và xác minh chống nhiễm dữ liệu giả lập **`all_clean = True`** (`0` bản ghi giả lập trong `trades_raw.jsonl`, `PRAGMA integrity_check = 'ok'`, `0` topic `bench_*` tồn dư).
- `docs/evidence/bigdata_docker_performance.png`: Biểu đồ thông lượng Input/Output Flink & độ trễ E2E P50/P95/P99.
- `docs/evidence/bigdata_latency_stages.json`: Phân rã độ trễ 6 chặng (đã có số đo live cả 6/6 chặng).
- `docs/evidence/bigdata_benchmark_results.{json,md}` & `bigdata_fault_tolerance.{json,md}`: Kết quả mô phỏng thành phần cục bộ Python/SQLite (tách biệt hoàn toàn, không dùng thay thế cụm Docker).
- `docs/evidence/nv12_data_and_streaming_audit.md` & `nv12_streaming_audit.json`: Kiểm toán toàn vẹn bảng SQLite và độ trễ thu thập Kraken WS thực tế (tách minh bạch mẫu lệch đồng hồ NTP âm).
- `docs/evidence/continuous_streaming_log.jsonl`, `continuous_streaming_summary.{json,md}`, `continuous_streaming_report.{json,md}`, `continuous_streaming_telemetry.png`: Nhật ký mỗi phút, bảng thống kê và biểu đồ 3 tầng của phiên chạy streaming liên tục 12 giờ.

### B. Phân tích Cảm xúc (Sentiment Analysis — 4 cấu hình & Bộ 121 bài gán nhãn kép)
- `docs/evidence/audit_50_articles_discrepancy.{csv,md}` & `coin_tagging_audit.{csv,md}`: Giải trình tái lập 50/50 nguyên nhân chênh lệch `54%` vs `80%` (tác động `summary`) và kiểm toán 29/265 bài nhiễu tag-feed (`#44 NEAR`).
- `docs/evidence/nv13_sentiment_benchmark.json`, `nv13_finbert_evaluation.md`, `nv13_predictions_per_article.csv`: Đối chứng 4 mô hình (`VADER` 42%, `FinBERT headline` 54%, `FinBERT h+s` **80% / Macro-F1 0.8032**, `CryptoBERT` 48%).
- `docs/evidence/nv13_sentiment_stats_audit.{json,md}`: Khoảng tin cậy 95% (Wilson & Bootstrap), kiểm định **McNemar exact** (`p = 0,0044`, `0,0015`, `0,00016`), phân tích tác động `summary` (`+13` bài ròng), và tỷ lệ bao phủ `confidence >= 0,80` (`78,0%`, Accuracy `87,18%`).
- `docs/evidence/sentiment_model_comparison.png` & `finbert_confusion_matrix.png`: Biểu đồ so sánh 4 cấu hình và ma trận nhầm lẫn 2×2.
- `docs/annotation/sheet_annotator_A.csv`, `sheet_annotator_B.csv`, `annotation_guidelines.md`: Bộ phiếu gán nhãn mù 121 bài (0 trùng với 50 bài cũ, 0 trùng nội bộ) và hướng dẫn tiếng Việt đầy đủ.

### C. Nghiên cứu Sự kiện Tài chính (Event Study RQ1–RQ5, CAR, Kiểm toán & Đối chiếu Trước/Sau)
- `docs/evidence/snapshot_before_backfill_expansion/`: **Bản lưu giữ nguyên trạng** kết quả trước khi mở rộng lịch sử Kraken (`125/307` khớp `+15m`, `97/307` đủ Volume Ratio).
- `docs/evidence/nv14_before_after_expansion.{json,md}`: Bảng đối chiếu trực tiếp Trước vs Sau khi mở rộng lịch sử Kraken `public/Trades` (giữ nguyên 100% phương pháp).
- `docs/evidence/nv14_event_study_results.json`, `nv14_price_impact.md`, `nv14_matched_events.csv`: Kết quả đầy đủ RQ1–RQ5, Bootstrap phân cụm theo bài báo, kiểm định cấp bài báo + hiệu chỉnh Holm và kiểm tra độ nhạy.
- `docs/evidence/nv14_financial_audit.{json,md}`: Phân rã nguyên nhân mất mẫu, kiểm định Selection Bias, độ nhạy `max_lag` (`30s / 60s / 120s / 300s`), kiểm tra chồng lấn, CAR/Beta-adjusted BTC và kiểm toán rò rỉ dự báo (`published_at` vs `scored_at`).
- `docs/evidence/nv14_forecast_control.{json,md}`: Thực nghiệm đối chứng học máy chia theo thời gian (Baseline, LogReg A, LogReg B, Random Forest).
- `docs/evidence/event_study_car_curve.png`, `price_impact_boxplot.png`, `sentiment_volatility_scatter.png`: Bộ 3 biểu đồ Event Study.

### D. Ảnh chụp minh chứng Dashboard 4 Tab & Kiểm toán tổng thể
- `docs/evidence/dashboard_4tabs_preview.png`: Ảnh Tab 3 (`Event Study` soi từng bài báo `[-30m, +60m]` với đường `t0` và nến đã đóng).
- `docs/evidence/dashboard_tab4_system_monitoring.png`: Ảnh Tab 4 (`System Monitoring` chứng minh `Docker Redpanda / Flink: ONLINE`, bảng tải/phục hồi Docker sống và biểu đồ giám sát).
- `docs/evidence/reference_review.md` & `part3_tracking_checklist.md`: Kiểm toán nguồn tham khảo và bảng theo dõi tiến độ.
- `FINAL_AUDIT_PART3.md`: Bảng đối chiếu kiểm toán toàn bộ yêu cầu Phần III và câu hỏi bảo vệ.

---

## 3. Hướng dẫn cài đặt và chạy lại trên máy mới (Windows PowerShell)

### Yêu cầu môi trường
- **Python 3.11+** (khuyến nghị có GPU CUDA nếu chạy lại suy luận FinBERT/CryptoBERT nhanh; chạy CPU vẫn hoạt động bình thường).
- **Docker Desktop** (chỉ bắt buộc khi chạy cụm Redpanda + Apache Flink sống và `benchmark_redpanda_flink.py`).
- **Không cần API key hay tài khoản trả phí** (Kraken WS/REST và 15 RSS feeds hoàn toàn công khai; không lưu bí mật trong mã nguồn).

### Các bước khởi tạo trên máy mới
```powershell
git clone https://github.com/loccheese/crypto-sentiment-analysis.git
cd crypto-sentiment-analysis
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

### Chạy hệ thống đầy đủ (hoặc Offline)
```powershell
# 1. Bật thu tin tức liên tục trong cửa sổ riêng (tránh bật trùng 2 cửa sổ)
powershell -ExecutionPolicy Bypass -File scripts/start_news.ps1

# 2. Chế độ Full Streaming (cần bật Docker Desktop trước)
powershell -ExecutionPolicy Bypass -File scripts/start_streaming.ps1

# Hoặc chế độ Offline nhanh (không cần Docker)
powershell -ExecutionPolicy Bypass -File scripts/start_streaming.ps1 -Offline
```

### Chạy bộ kiểm thử tự động (9/9 PASS) & tái tạo toàn bộ kết quả thực nghiệm
```powershell
# Chạy 9/9 kiểm thử tự động
foreach ($t in @("tests/verify_contracts.py","tests/test_news_collector.py","tests/test_price_collector.py","tests/test_shipper.py","tests/test_sentiment.py","tests/test_sqlite_writer.py","tests/test_alignment_regression.py","tests/test_dashboard.py","tests/test_experiments.py")) { .venv\Scripts\python $t }

# Tái tạo kết quả Sentiment + Tài chính + Big Data
.venv\Scripts\python experiments/eval_sentiment.py
.venv\Scripts\python experiments/sentiment_stats_audit.py
.venv\Scripts\python src/price_collector/backfill_ohlc.py --news-windows --all-history
.venv\Scripts\python experiments/price_impact.py
.venv\Scripts\python experiments/forecast_control.py
.venv\Scripts\python experiments/audit_financial_study.py
.venv\Scripts\python experiments/compare_before_after_backfill.py
.venv\Scripts\python -u experiments/benchmark_redpanda_flink.py
.venv\Scripts\python experiments/audit_bigdata_completeness.py
.venv\Scripts\python experiments/summarize_continuous_streaming.py
```

### Biến môi trường hỗ trợ (tùy chọn, có giá trị mặc định tương đối theo thư mục gốc repo)
- `SQLITE_DB_PATH`: Đường dẫn tệp SQLite (mặc định `data/app.db`).
- `KAFKA_BOOTSTRAP_SERVERS`: Địa chỉ broker Redpanda (mặc định `127.0.0.1:19092`).
- `HF_HUB_DISABLE_SYMLINKS_WARNING=1`: Tắt cảnh báo symlink Hugging Face trên Windows.

---

## 4. Các đầu việc còn lại CẦN CON NGƯỜI THỰC HIỆN (tuyệt đối không giả lập)

1. **Gán nhãn kép độc lập 121 bài tin tức (2 thành viên)**:
   - Thành viên A điền `docs/annotation/sheet_annotator_A.csv`, Thành viên B điền `docs/annotation/sheet_annotator_B.csv` theo đúng `docs/annotation/annotation_guidelines.md` (không trao đổi trước vòng 1).
   - Chạy Bước 1 để tính **Cohen's Kappa trước hòa giải** và xuất các ca bất đồng:
     ```powershell
     .venv\Scripts\python experiments/eval_121_after_annotation.py --stage kappa
     ```
   - Hai thành viên thảo luận và điền cột `reconciled_label` trong `docs/annotation/disagreements_to_reconcile.csv`.
   - Chạy Bước 2 để tự động đánh giá lại cả 4 mô hình Sentiment + Wilson/Bootstrap 95% CI + McNemar trên tập chuẩn 121 bài:
     ```powershell
     .venv\Scripts\python experiments/eval_121_after_annotation.py --stage evaluate
     ```
2. **Giữ tiến trình giám sát streaming chạy đủ 12 giờ liên tục**:
   - Tiến trình `.venv\Scripts\python -u experiments/continuous_streaming_monitor.py --target-hours 12 --interval-sec 60` đang tự ghi log mỗi phút và sẽ **tự động** gọi `experiments/summarize_continuous_streaming.py` khi chạm mốc 12 giờ để xuất bảng & biểu đồ hoàn chỉnh.
   - Có thể kiểm tra tiến độ bất kỳ lúc nào bằng cách chạy `.venv\Scripts\python experiments/summarize_continuous_streaming.py`.
3. **Kiểm tra trước khi commit/push lên GitHub**:
   - Đảm bảo `.gitignore` vẫn chặn `data/`, `models/`, `.venv/`, `.env`, `*.db*`.
   - Chỉ stage các file thuộc Phần III và xác nhận `git diff` không đụng tới Phần I & Phần II trước khi push.
