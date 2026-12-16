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

## Kiểm thử

```
python tests/verify_contracts.py
python tests/test_news_collector.py
python tests/test_price_collector.py
```
