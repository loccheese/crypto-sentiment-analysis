# Yêu cầu triển khai Phần III – Big Data và phân tích cảm xúc tin tức crypto

Tôi xác nhận triển khai **toàn bộ Phần III**, gồm cả công việc của Tuấn, Lộc và thành viên phụ trách sentiment. Hãy trực tiếp nghiên cứu nguồn, sửa code trong repo hiện tại, chạy thực nghiệm, kiểm tra kết quả, hoàn thiện Dashboard và xuất báo cáo Word. Bắt đầu ngay trong lượt này. Không dừng ở bản nhận xét, kế hoạch hoặc danh sách script để tôi tự chạy.

## 1. Phạm vi và cách làm

- Chỉ làm Phần III. Không sửa, chạy lại, viết báo cáo hay tạo đầu ra Phần I (Embedding, PCA) và Phần II (RAG). Nếu dùng chung README, cấu hình hoặc trình tạo Word, chỉ sửa phần liên quan đến III và giữ nguyên đầu ra I, II. Hai Google Docs chỉ dùng để tham khảo.
- Đọc [tài liệu nguồn tham khảo](https://docs.google.com/document/d/19rGZ6I9Qdaz1mmFsyUU3pA25kcu0c231iy_W4xa66Q4/edit) theo chủ đề, kể cả các nguồn về crypto nằm ở đầu tài liệu. Trong [nhận xét và công việc cần làm thêm](https://docs.google.com/document/d/1UTKFzoS5OObF6IwgFvijrRH6u4JrVcVuvK0LEuWJsA4/edit), lấy mục III.A–E và các nội dung liên quan đến Phần III ở mục IV–VII. Phân công theo người không giới hạn phạm vi triển khai.
- Kiểm tra HEAD, git status, dữ liệu, môi trường và lệnh chạy thật. Dùng 76cd68b2 làm mốc đối chiếu nếu có. Giữ nguyên thay đổi đang làm của các thành viên, dữ liệu gốc và kết quả cũ. Không reset, tự push hay công khai dữ liệu. Ghi kết quả mới theo từng lần chạy.
- Lập bảng theo dõi ngắn gồm yêu cầu, hiện trạng, việc đã làm, lệnh kiểm tra, tệp minh chứng và trạng thái. Cập nhật bảng trong lúc thực hiện. Nếu máy hỗ trợ, khởi động sớm luồng thu thập dữ liệu thật, tránh chạy trùng, rồi tiếp tục các việc khác song song. Ghi rõ mốc đổi phiên bản và xử lý lại dữ liệu nếu quy tắc thay đổi.
- Ưu tiên tính đúng của dữ liệu, thu thập thật, thực nghiệm và khả năng chạy lại trước hạn 25/12. Nếu một việc bị chặn, xử lý các việc độc lập còn lại. Phân biệt rõ đã viết code, đã chạy, đã kiểm chứng và đang chờ. Chỉ hỏi khi thực sự cần quyền, dữ liệu hoặc quyết định của tôi.

## 2. Sửa lỗi và kiểm tra dữ liệu trước khi rút kết luận

1. Đối chiếu eval_sentiment.py, score.py, finbert_eval_benchmark.jsonl và kết quả NV13/NV14. Nếu có Doi_chieu_50_tin_NV13_NV14.csv thì dùng để kiểm tra chéo. Tái lập đúng 50 bài ban đầu trước khi mở rộng mẫu. Kiểm tra mã bài, URL, tiêu đề, coin, bản ghi trùng, tóm tắt bị thiếu hoặc đã thay đổi, phiên bản mô hình, tiền xử lý, cắt văn bản và ánh xạ nhãn. Xuất bảng từng bài có nhãn chuẩn, dự đoán cũ và mới cùng nguyên nhân bất đồng nếu xác minh được.
2. Các số 27/50, 40/50 và 22/50 bất đồng là mốc đối chiếu cũ. Mức 80% đến từ nhãn đã lưu ở NV14. Chỉ kết luận về ảnh hưởng của tóm tắt sau khi chạy hai cấu hình FinBERT trên cùng bài và cố định các yếu tố khác. Nếu không phục hồi được tóm tắt gốc, nêu rõ giới hạn tái lập. Báo cáo riêng nhóm có tóm tắt.
3. Dùng chung một hàm ghép giá cho price_impact.py và queries.py. Giữ published_at chính xác theo UTC, xác minh timestamp nguồn là đầu hay cuối nến. Với nến một phút ghi theo đầu nến, tính candle_end = minute_start_utc + 60 giây. Chọn nến gần nhất có candle_end <= published_at + h tại mọi mốc h. Lưu mốc đích, nến chọn, độ lệch và lý do loại nếu quá cũ hoặc thiếu. Không dùng nến đang mở. Ví dụ tin lúc 10:00:45 chỉ được lấy giá gốc từ nến đóng lúc 10:00:00 hoặc sớm hơn trong giới hạn cho phép.
4. Mở rộng backfill_ohlc.py đến ít nhất 30 phút trước và 60 phút sau tin, cộng đệm lấy nến gốc. Kiểm tra giới hạn lịch sử của nguồn, khoảng trống từng phút, trùng nến, độ phủ từng coin và từng mốc. Với Volume Ratio, dùng hai cửa sổ 15 phút trước và sau, loại nến vắt qua thời điểm công bố khỏi cả hai phía, ghi quy tắc xử lý thiếu dữ liệu và mẫu số bằng 0. Không biến dữ liệu thiếu thành khối lượng 0. Xuất bảng số mẫu hợp lệ và bị loại trước/sau sửa.
5. Rà mẫu 44 NEAR/HYPE và các tin tương tự. Kiểm tra nội dung, nguồn, tag và quy tắc gắn coin. Lưu dấu vết sửa, tránh ngoại lệ theo số thứ tự mẫu. Tách cảm xúc toàn bài khỏi tác động kỳ vọng lên từng coin. Phân biệt số bài duy nhất, số cặp bài–coin và số quan sát hợp lệ ở mỗi mốc. Không coi các cặp cùng bài là độc lập. Theo quy ước hiện tại, nhóm dưới 30 quan sát chỉ mô tả thăm dò. Vượt ngưỡng này vẫn phải kiểm tra giả định.

## 3. Đánh giá sentiment

- Chạy VADER, FinBERT chỉ tiêu đề, FinBERT tiêu đề kèm tóm tắt và CryptoBERT tiêu đề kèm tóm tắt. Nêu đầu vào VADER, thống nhất văn bản khi so sánh giữa các mô hình, quy tắc thiếu tóm tắt, ngưỡng và ánh xạ Positive/Neutral/Negative. Ghi phiên bản, thiết bị và cách đo thời gian.
- Báo cáo Accuracy, Precision/Recall/F1 và số mẫu theo lớp, Macro-F1, confusion matrix, thời gian mỗi bài và phân tích các ca bất đồng. Xuất dự đoán từng bài, bảng tổng hợp và biểu đồ từ kết quả chạy thật.
- Chuẩn bị bộ 100–150 bài nếu đủ dữ liệu cho BTC, ETH, SOL, XRP, HYPE sau khi xác minh danh sách coin hiện hành. Tách dữ liệu chỉnh quy tắc khỏi tập đánh giá. Soạn hướng dẫn, hai phiếu gán nhãn độc lập không hiển thị dự đoán, script nhập và kiểm tra nhãn. Chỉ tính Cohen’s Kappa trên hai bộ nhãn người thật trước hòa giải. Nếu chưa có, chạy phần đánh giá trên nhãn thật sẵn có, bàn giao phiếu còn thiếu và không giả lập kết quả đồng thuận.

## 4. Hiệu năng Big Data và khả năng phục hồi

- Thu thập thật 12–24 giờ nếu môi trường cho phép. Ghi thời lượng quan sát thực tế, giao dịch theo coin, nến 1s/5s/1m, tin theo nguồn và coin, tỷ lệ trùng trước/sau xử lý, dữ liệu thiếu, throughput, CPU, RAM và P50/P95/P99 độ trễ. Không ngoại suy số liệu của phiên ngắn thành phiên dài.
- Đo riêng Kraken → Collector, Collector → Redpanda, kết thúc cửa sổ → Flink xuất nến, Flink → SQLite, SQLite → Dashboard và RSS → FinBERT. Ghi cách đo, đồng bộ thời gian và số mẫu. Phân biệt nến một giây với chu kỳ làm mới giao diện. Không dùng độ trễ chặng đầu làm độ trễ toàn hệ thống.
- Viết **và chạy** kiểm thử tải trong môi trường riêng với topic, consumer group và cơ sở dữ liệu tách biệt. Thử lần lượt 10, 100, 500, 1.000, 3.000 giao dịch/giây theo khả năng máy, mục tiêu ba lần mỗi mức. Ghi tải yêu cầu và thực đạt, thông lượng đầu ra, độ trễ, CPU/RAM, tồn đọng, thiếu/trùng và sai lệch OHLCV so với dữ liệu đầu vào đã biết. Lưu cấu hình, log và bảng kết quả từng lần. Không trộn dữ liệu mô phỏng vào nghiên cứu tài chính.
- Chỉ trên môi trường thử nghiệm cô lập, thử dừng rồi khởi động lại Redpanda, khởi động lại Flink, phát lại giao dịch, gửi dữ liệu đến muộn quanh ngưỡng watermark thực tế và tin RSS trùng. Đo thời gian phục hồi, xử lý bù, thiếu/trùng, độ chính xác đầu ra. Không ngắt luồng thu thập thật. Nếu thiếu Docker hoặc tài nguyên, hoàn thiện bộ chạy, kiểm thử phần chạy được và ghi rõ lệnh cùng điều kiện để tái hiện.

## 5. Nghiên cứu tài chính và Event Study

Mỗi câu hỏi phải có định nghĩa biến, mẫu dùng, bảng hoặc hình, nhận xét và giới hạn. Không suy diễn quan hệ nhân quả.

| Câu hỏi | Cách trả lời |
| --- | --- |
| RQ1. Tin tích cực có đi kèm lợi suất cao hơn tin tiêu cực? | So sánh R(h) = 100 × (P(t+h)/P(t) − 1) giữa các nhóm, nêu chênh lệch tích cực trừ tiêu cực và khoảng tin cậy. |
| RQ2. Cảm xúc mạnh có đi kèm biến động lớn? | Định nghĩa rõ độ mạnh, chẳng hạn trị tuyệt đối của xác suất tích cực trừ xác suất tiêu cực. Phân tích với trị tuyệt đối của R(h). |
| RQ3. Khối lượng thay đổi thế nào sau tin? | So sánh theo cặp trước/sau 15 phút, báo cáo tỷ lệ khối lượng, trung vị, độ phủ và số mẫu loại. |
| RQ4. Mối liên hệ khác nhau thế nào giữa các coin? | Phân tách từng coin, ghi cả số bài và số cặp, lưu ý nhóm nhỏ. |
| RQ5. Kết quả còn giữ khi điều chỉnh theo thị trường? | Với altcoin, tính R_coin − R_BTC trên cùng khoảng thời gian và so sánh trên cùng tập mẫu ghép được. Giải thích hạn chế của BTC làm đại diện. |

- Vẽ ba đường lợi suất tích lũy trung bình theo nhóm cảm xúc từ −30 đến +60 phút, ghi mốc chuẩn hóa, đường t₀, số mẫu theo mốc và cách xử lý thiếu dữ liệu. Phân biệt lợi suất thô với lợi suất bất thường tích lũy (CAR). Nếu báo cáo CAR, nêu rõ mô hình tham chiếu và cách cộng dồn lợi suất bất thường từng khoảng, tránh cộng lặp lợi suất đã tích lũy.
- Chốt trước mốc chính, mốc phụ và nhóm kiểm định. Dùng Spearman, Kruskal–Wallis khi phù hợp, bootstrap theo bài báo giữ các coin cùng bài trong một cụm, hiệu chỉnh Holm cho nhiều kiểm định và kiểm tra độ nhạy theo cửa sổ, độ lệch ghép nến và sự kiện chồng lấn. Không dùng kiểm định giả định độc lập trực tiếp trên các cặp phụ thuộc. Ưu tiên mô tả và khoảng tin cậy nếu mẫu ít. Báo cáo cả kết quả không có ý nghĩa thống kê. Với p ≥ 0,05 ở mức 5%, viết “chưa đủ bằng chứng bác bỏ H₀ trên mẫu hiện tại”.
- Chỉ khi các mục chính đã hoàn tất và đủ lịch sử, thử dự báo hướng giá với lớp phổ biến nhất, Logistic Regression A dùng giá và khối lượng, B thêm sentiment, Random Forest dùng cả hai. Chia theo thời gian, tránh chồng lấn nhãn, chỉ dùng thông tin đã có ở thời điểm dự báo, giữ tập kiểm tra cuối độc lập. Nếu thiếu điều kiện, trình bày lý do hoãn. Không mở rộng sang LSTM.

## 6. Dashboard, báo cáo và nghiệm thu

- Hoàn thiện bốn tab. Market Overview hiển thị giá, biến động, khối lượng của năm coin. News & Sentiment có nguồn, thời gian, coin, nhãn và độ tin cậy. Event Study cho chọn bài và coin, xem giá cùng khối lượng trước/sau tin, đánh dấu t₀ và nến thực chọn. System Monitoring hiển thị thông lượng, độ trễ, số bản ghi, trạng thái cập nhật và thời điểm dữ liệu mới nhất. Kiểm tra cả trường hợp thiếu dữ liệu.
- Đồng bộ README Phần III, NV11, NV16, scripts/start_news.ps1, scripts/start_streaming.ps1 và khai báo trực tiếp scipy nếu dùng. Sửa build_report_part3.py và phần liên quan trong build_task_docs.py. Mọi con số thực nghiệm, bảng, hình và nhận xét phụ thuộc kết quả phải lấy từ cùng bộ đầu ra. Không tái sử dụng kết luận cũ khi số liệu đổi.
- Chạy kiểm thử hồi quy cho tin đúng đầu phút, giữa phút, nến quá cũ, thiếu nến, khối lượng trước bằng 0, tin trùng, tin đa coin và thiếu giá BTC. Đối chiếu cùng một sự kiện trên script, Dashboard và báo cáo. Mở kiểm tra Word đã xuất, bảng và ảnh. Chạy thử quy trình theo README trong môi trường hiện có.
- Bàn giao mã nguồn, hướng dẫn chạy lại trên Windows/PowerShell, cấu hình và phiên bản, kết quả CSV/JSON, log, biểu đồ, ảnh Dashboard thật nếu chụp được, báo cáo Word riêng Phần III bằng tiếng Việt và bảng nghiệm thu. Báo cáo trình bày câu hỏi, kiến trúc, dữ liệu, phương pháp, kết quả, hạn chế và tài liệu tham khảo. Nếu phiên dài còn chạy, cung cấp tiến độ thực, cách theo dõi và lệnh tái tạo báo cáo sau khi hoàn tất.
- Cuối lượt, trả lời ngắn gọn những gì đã sửa, thực nghiệm đã chạy với số liệu thực, đường dẫn từng sản phẩm, việc còn thiếu và lý do. Kiểm tra git diff để xác nhận Phần I và II được giữ nguyên. Không tuyên bố hoàn tất hạng mục chưa có bằng chứng.

## Phụ lục nguồn cần kiểm tra

Các liên kết dưới đây được lọc từ tài liệu nhóm cung cấp. Ưu tiên đọc trực tiếp nguồn về hiệu năng, sentiment và nghiên cứu sự kiện trước khi thiết kế thực nghiệm. Ghi rõ nguồn nào đọc được toàn văn, nguồn nào chỉ có mô tả, ý tưởng nào được áp dụng và điểm khác với dữ liệu nhóm. Không sao chép code, lời văn hay số đo của nhóm khác. Không trích dẫn như đã đọc nếu không truy cập được.

- [Bài D22 của PTIT – cách tổ chức Dashboard và đánh giá mô hình](https://www.studocu.vn/vn/document/hoc-vien-cong-nghe-buu-chinh-vien-thong/co-so-du-lieu/bao-cao-bai-tap-lon-fia1471-xay-dung-dashboard-du-doan-tien-ma-hoa/154859820)
- [Bài giảng PTIT – bối cảnh học phần](https://dlib.ptit.edu.vn/handle/HVCNBCVT/4482)
- [Danh mục khóa luận PTIT – tìm nghiên cứu FinBERT trên VNM](https://dlib.ptit.edu.vn/handle/HVCNBCVT/2232)
- [Trần Quốc Khánh, PTIT – thiết kế đối chứng có và không có sentiment](https://jstic.ptit.edu.vn/jstic-ptit/files/journals/1/articles/1682/6734555dc091d.pdf)
- [Nhóm 3 – báo cáo hiệu năng Flink](https://github.com/shinohara-tran/DA-Class3-Group3/blob/HEAD/report/III10_do_tre_thong_luong.md)
- [Nhóm 3 – cách đo độ trễ](https://github.com/shinohara-tran/DA-Class3-Group3/blob/HEAD/part3/flink/measure_latency.py)
- [Nhóm 3 – thiết kế so sánh sentiment](https://github.com/shinohara-tran/DA-Class3-Group3/blob/HEAD/part3/compare_sentiment_models.py)
- [Nhóm 3 – tham khảo dự báo nếu đủ điều kiện](https://github.com/shinohara-tran/DA-Class3-Group3/blob/HEAD/report/Muc_3_5_Mo_hinh_du_bao.docx)
- [Chang-1205 – Event Study, kiểm định và độ nhạy](https://github.com/Chang-1205/Phan-III/blob/HEAD/data/news/evaluation_report.md)
- [IT4931 – kiến trúc và triển khai Big Data](https://github.com/cuongct924/crypto-market-analysis-system)
- [Phan Huy Tâm – tin tức và biến động Bitcoin](https://journal.huit.edu.vn/uploads/files/so-tap-chi/nam-2025/Tap-25-So-6/13_2024040009.R2_bitcoin-PhanHuyTam_9p_133-141_DOI.pdf)
- [Calgary – quy trình FinBERT và dữ liệu giá](https://github.com/danCoder93/ENSF612-FinSenAnalysis)
- [Claremont McKenna – đánh giá giá trị dự báo bổ sung của sentiment](https://scholarship.claremont.edu/cmc_theses/3220/)
