# PHẦN III. ỨNG DỤNG BIG DATA VÀ AI TRONG PHÂN TÍCH BIẾN ĐỘNG GIÁ VÀ CẢM XÚC TIN TỨC CRYPTO GẦN THỜI GIAN THỰC

*(Tài liệu này đồng bộ số liệu với bản Word định dạng chuẩn A4 `docs/Bao_cao_Phan_III.docx`)*

## 3.1. Mục tiêu và phạm vi đề tài
- Xây dựng pipeline dữ liệu lớn & AI chạy thực tế từ nguồn dữ liệu đến giao diện cho 5 đồng coin định giá USD: `BTC`, `ETH`, `SOL`, `XRP`, `HYPE`.
- Tổng hợp nến gần thời gian thực **1 giây, 5 giây, 1 phút** bằng **Redpanda + Apache Flink** (và ghép khung **5 phút, 15 phút, 1 giờ** trên Dashboard).
- Phân tích cảm xúc tin tức tiếng Anh bằng **FinBERT** (`ProsusAI/finbert`), lưu trữ đồng bộ trên **SQLite (WAL)** và hiển thị trực quan bằng **Streamlit + Plotly** theo múi giờ Việt Nam (`UTC+7`).
- **Giới hạn phạm vi**: Không giao dịch tự động, không khuyến nghị mua/bán, không gán nhãn trung lập cho khoảng trống dữ liệu, không suy diễn nhân quả.

## 3.2. Thống kê dữ liệu thực tế trong hệ thống
- **Tổng số nến 1 phút trong SQLite**: `5,268` (cùng `13` nến 5s, `22` nến 1s)
- **Tổng số bản tin RSS đã chấm FinBERT (`ProsusAI/finbert@0bc2ac10dda6`)**: `232` bài (`60` positive, `89` neutral, `83` negative; `300` liên kết coin)

| Đồng coin | Số nến 1 phút | Tổng số tin | Positive | Neutral | Negative |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `BTC` | 1,110 | 95 | 23 | 26 | 46 |
| `ETH` | 1,131 | 59 | 19 | 18 | 22 |
| `SOL` | 1,103 | 50 | 14 | 27 | 9 |
| `XRP` | 1,073 | 48 | 14 | 12 | 22 |
| `HYPE` | 851 | 48 | 17 | 24 | 7 |

## 3.3. Minh chứng kiểm thử & thực nghiệm chi tiết
- **NV 12 (Độ trễ & toàn vẹn luồng)**: Xem `docs/evidence/nv12_data_and_streaming_audit.md`
- **NV 13 (Đánh giá FinBERT — Accuracy 73.33%, Macro-F1 0.7317)**: Xem `docs/evidence/nv13_finbert_evaluation.md` và `docs/evidence/finbert_confusion_matrix.png`
- **NV 14 (Biến động giá +5m / +15m / +30m sau tin)**: Xem `docs/evidence/nv14_price_impact.md` và `docs/evidence/price_impact_boxplot.png`
