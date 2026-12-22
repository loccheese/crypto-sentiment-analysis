# NV 13 — Đánh giá & So sánh có kiểm soát 4 cấu hình Phân tích Cảm xúc trên 50 bài báo RSS thực tế

- **Thời điểm chạy**: `2026-12-22 03:22:25 UTC`
- **Tập dữ liệu**: `50` bài báo thực tế (phục hồi được tóm tắt gốc cho `50/50` bài; `46/50` bài có nhắc trực tiếp tên/ticker coin trong văn bản).
- **Quy tắc ánh xạ**: VADER (`compound >= 0.05` -> `positive`, `<= -0.05` -> `negative`, còn lại `neutral`); FinBERT (`id2label` chuẩn); CryptoBERT (`Bullish` -> `positive`, `Neutral` -> `neutral`, `Bearish` -> `negative`).

## 1. Bảng so sánh tổng hợp các cấu hình mô hình

| Cấu hình mô hình | Phiên bản / Revision | Thiết bị | Accuracy (50 bài) | Macro-F1 | Accuracy nhóm nhắc coin trực tiếp | Thời gian TB (ms/bài) |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: |
| **VADER (headline+summary)** | `vaderSentiment@3.3.2` | `cpu` | **`42.00%`** (21/50) | **`0.3848`** | `41.30%` (46 bài) | `3.6 ms` |
| **FinBERT (headline only)** | `ProsusAI/finbert@0bc2ac10dda6` | `cuda` | **`54.00%`** (27/50) | **`0.5399`** | `54.35%` (46 bài) | `33.0 ms` |
| **FinBERT (headline+summary)** | `ProsusAI/finbert@0bc2ac10dda6` | `cuda` | **`80.00%`** (40/50) | **`0.8032`** | `80.43%` (46 bài) | `32.6 ms` |
| **CryptoBERT (headline+summary)** | `ElKulako/cryptobert@9e37c910fe87` | `cuda` | **`48.00%`** (24/50) | **`0.4472`** | `47.83%` (46 bài) | `34.4 ms` |

## 2. Chỉ số chi tiết theo từng lớp của mô hình sản xuất chính (`FinBERT (headline+summary)`)

| Nhãn (Class) | Precision | Recall | F1-Score | Support |
| :--- | ---: | ---: | ---: | ---: |
| `positive` | 1.0000 | 0.7647 | 0.8667 | 17 |
| `neutral` | 0.7778 | 0.8235 | 0.8000 | 17 |
| `negative` | 0.6842 | 0.8125 | 0.7429 | 16 |

## 3. Hiệu chuẩn độ tin cậy (`FinBERT (headline+summary)`)

| Phân nhóm độ tin cậy | Số bài | Accuracy |
| :--- | ---: | ---: |
| Độ tin cậy cao (`p_max >= 0.80`) | 39 | **`87.18%`** |
| Độ tin cậy vừa/thấp (`p_max < 0.80`) | 11 | **`54.55%`** |

## 4. Phân tích các ca bất đồng & lỗi còn lại của mô hình chính

| ID | Coin | Hiện tượng | Tiêu đề & Link gốc | Thủ công | Dự đoán chính | Các mô hình khác |
| ---: | :--- | :--- | :--- | :--- | :--- | :--- |
| 5 | `BTC` | Thành ngữ tương phản (More pain, less gain) | [Bitcoin’s year in summary: More pain, less gain](https://www.coindesk.com/daybook-us/2026/12/18/bitcoin-s-year-in-summary-more-pain-less-gain) | `negative` | **`neutral`** (`0.93`) | VADER=negative, FinBERT=neutral, CryptoBERT=neutral |
| 10 | `BTC` | Đa nghĩa từ vựng kỹ thuật ('Drop Tripwire') | [Bitcoin Developers Drop 'Tripwire' in Revised Quantum-Era Upgrade Plan Dubbed 'Waystone'](https://decrypt.co/385362/bitcoin-developers-drop-tripwire-in-revised-quantum-era-upgrade-plan-dubbed-waystone) | `neutral` | **`negative`** (`0.39`) | VADER=positive, FinBERT=neutral, CryptoBERT=neutral |
| 13 | `ETH` | Cụm từ 'lowest risk' bị bắt nhầm từ 'risk' | [S&P ranks Ethereum lowest risk for DeFi lending, ahead of Solana and Base](https://cointelegraph.com/news/sp-ranks-ethereum-lowest-risk-defi-lending-solana-base?utm_source=rss_feed&utm_medium=rss_tag_solana&utm_campaign=rss_partner_inbound) | `positive` | **`negative`** (`0.94`) | VADER=negative, FinBERT=negative, CryptoBERT=negative |
| 20 | `ETH` | Động từ 'dump proposals' trong quản trị kỹ thuật | [Ethereum developers dump 20 Hegota proposals to prioritize post-quantum security](https://www.theblock.co/news/ecosystems/2026-12-18-ethereum-developers-dump-20-hegota-proposals-prioritize-post-quantum-security-456159) | `neutral` | **`negative`** (`0.96`) | VADER=negative, FinBERT=negative, CryptoBERT=neutral |
| 23 | `SOL` | Liên doanh tài chính truyền thống (SBI, SMFG) | [Japan’s SBI, SMFG launch Solana venture for stablecoins, tokenization](https://cointelegraph.com/news/sbi-smfg-solana-global-stablecoin-tokenization?utm_source=rss_feed&utm_medium=rss_tag_solana&utm_campaign=rss_partner_inbound) | `positive` | **`neutral`** (`0.81`) | VADER=positive, FinBERT=neutral, CryptoBERT=positive |
| 26 | `SOL` | Tấn công khai thác DeFi ($9.86M exploit) | [Hylo offers 10% bounty to recover funds after $9.86M Solana exploit](https://cointelegraph.com/news/hylo-offers-10-bounty-to-recover-funds-after-986m-solana-exploit?utm_source=rss_feed&utm_medium=rss_tag_solana&utm_campaign=rss_partner_inbound) | `negative` | **`neutral`** (`0.86`) | VADER=negative, FinBERT=positive, CryptoBERT=neutral |
| 33 | `XRP` | Giảm nợ giải tỏa rủi ro thanh lý ('Eases Liquidation Risk') | [Will XRP Recover? $20.5 Million Debt Cut Eases Liquidation Risk](https://www.newsbtc.com/altcoin-news/will-xrp-recover-maple-loans/) | `positive` | **`negative`** (`0.77`) | VADER=negative, FinBERT=positive, CryptoBERT=neutral |
| 37 | `XRP` | Quỹ xả hàng ('Funds Shed $32M') | [Will XRP Go Back Up? Funds Shed $32 Million Worth of XRP](https://www.newsbtc.com/altcoin-news/will-xrp-go-back-up/) | `negative` | **`neutral`** (`0.65`) | VADER=positive, FinBERT=positive, CryptoBERT=positive |
| 44 | `HYPE` | Phủ định kép tiếng lóng ('Bet Against the Bears' = Long) | [NEAR Price: Whale Makes $4 Million Bet Against the Bears](https://www.newsbtc.com/altcoin/near-price-whale-4-million-long/) | `positive` | **`negative`** (`0.45`) | VADER=neutral, FinBERT=neutral, CryptoBERT=neutral |
| 50 | `HYPE` | Vùng thanh lý vị thế Short ('Short Liquidations at Risk') | [Bitcoin Price: $257 Million in Short Liquidations at Risk Above $59,900](https://www.newsbtc.com/news/bitcoin/bitcoin-price-short-liquidation-risk/) | `neutral` | **`negative`** (`0.52`) | VADER=positive, FinBERT=neutral, CryptoBERT=neutral |

## 5. Minh chứng tệp xuất
- Bảng dự đoán chi tiết từng bài: `docs/evidence/nv13_predictions_per_article.csv`
- Dữ liệu JSON động cho báo cáo: `docs/evidence/nv13_sentiment_benchmark.json`
- Biểu đồ Ma trận nhầm lẫn & So sánh mô hình: `finbert_confusion_matrix.png`, `sentiment_model_comparison.png`
