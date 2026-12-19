# Crypto Sentiment Analysis

Hệ thống thu thập giao dịch gần thời gian thực (**1s, 5s, 1 phút** từ Flink và ghép **5m, 15m, 1h** trên Dashboard) cho 5 đồng coin (`BTC`, `ETH`, `SOL`, `XRP`, `HYPE`) từ **Kraken**, xử lý luồng bằng **Redpanda + Apache Flink**, kết hợp phân tích cảm xúc tin tức tài chính bằng **FinBERT** (`ProsusAI/finbert`), lưu trữ **SQLite (WAL)** và trực quan hóa trên **Streamlit + Plotly**.

## 1. Cài đặt

Yêu cầu Python 3.11+ (và Docker Desktop khi chạy chế độ Streaming Redpanda + Flink).

```bash
git clone https://github.com/loccheese/crypto-sentiment-analysis.git
cd crypto-sentiment-analysis
python -m pip install -r requirements.txt
```

## 2. Khởi chạy 1 lệnh (NV 11 — Tích hợp toàn hệ thống)

**Collector tin phải chạy liên tục**, kể cả khi tắt phần còn lại: RSS chỉ giữ 20–30 tin mới nhất, tắt vài giờ là mất tin. Bật nó một lần trong cửa sổ riêng và để đó (chỉ một cửa sổ, chạy hai cái sẽ ghi trùng tin):

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start_news.ps1
```

Sau đó bật phần còn lại (script dưới không mở collector tin):

```powershell
# Chế độ Full Streaming (Docker Redpanda + Flink + Price Collector + FinBERT + SQLite Writer + Dashboard):
powershell -ExecutionPolicy Bypass -File scripts/start_streaming.ps1

# Chế độ Offline nhanh (không cần bật Docker Desktop):
powershell -ExecutionPolicy Bypass -File scripts/start_streaming.ps1 -Offline
```
*(Script tự động kiểm tra Flink REST API để tránh gửi trùng job `candles` đang `RUNNING`.)*

---

## 3. Chạy thủ công từng thành phần (Streaming: Redpanda + Flink)

### Bước 1 — Khởi động Redpanda & Apache Flink
```bash
docker compose -f infra/docker-compose.yml up -d
docker compose -f infra/docker-compose.yml exec jobmanager ./bin/sql-client.sh -f /opt/flink/jobs/candles.sql
```
- Redpanda Console: http://localhost:8080
- Flink Web UI: http://localhost:8081

### Bước 2 — Thu thập dữ liệu giá & tin tức (ghi bền vững ra `data/*.jsonl`)
```bash
python src/news_collector/collect.py          # quét 15 RSS feeds mỗi 3 phút, để chạy liên tục (--once để quét 1 lượt)
python src/price_collector/collect.py         # stream Kraken WS v2 (--seconds 60 để chạy thử)
python src/price_collector/backfill_ohlc.py   # tùy chọn: nạp thêm 720 nến 1m gần nhất từ Kraken REST (--news-windows để kéo khớp cửa sổ tin)
```

### Bước 3 — Đẩy luồng vào Redpanda, chấm điểm FinBERT & ghi SQLite
```bash
python src/shipper/ship.py
python src/sentiment/score.py                 # hoặc --from-file khi chạy offline
python src/sqlite_writer/writer.py            # hoặc --from-files khi chạy offline
```

### Bước 4 — Mở Dashboard Streamlit (chỉ đọc SQLite, giờ Việt Nam UTC+7)
```bash
streamlit run src/dashboard/app.py
```
- Dashboard UI: http://localhost:8501 (hỗ trợ 6 khung nến `1s/5s/1m/5m/15m/1h`, tầng điểm Sentiment tổng hợp theo thời gian và cảnh báo thông minh).

---

## 4. Kiểm thử, Thực nghiệm & Xuất báo cáo (NV 12 – NV 15)

### Chạy bộ Unit & Contract Tests (8 bộ kiểm thử)
```bash
python tests/verify_contracts.py
python tests/test_news_collector.py
python tests/test_price_collector.py
python tests/test_shipper.py
python tests/test_sentiment.py
python tests/test_sqlite_writer.py
python tests/test_dashboard.py
python tests/test_experiments.py
python tests/test_flink_job.py      # tùy chọn: cần PyFlink 1.20 + Java
```

### Xuất báo cáo kiểm thử, thực nghiệm & file Word Phần III
```bash
python experiments/streaming_health_audit.py   # NV 12 -> docs/evidence/nv12_data_and_streaming_audit.md
python experiments/eval_sentiment.py           # NV 13 -> docs/evidence/nv13_finbert_evaluation.md + PNG
python experiments/price_impact.py             # NV 14 -> docs/evidence/nv14_price_impact.md + PNG
python experiments/build_report_part3.py       # NV 15 -> docs/Bao_cao_Phan_III.docx (chuẩn A4, TNR 13, 1.3 lines) + .md
```
