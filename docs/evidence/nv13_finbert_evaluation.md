# NV 13 — Kết quả đánh giá mô hình FinBERT trên 50 bài báo RSS Crypto thực tế

- **Thời điểm chạy**: `2026-12-19 07:13:49 UTC`
- **Mô hình**: `ProsusAI/finbert@0bc2ac10dda6`
- **Bộ mẫu đối chiếu**: `50` bài báo thực tế trích từ 6 nguồn RSS (`coindesk`, `cointelegraph`, `decrypt`, `theblock`, `bitcoinist`, `newsbtc`), chia đều `10` bài cho mỗi đồng coin (`BTC, ETH, SOL, XRP, HYPE`)
- **Accuracy tổng thể**: **`54.00%`** (`27/50` câu đúng)
- **Macro-F1**: **`0.5399`**

## 1. Chỉ số Precision / Recall / F1 theo từng nhãn

| Nhãn (Class) | Precision | Recall | F1-Score | Số mẫu (Support) |
| :--- | ---: | ---: | ---: | ---: |
| `positive` | 0.4118 | 0.4118 | 0.4118 | 17 |
| `neutral` | 0.5455 | 0.7059 | 0.6154 | 17 |
| `negative` | 0.7273 | 0.5000 | 0.5926 | 16 |

## 2. Hiệu chuẩn theo ngưỡng Độ tin cậy (Confidence Calibration)

| Phân nhóm độ tin cậy FinBERT | Số lượng tin | Số câu đúng | Độ chính xác (Accuracy) | Ý nghĩa ứng dụng trên Dashboard |
| :--- | ---: | ---: | ---: | :--- |
| **Độ tin cậy cao (`p_max >= 0.80`)** | 32 | 19 | **`59.38%`** | Đáng tin cậy để kích hoạt cảnh báo cảm xúc mạnh |
| **Độ tin cậy vừa/thấp (`p_max < 0.80`)** | 18 | 8 | **`44.44%`** | Thường rơi vào tiêu đề đa nghĩa / giật tít câu hỏi |

## 3. Độ chính xác theo từng đồng coin

| Đồng coin | Số bài mẫu | Số bài FinBERT khớp nhãn người gán | Accuracy |
| :--- | ---: | ---: | ---: |
| `BTC` | 10 | 5 | `50.0%` |
| `ETH` | 10 | 5 | `50.0%` |
| `SOL` | 10 | 6 | `60.0%` |
| `XRP` | 10 | 7 | `70.0%` |
| `HYPE` | 10 | 4 | `40.0%` |

## 4. Ma trận nhầm lẫn (Confusion Matrix)

*(Hàng: nhãn thực tế gán thủ công · Cột: nhãn FinBERT dự đoán · Biểu đồ: `finbert_confusion_matrix.png`)*

| Thực tế \ Dự đoán | `positive` | `neutral` | `negative` |
| :--- | ---: | ---: | ---: |
| **`positive`** | 7 | 8 | 2 |
| **`neutral`** | 4 | 12 | 1 |
| **`negative`** | 6 | 2 | 8 |

## 5. Phân tích các trường hợp lệch miền ngôn ngữ Crypto (Domain-Shift Error Analysis)

| ID | Coin | Nguồn | Hiện tượng ngôn ngữ | Tiêu đề & Link gốc | Thủ công | FinBERT (`+` / `=` / `-`) |
| ---: | :--- | :--- | :--- | :--- | :--- | :--- |
| 2 | `BTC` | `coindesk` | Phục hồi thị trường | [Live updates: Bitcoin pulls off worst levels as stocks move higher](https://www.coindesk.com/tech/2026/12/18/live-updates-bitcoin-slips-to-usd44-000-as-tech-stocks-hold-most-of-thursday-s-gains) | `positive` | **`negative`** (`0.44/0.03/0.53`) |
| 3 | `BTC` | `cointelegraph` | Chi phí khai thác | [Texas adopts new power grid fees for Bitcoin miners, AI data centers](https://cointelegraph.com/news/texas-adopts-new-power-grid-fees-bitcoin-miners-ai-data-centers?utm_source=rss_feed&utm_medium=rss_tag_bitcoin&utm_campaign=rss_partner_inbound) | `negative` | **`neutral`** (`0.22/0.76/0.02`) |
| 4 | `BTC` | `coindesk` | Thắt chặt tiền tệ | [Bank of Japan lifts rates to 31-year high as global tightening picks up](https://www.coindesk.com/markets/2026/12/18/bank-of-japan-lift-rates-to-31-year-high-as-global-tightening-continues-bitcoin-barely-budges) | `negative` | **`positive`** (`0.90/0.04/0.06`) |
| 5 | `BTC` | `coindesk` | Thành ngữ tương phản (More pain, less gain) | [Bitcoin’s year in summary: More pain, less gain](https://www.coindesk.com/daybook-us/2026/12/18/bitcoin-s-year-in-summary-more-pain-less-gain) | `negative` | **`neutral`** (`0.19/0.73/0.08`) |
| 8 | `BTC` | `decrypt` | Di chuyển ví ngủ đông (On-chain) | [Bitcoin Whale Moves $23 Million in BTC After 15 Years of Dormancy](https://decrypt.co/385375/bitcoin-whale-moves-23-million-btc-15-years-dormancy) | `neutral` | **`positive`** (`0.63/0.32/0.04`) |
| 11 | `ETH` | `cointelegraph` | Hợp tác bảo mật hệ sinh thái | [Base forms quantum security group with Coinbase, Ledger and Uniswap](https://cointelegraph.com/news/base-forms-quantum-security-group-with-coinbase-ledger-and-uniswap?utm_source=rss_feed&utm_medium=rss&utm_campaign=rss_partner_inbound) | `positive` | **`neutral`** (`0.04/0.95/0.01`) |
| 13 | `ETH` | `cointelegraph` | Cụm từ 'lowest risk' bị bắt nhầm từ 'risk' | [S&P ranks Ethereum lowest risk for DeFi lending, ahead of Solana and Base](https://cointelegraph.com/news/sp-ranks-ethereum-lowest-risk-defi-lending-solana-base?utm_source=rss_feed&utm_medium=rss_tag_solana&utm_campaign=rss_partner_inbound) | `positive` | **`negative`** (`0.27/0.34/0.39`) |
| 18 | `ETH` | `cointelegraph` | Xử lý nợ xấu sau exploit | [Aave weighs $53M treasury contribution to clear Kelp debt on Ethereum](https://cointelegraph.com/news/aave-weighs-treasury-contribution-clear-kelp-exploit-debt?utm_source=rss_feed&utm_medium=rss_tag_ethereum&utm_campaign=rss_partner_inbound) | `negative` | **`positive`** (`0.80/0.18/0.01`) |
| 19 | `ETH` | `coindesk` | Chuẩn bị kỹ thuật dài hạn | [Coinbase’s Base enlists Aave, Uniswap and 31 others to prepare for quantum threats](https://www.coindesk.com/tech/2026/12/17/coinbase-s-base-enlists-aave-uniswap-and-31-others-to-prepare-for-quantum-threats) | `neutral` | **`positive`** (`0.54/0.45/0.01`) |
| 20 | `ETH` | `theblock` | Động từ 'dump proposals' trong quản trị kỹ thuật | [Ethereum developers dump 20 Hegota proposals to prioritize post-quantum security](https://www.theblock.co/news/ecosystems/2026-12-18-ethereum-developers-dump-20-hegota-proposals-prioritize-post-quantum-security-456159) | `neutral` | **`negative`** (`0.01/0.08/0.91`) |
| 23 | `SOL` | `cointelegraph` | Liên doanh tài chính truyền thống (SBI, SMFG) | [Japan’s SBI, SMFG launch Solana venture for stablecoins, tokenization](https://cointelegraph.com/news/sbi-smfg-solana-global-stablecoin-tokenization?utm_source=rss_feed&utm_medium=rss_tag_solana&utm_campaign=rss_partner_inbound) | `positive` | **`neutral`** (`0.12/0.87/0.01`) |
| 24 | `SOL` | `cointelegraph` | Phát triển RWA | [‘Memecoins had to walk’ so tokenized RWAs could run: Solana exec](https://cointelegraph.com/interview/memecoins-had-to-walk-so-tokenized-rwas-could-run-solana-exec?utm_source=rss_feed&utm_medium=rss_tag_solana&utm_campaign=rss_partner_inbound) | `positive` | **`neutral`** (`0.03/0.94/0.03`) |
| 26 | `SOL` | `cointelegraph` | Tấn công khai thác DeFi ($9.86M exploit) | [Hylo offers 10% bounty to recover funds after $9.86M Solana exploit](https://cointelegraph.com/news/hylo-offers-10-bounty-to-recover-funds-after-986m-solana-exploit?utm_source=rss_feed&utm_medium=rss_tag_solana&utm_campaign=rss_partner_inbound) | `negative` | **`positive`** (`0.84/0.15/0.01`) |
| 30 | `SOL` | `newsbtc` | Thông báo nâng cấp Validator | [Solana News: Developers Issue Urgent Upgrade Notice to Mainnet Validators](https://www.newsbtc.com/altcoin-news/solana-news-urgent-validator-upgrade/) | `neutral` | **`positive`** (`0.81/0.16/0.03`) |
| 31 | `XRP` | `bitcoinist` | Mở rộng cho vay tổ chức trên XRPL | [XRP Ledger Takes Another Step Toward Institutional Lending — Could This Change XRP’s Future?](https://bitcoinist.com/xrp-ledger-takes-another-step-toward-institutional-lending-could-this-change-xrps-future/) | `positive` | **`neutral`** (`0.22/0.77/0.01`) |
| 34 | `XRP` | `bitcoinist` | Giá lao dốc mạnh | [XRP Price Plunges 22.5%: Is Binance’s Selling Pressure Finally Easing?](https://bitcoinist.com/xrp-price-binance-deposit-gap/) | `negative` | **`positive`** (`0.47/0.21/0.31`) |
| 37 | `XRP` | `newsbtc` | Quỹ xả hàng ('Funds Shed $32M') | [Will XRP Go Back Up? Funds Shed $32 Million Worth of XRP](https://www.newsbtc.com/altcoin-news/will-xrp-go-back-up/) | `negative` | **`positive`** (`0.65/0.19/0.16`) |
| 41 | `HYPE` | `newsbtc` | Doanh thu giao thức vượt trội | [Hyperliquid’s $748 Million Revenue Beats Ethereum, Solana and BNB Chain Combined](https://www.newsbtc.com/crypto-news/hyperliquid-revenue-blackrock-report/) | `positive` | **`neutral`** (`0.28/0.71/0.01`) |
| 42 | `HYPE` | `cointelegraph` | Đưa vào rổ ETF tổ chức | [Franklin Templeton makes room for HYPE in crypto index ETF](https://cointelegraph.com/news/franklin-templeton-hype-crypto-index-etf?utm_source=rss_feed&utm_medium=rss_tag_hyperliquid&utm_campaign=rss_partner_inbound) | `positive` | **`neutral`** (`0.10/0.88/0.02`) |
| 43 | `HYPE` | `cointelegraph` | Nâng cấp lộ trình bảo mật | [Hyperliquid’s post-quantum technical proposal expected in Q1 2027](https://cointelegraph.com/news/hyperliquid-post-quantum-technical-proposal-q1-2027?utm_source=rss_feed&utm_medium=rss_tag_hyperliquid&utm_campaign=rss_partner_inbound) | `positive` | **`neutral`** (`0.04/0.94/0.01`) |
| 44 | `HYPE` | `newsbtc` | Phủ định kép tiếng lóng ('Bet Against the Bears' = Long) | [NEAR Price: Whale Makes $4 Million Bet Against the Bears](https://www.newsbtc.com/altcoin/near-price-whale-4-million-long/) | `positive` | **`neutral`** (`0.06/0.92/0.02`) |
| 45 | `HYPE` | `cointelegraph` | Tín hiệu trái chiều (phí kỷ lục nhưng giá HYPE giảm) | [Hyperliquid weekly fees hit record $39M as HYPE price falls](https://cointelegraph.com/news/hyperliquid-fees-record-hype-price-decline?utm_source=rss_feed&utm_medium=rss_tag_hyperliquid&utm_campaign=rss_partner_inbound) | `negative` | **`positive`** (`0.89/0.08/0.03`) |
| 47 | `HYPE` | `cointelegraph` | Ra mắt danh mục ETP thị trường Ý | [Bitwise lines up 10 crypto ETPs for Italy’s retail market](https://cointelegraph.com/news/bitwise-crypto-etps-italy-retail-market?utm_source=rss_feed&utm_medium=rss_tag_hyperliquid&utm_campaign=rss_partner_inbound) | `neutral` | **`positive`** (`0.91/0.08/0.01`) |
