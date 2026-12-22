# Hướng dẫn Gán nhãn Độc lập Bộ Dữ liệu 121 Bài Tin tức Crypto

- **Ngày trích mẫu & kiểm toán**: `2026-12-22` (`seed=2026`).
- **Kiểm chứng độc lập & chống trùng lặp**:
  - Tổng số bài: **`121` bài báo RSS thực tế** (phân bố cân bằng 5 coin: `BTC: 25`, `ETH: 25`, `SOL: 25`, `HYPE: 24`, `XRP: 22`; đủ 6 tòa soạn: `cointelegraph`, `bitcoinist`, `newsbtc`, `theblock`, `decrypt`, `coindesk`).
  - Trùng lặp với tập 50 bài ban đầu (`finbert_eval_benchmark.jsonl`): **`0` URL trùng, `0` tiêu đề chuẩn hóa trùng**.
  - Trùng lặp nội bộ trong 121 bài: **`0` `news_key` trùng, `0` URL trùng, `0` tiêu đề chuẩn hóa trùng**.
  - Mọi bài đều đã qua kiểm tra nhắc trực tiếp tên/ticker coin trong văn bản (`coin_in_text = True`).
- **Nguyên tắc gán nhãn mù (Blind Dual-Annotation)**: Hai phiếu `docs/annotation/sheet_annotator_A.csv` và `docs/annotation/sheet_annotator_B.csv` **không chứa** bất kỳ dự đoán, xác suất hay nhãn nào của FinBERT, CryptoBERT hoặc VADER. Hai người gán nhãn **không trao đổi** trong lúc chấm vòng 1.

---

## 1. Cấu trúc tệp CSV và cột nhãn bắt buộc

Mỗi người chỉ điền cột **`article_sentiment_label`** (và `notes` nếu cần) của phiếu được phân công (`sheet_annotator_A.csv` cho Người A, `sheet_annotator_B.csv` cho Người B) bằng chữ thường chính xác: `positive`, `neutral`, hoặc `negative`. Không xóa/đổi thứ tự dòng, không sửa `item_id` hay `news_key`.

1. **`article_sentiment_label`** *(Cảm xúc tổng thể của bài báo)*: Đánh giá sắc thái chung dựa trên cả `headline` **và** `summary`.
2. **`coin_impact_label`** *(Không dùng ở vòng này, để trống)*: Đánh giá tác động riêng đối với đồng coin ghi trong cột `primary_coin`.
3. **`notes`** *(Tùy chọn)*: Ghi chú ngắn các ca khó, hai vế trái chiều hoặc cần thảo luận khi hòa giải.

---

## 2. Định nghĩa 3 nhãn chuẩn & Xử lý các tình huống khó (Edge Cases)

| Nhãn | Tiêu chí nhận diện | Ví dụ điển hình |
| :--- | :--- | :--- |
| **`positive`** | Tín hiệu tích cực rõ rệt cho tài sản/thị trường: dòng vốn ETF vào ròng, phê duyệt pháp lý, tổ chức lớn mua tích lũy, nâng cấp kỹ thuật thành công, tăng trưởng TVL/doanh thu/người dùng mạnh, đảo chiều tăng rõ. | *"Strategy buys 1,500 BTC, lifting bitcoin treasury holdings..."* → `positive` |
| **`negative`** | Tín hiệu tiêu cực rõ rệt: tấn công hack/exploit, rút vốn ròng ETF, kiện tụng/cấm đoán pháp lý, thanh lý đòn bẩy hàng loạt, sự cố sập mạng, lao dốc giá hoặc mất niềm tin thị trường. | *"XRP funds shed \$32M in weekly outflows as sell-off deepens"* → `negative` |
| **`neutral`** | Tường thuật sự kiện trung tính, tổng hợp tin ngày, lịch nâng cấp/mở khóa theo thông lệ, phân tích hai chiều cân bằng, hoặc câu hỏi dự báo không nghiêng hẳn về hướng nào. | *"Bitcoin trades flat near \$45K ahead of Fed minutes release"* → `neutral` |

### Quy tắc xử lý 5 tình huống dễ gây nhầm lẫn
1. **Tin khắc phục sau sự cố hack/exploit** (ví dụ treo thưởng thu hồi vốn sau vụ mất \$9,86M): Nếu trọng tâm tin vẫn là thiệt hại/rủi ro bảo mật nghiêm trọng chưa khắc phục hoàn toàn → chấm **`negative`** (không chấm `positive` chỉ vì từ *"bounty"* hoặc *"recovery"*).
2. **Tiêu đề hai vế trái chiều** (ví dụ *"Hyperliquid weekly fees hit record \$39M as HYPE price falls"*):
   - Đọc kỹ `summary` để xác định trọng tâm tác động. Nếu hai vế đối lập cân bằng → chấm **`neutral`** cho `article_sentiment_label`; nếu vế giá giảm trực tiếp áp đảo trong `summary` → chấm **`negative`** cho `coin_impact_label`.
3. **Tin đa coin so sánh ngược chiều** (ví dụ *"ETH climbs while BTC slips"*):
   - `coin_impact_label` bám sát **`primary_coin`** (với `ETH` là `positive`, với `BTC` là `negative`); `article_sentiment_label` phản ánh sắc thái chung toàn bài (thường `neutral` nếu cân bằng).
4. **Từ vựng kỹ thuật dễ gây hiểu lầm**: Cụm *"developers dump 20 proposals"* (loại bỏ đề xuất thừa trong nâng cấp kỹ thuật) là quy trình quản trị bình thường → **`neutral`**, không phải bán tháo (`dump`) token. Cụm *"lowest risk"* là tích cực → **`positive`**.
5. **Tiêu đề dạng câu hỏi giật tít** (ví dụ *"Will XRP Go Back Up?"*): Bắt buộc đọc `summary` — nếu `summary` nêu dữ kiện bán tháo/rút vốn rõ rệt thì chấm theo dữ kiện `summary`, nếu chỉ nêu hai kịch bản mở thì chấm **`neutral`**.

---

## 3. Quy trình tự động hóa hoàn toàn sau khi 2 thành viên chấm xong

Sau khi Người A hoàn thành `docs/annotation/sheet_annotator_A.csv` và Người B hoàn thành `docs/annotation/sheet_annotator_B.csv`:

### Bước 1 — Kiểm tra tính đầy đủ, tính Cohen's Kappa TRƯỚC hòa giải & xuất danh sách bất đồng
```powershell
.venv\Scripts\python experiments/eval_121_after_annotation.py --stage kappa
```
- Tự động kiểm tra thiếu ô / nhãn sai chính tả (dừng an toàn nếu chưa điền đủ 121 dòng ở cả 2 phiếu).
- Tính **Cohen's Kappa trước khi hòa giải** và tỷ lệ đồng thuận thô cho cả `article_sentiment_label` và `coin_impact_label` → lưu tại `docs/annotation/inter_annotator_kappa_full.json`.
- Tự động xuất các dòng bất đồng về `article_sentiment_label` ra `docs/annotation/disagreements_to_reconcile.csv` (cần hòa giải) và về `coin_impact_label` ra `disagreements_to_reconcile_coin_impact_label.csv` (để tham khảo).

### Bước 2 — Hòa giải các ca bất đồng (Con người thực hiện)
- Hai thành viên (cùng thành viên thứ 3 nếu cần) xem từng dòng trong `docs/annotation/disagreements_to_reconcile.csv`, thảo luận dựa trên mục 2 ở trên và điền nhãn thống nhất (`positive` / `neutral` / `negative`) vào cột `reconciled_label`.

### Bước 3 — Tự động hợp nhất tập chuẩn 121 bài & đánh giá lại toàn bộ 4 mô hình Sentiment
```powershell
.venv\Scripts\python experiments/eval_121_after_annotation.py --stage evaluate
```
- Tự động hợp nhất thành `docs/annotation/gold_121_articles.jsonl`.
- Nếu không hòa giải các ca bất đồng, thêm `--agreed-only` để chỉ đánh giá trên những bài hai lượt chấm trùng nhau (`gold_agreed_articles.jsonl`).
- Tự động chạy lại cả 4 cấu hình (`VADER`, `FinBERT headline`, `FinBERT headline+summary`, `CryptoBERT`) trên toàn bộ 121 bài thật, đồng thời tự động tính: **Accuracy & Macro-F1 + 95% CI (Wilson & Bootstrap)**, **kiểm định McNemar ghép cặp**, **phân tích tác động `summary`**, **tỷ lệ bao phủ & Accuracy nhóm `confidence >= 0,80`** và xuất toàn bộ kết quả + biểu đồ vào `docs/evidence/eval_121/`.
