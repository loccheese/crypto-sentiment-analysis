# news_collector

RSS của CoinDesk, Cointelegraph, Decrypt, The Block → `data/news_raw.jsonl` (sau này → topic Redpanda `news_raw`).

Alpaca News đã thử và loại: key hợp lệ nhưng 0 tin crypto (xem `docs/evidence/`).

## Chạy

```
python src/news_collector/collect.py          # quét mỗi 3 phút, Ctrl+C để dừng
python src/news_collector/collect.py --once   # quét 1 lần để thử
python tests/test_news_collector.py           # kiểm thử offline
```

**Chạy càng sớm càng tốt và để chạy liên tục**: mỗi feed chỉ giữ 20–30 bài mới nhất, tin không hứng kịp là mất.

## Cách làm
- Mỗi tin: `news_key = "<nguồn>:<guid hoặc link>"`, bỏ trùng theo key (kể cả sau khi khởi động lại).
- Gắn coin bằng từ khóa nguyên từ trong tiêu đề + tóm tắt (`COINS` trong `collect.py`); tin không nhắc coin nào bị bỏ.
- Mọi bản ghi qua schema `contracts/news_raw.schema.json` trước khi ghi.
- Một feed lỗi không làm dừng các feed khác.

## Còn lại
- [ ] Gửi thêm vào topic `news_raw` khi Redpanda chạy; phát lại file JSONL đã gom
- [ ] Sau 24h: đếm tin mỗi coin; XRP/DOGE < 10 tin/ngày thì cân nhắc CryptoPanic
