# Crypto Sentiment Analysis

Hệ thống thu thập giao dịch gần thời gian thực (**1s, 5s, 1 phút** từ Apache Flink và ghép **5m, 15m, 1h** trên Dashboard) cho 5 đồng coin (`BTC`, `ETH`, `SOL`, `XRP`, `HYPE`) từ **Kraken**, xử lý luồng bằng **Redpanda + Apache Flink**, phân tích cảm xúc tin tức tài chính bằng **FinBERT** (`ProsusAI/finbert`, đối chứng với `VADER` và `CryptoBERT`), lưu trữ **SQLite (WAL)**, nghiên cứu tài chính Event Study chuẩn zero-look-ahead (`src/analytics/alignment.py`) và dự báo mức biến động giá bằng **HAR-GBDT** (`src/analytics/volatility.py`) và trực quan hóa 5 Tab trên **Streamlit + Plotly + [TradingView Lightweight Charts](https://www.tradingview.com/lightweight-charts/)**.

## 1. Cài đặt môi trường tái lập (`.venv`)

Yêu cầu Python 3.11+ (và Docker Desktop khi chạy chế độ Streaming Redpanda + Flink).

```powershell
git clone https://github.com/loccheese/crypto-sentiment-analysis.git
cd crypto-sentiment-analysis
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

*(Nếu môi trường máy đã có sẵn PyTorch CUDA, có thể dùng `python -m venv --system-site-packages .venv` rồi cài các gói còn thiếu.)*

## 2. Khởi chạy nhanh trên Windows

**Collector tin phải chạy liên tục** trong một cửa sổ riêng (tránh bật hai tiến trình trùng lặp):

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start_news.ps1
```

Sau đó bật phần còn lại của hệ thống:

```powershell
# Chế độ Full Streaming (Docker Redpanda + Flink + Price Collector + FinBERT + SQLite Writer + Dashboard):
powershell -ExecutionPolicy Bypass -File scripts/start_streaming.ps1

# Chế độ Offline nhanh (không cần bật Docker Desktop):
powershell -ExecutionPolicy Bypass -File scripts/start_streaming.ps1 -Offline
```

*(Script tự động kiểm tra Flink REST API để tránh gửi trùng job `candles` đang `RUNNING`.)*

Xong bước này là hệ thống đã chạy đủ, mở trình duyệt tại:

- Redpanda Console: http://localhost:8080 (chỉ có ở chế độ Streaming)
- Flink Web UI: http://localhost:8081 (chỉ có ở chế độ Streaming)
- Dashboard UI: http://localhost:8501
  - **Tab 1 — Market Overview**: Bảng tổng quan 5 coin, chọn 9 khung nến (`1d/4h/1h/30m/15m/5m/1m/5s/1s`), biểu đồ nến + khối lượng + sentiment, chỉ báo (EMA, SMA, Bollinger, VWAP, RSI, MACD), công cụ vẽ (đường ngang, xu hướng, Fibonacci) và cảnh báo tự động. Từ khung `1m` trở lên biểu đồ lấy nến đầy đủ từ Kraken, mất mạng thì dùng nến trong SQLite.
  - **Tab 2 — News & Sentiment**: Bộ lọc nguồn/nhãn/độ tin cậy, so sánh 5 coin và phân tích thiên hướng 6 nguồn báo RSS.
  - **Tab 3 — Event Study**: Chọn trực tiếp từng bài báo để xem cửa sổ `[-30m, +60m]`, mốc `t0`, bảng kiểm toán từng mốc nến đã đóng zero-look-ahead (`+5m/+15m/+30m/+60m`, `AR_i`, `Volume Ratio`) và biểu đồ phân tán/CAR.
  - **Tab 4 — System Monitoring**: Tình trạng SQLite/Redpanda/Flink, hàng đợi lỗi DLQ, bảng phân rã độ trễ 6 chặng, kết quả kiểm thử tải (`10..3000 tx/s`) và 6/6 kiểm thử chịu lỗi.
  - **Tab 5 — Volatility Forecast**: HAR-GBDT dự báo biến động giá từ thời điểm hiện tại cho 7 khoảng (`1m/5m/15m/30m/1h/4h/1 ngày`). Nến lấy trực tiếp từ Kraken nên cần mạng.

---

## 3. (Tùy chọn) Chạy thủ công từng thành phần

> **Đã chạy script ở mục 2 thì bỏ qua mục này.** Chỉ dùng khi muốn bật hoặc gỡ lỗi riêng từng thành phần. Không chạy song song với script để tránh ghi trùng dữ liệu. Riêng lệnh `backfill_ohlc.py --news-windows` ở mục 3.2 không có trong script, chỉ cần chạy thêm khi muốn bù giá quanh các tin cũ cho Event Study.

### 3.1. Khởi động Redpanda & Apache Flink (yêu cầu Docker Desktop đang chạy)
```bash
docker compose -f infra/docker-compose.yml up -d
docker compose -f infra/docker-compose.yml exec jobmanager ./bin/sql-client.sh -f /opt/flink/jobs/candles.sql
```

### 3.2. Thu thập dữ liệu giá & tin tức (ghi bền vững ra `data/*.jsonl`)
```powershell
.venv\Scripts\python src/news_collector/collect.py          # quét 15 RSS feeds mỗi 3 phút (--once để quét 1 lượt)
.venv\Scripts\python src/price_collector/collect.py         # stream Kraken WS v2 (--seconds 60 để chạy thử)
.venv\Scripts\python src/price_collector/backfill_ohlc.py --news-windows --all-history   # nạp 720 nến 1m gần nhất + cửa sổ [-35m, +65m] quanh mọi tin (bỏ --all-history thì chỉ lấy 10 ngày gần nhất)
```

### 3.3. Đẩy luồng vào Redpanda, chấm điểm FinBERT & ghi SQLite
```powershell
.venv\Scripts\python src/shipper/ship.py
.venv\Scripts\python src/sentiment/score.py                 # hoặc --from-file khi chạy offline
.venv\Scripts\python src/sqlite_writer/writer.py            # hoặc --from-files khi chạy offline
```

### 3.4. Mở Dashboard
```powershell
.venv\Scripts\python -m streamlit run src/dashboard/app.py
```

---

## 4. Kiểm thử tự động & Thực nghiệm

### Chạy trọn bộ 10 kịch bản Kiểm thử Đơn vị, Hợp đồng & Hồi quy
```powershell
.venv\Scripts\python tests/verify_contracts.py
.venv\Scripts\python tests/test_news_collector.py
.venv\Scripts\python tests/test_price_collector.py
.venv\Scripts\python tests/test_shipper.py
.venv\Scripts\python tests/test_sentiment.py
.venv\Scripts\python tests/test_sqlite_writer.py
.venv\Scripts\python tests/test_alignment_regression.py   # hồi quy zero-look-ahead, straddling volume, AR_i, CAR
.venv\Scripts\python tests/test_dashboard.py              # đọc chỉ đọc, 5 Tab & đối chiếu khớp 100% với price_impact.py
.venv\Scripts\python tests/test_har.py                    # HAR không nhìn trộm tương lai, xử lý nến khuyết, kiểm định
.venv\Scripts\python tests/test_experiments.py            # streaming audit, sentiment, event study, forecast control & Dual-Annotation Kappa
```

### Chạy các thực nghiệm Sentiment, Event Study & Big Data (tạo toàn bộ JSON/MD/PNG trong `docs/evidence/`)
```powershell
.venv\Scripts\python experiments/audit_sentiment_discrepancy.py   # đối chiếu chênh lệch 50 bài & kiểm toán tag-feed
.venv\Scripts\python experiments/eval_sentiment.py                # so sánh 4 cấu hình (VADER, FinBERT headline, FinBERT h+s, CryptoBERT)
.venv\Scripts\python experiments/sentiment_stats_audit.py         # Wilson/Bootstrap 95% CI, McNemar exact, tác động summary & coverage
.venv\Scripts\python experiments/prepare_annotation_kit.py        # tạo 2 phiếu gán nhãn mù 121 bài độc lập (docs/annotation/)
.venv\Scripts\python experiments/eval_121_after_annotation.py --stage kappa     # tính Cohen's Kappa khi 2 thành viên điền xong
.venv\Scripts\python experiments/eval_121_after_annotation.py --stage evaluate  # tự động đánh giá lại 4 mô hình sau hòa giải 121 bài
.venv\Scripts\python experiments/price_impact.py                  # Event Study RQ1-RQ5, CAR [-30m,+60m], Bootstrap, Holm, độ nhạy
.venv\Scripts\python experiments/har_volatility.py                # dự báo biến động bằng HAR, có và không có cảm xúc tin tức
.venv\Scripts\python experiments/har_diagnostics.py               # kiểm định Diebold-Mariano, hiệu chuẩn, phần dư và biến thể của HAR
.venv\Scripts\python experiments/har_history.py                   # HAR-GBDT so với HAR và các mốc đơn giản, trên 9 tháng nến Kraken (tự tải vào data/)
.venv\Scripts\python experiments/train_volatility_now.py          # huấn luyện và kiểm tra mô hình của Tab 5 (tự tải dữ liệu Kraken, lưu src/analytics/volatility_now.joblib)
.venv\Scripts\python experiments/forecast_control.py              # đối chứng mô hình phân loại chia theo thời gian (LogReg A/B, RF)
.venv\Scripts\python experiments/audit_financial_study.py         # kiểm toán mất mẫu, selection bias, max_lag 30/60/120/300s, CAR/Beta & rò rỉ
.venv\Scripts\python experiments/signal_backtest.py               # kiểm tra gợi ý tham khảo trên Dashboard bằng dữ liệu cũ
.venv\Scripts\python experiments/streaming_health_audit.py        # kiểm toán luồng thực tế & toàn vẹn SQLite
.venv\Scripts\python -u experiments/benchmark_redpanda_flink.py   # kiểm thử tải TÍCH HỢP THỰC TẾ qua Docker Redpanda + Flink & 5/5 phục hồi container
.venv\Scripts\python -u experiments/continuous_streaming_monitor.py --target-hours 12 --interval-sec 60  # giám sát streaming liên tục 12-24h
.venv\Scripts\python experiments/benchmark_streaming.py           # kiểm thử thành phần cục bộ Python/SQLite (tách biệt)
.venv\Scripts\python experiments/fault_tolerance_test.py          # 6/6 kiểm thử mô phỏng thành phần cục bộ (tách biệt)
```
