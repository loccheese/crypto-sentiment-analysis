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

## Kiểm thử

```
python tests/verify_contracts.py
python tests/test_news_collector.py
```
