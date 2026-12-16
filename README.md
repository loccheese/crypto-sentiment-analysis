# Crypto Sentiment Analysis

## Cài đặt

Yêu cầu Python 3.11+.

```
git clone https://github.com/loccheese/crypto-sentiment-analysis.git
cd crypto-sentiment-analysis
python -m pip install -r requirements.txt
```

## Sử dụng

Thu thập tin tức crypto từ RSS, ghi vào `data/news_raw.jsonl`:

```
python src/news_collector/collect.py --once   # quét một lần
python src/news_collector/collect.py          # quét mỗi 3 phút, Ctrl+C để dừng
```

Thu thập giao dịch từ Kraken, ghi vào `data/trades_raw.jsonl`:

```
python src/price_collector/collect.py --seconds 60   # chạy thử 60 giây
python src/price_collector/collect.py                # chạy liên tục, Ctrl+C để dừng
```

Đưa dữ liệu vào Redpanda (cần Docker Desktop). Collector không cần tắt; shipper gửi những gì đã ghi vào file, kể cả phần ghi lúc Redpanda tắt:

```
docker compose -f infra/docker-compose.yml up -d
python src/shipper/ship.py
```

Console: http://localhost:8080

Gom nến 1 giây, 5 giây và 1 phút bằng Flink (gửi job một lần sau khi `up -d`):

```
docker compose -f infra/docker-compose.yml exec jobmanager ./bin/sql-client.sh -f /opt/flink/jobs/candles.sql
```

Flink UI: http://localhost:8081

## Kiểm thử

```
python tests/verify_contracts.py
python tests/test_news_collector.py
python tests/test_price_collector.py
python tests/test_shipper.py
python tests/test_flink_job.py      # cần PyFlink 1.20 + Java, không có thì bỏ qua
```
