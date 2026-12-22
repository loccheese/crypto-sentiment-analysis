# Kiểm toán quy tắc gắn thẻ Coin trên `data/news_raw.jsonl` (Mục 2.5)

- **Thời điểm kiểm toán**: `2026-12-22 03:16:55 UTC`
- **Tổng số bài duy nhất trong `data/news_raw.jsonl`**: `265`
- **Số bài bị gắn coin CHỈ qua RSS tag-feed hint (không nhắc tên/ticker coin trong tiêu đề hay tóm tắt)**: **`29`**

| Coin | Tổng gắn theo quy tắc cũ (có `hint`) | Có nhắc trực tiếp trong `headline`/`summary` | Chỉ gắn qua `tag_hint` (nguy cơ nhiễu) | Tỷ lệ nhiễu tag-only |
| :--- | ---: | ---: | ---: | ---: |
| `BTC` | 116 | 115 | 1 | `0.9%` |
| `ETH` | 70 | 66 | 4 | `5.7%` |
| `SOL` | 51 | 44 | 7 | `13.7%` |
| `XRP` | 50 | 41 | 9 | `18.0%` |
| `HYPE` | 51 | 41 | 10 | `19.6%` |

- **Ví dụ điển hình (không ngoại lệ cứng theo số thứ tự)**: Trong tập cũ, các bài từ feed `newsbtc.com/tag/hyperliquid/feed/` như *'NEAR Price: Whale Makes $4 Million Bet Against the Bears'* hay *'MetaMask Copy Trading'* không hề nhắc `HYPE` hay `Hyperliquid` trong tiêu đề/tóm tắt nhưng vẫn bị gắn `HYPE` do `hint='HYPE'`.
- Danh sách đầy đủ các bài bị gắn chỉ qua `tag_hint` lưu tại `docs/evidence/coin_tagging_audit.csv`.
