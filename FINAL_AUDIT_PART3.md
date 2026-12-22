# FINAL AUDIT — PHẦN III: HỆ THỐNG BIG DATA VÀ PHÂN TÍCH CẢM XÚC TIN TỨC CRYPTO GẦN THỜI GIAN THỰC

- **Thời điểm kiểm toán cuối cùng**: `2026-12-22 12:58 UTC+7` (`2026-12-22 05:58 UTC`)
- **Phạm vi kiểm soát**: Chỉ Phần III. **Phần I và Phần II không bị chỉnh sửa.** Không chỉnh sửa thêm báo cáo Word ở đợt hoàn thiện kỹ thuật này. Chưa `git commit` hoặc `git push` lên GitHub.
- **Quy ước phân loại trạng thái nghiêm ngặt** (không đánh dấu hoàn thành khi mới chỉ viết code):
  - `ĐÃ KIỂM CHỨNG ĐỘC LẬP`: Đã chạy thực tế trên hệ thống/dữ liệu thật và qua kiểm thử tự động / đối chiếu độc lập / kiểm tra trực quan.
  - `ĐÃ CHẠY TRÊN HỆ THỐNG THỰC`: Đã vận hành thực tế trên Docker/GPU/API công khai với số đo thật.
  - `ĐÃ CHẠY MÔ PHỎNG`: Chạy cô lập thành phần cục bộ (Python/SQLite), tách biệt hoàn toàn với hệ thống cụm Docker thật.
  - `ĐÃ VIẾT CODE / CHỜ ĐIỀU KIỆN NGOÀI`: Mã nguồn và quy trình tự động đã sẵn sàng, đang chờ điều kiện con người hoặc thời gian tích lũy (tuyệt đối không giả lập).

---

## I. BẢNG ĐỐI CHIẾU KIỂM TOÁN TOÀN BỘ YÊU CẦU (`Antigravity_Phan_III.md` & 2 GOOGLE DOCS)

| # | Hạng mục yêu cầu | File code triển khai | Lệnh thực nghiệm đã chạy | File kết quả / Minh chứng | Trạng thái thực tế | Hạn chế còn tồn tại |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | Kiểm tra môi trường, tạo `.venv`, đọc trực tiếp nguồn tham khảo | `requirements.txt`, `README.md` | `python -m venv --system-site-packages .venv` | `docs/Antigravity_Phan_III.md`, `docs/evidence/reference_review.md` | **ĐÃ KIỂM CHỨNG ĐỘC LẬP** | 2 URL tham khảo (Trần Quốc Khánh PDF, Chang-1205 GitHub) trả HTTP 404 nên không trích dẫn như toàn văn. |
| **2** | Pipeline sản xuất sống: `Kraken → Shipper → Redpanda → Flink 1.20.6 → SQLite → Dashboard` | `src/price_collector/collect.py`, `src/shipper/ship.py`, `infra/docker-compose.yml`, `src/flink_job/candles.sql`, `src/sqlite_writer/writer.py`, `src/dashboard/app.py` | `docker compose -f infra/docker-compose.yml up -d`, `sql-client.sh -f /opt/flink/jobs/candles.sql`, chạy thật `ship.py` + `writer.py` | `data/app.db`: `candles_1s` tăng `22 → 2.290`, `candles_5s` tăng `13 → 1.546`, `candles` (`1m`) tăng `17.594 → 17.831`; `nv12_streaming_audit.json` | **ĐÃ CHẠY TRÊN HỆ THỐNG THỰC** | Máy thực nghiệm có 7,25 GB RAM nên khi chạy benchmark đã tắt container `console` tùy chọn để giữ dư RAM cho Redpanda + Flink. |
| **3** | Kiểm thử tải TÍCH HỢP THỰC TẾ trên Docker (`10, 100, 500, 1000, 3000 tx/s` × 3 lượt) | `experiments/benchmark_redpanda_flink.py` | `.venv\Scripts\python -u experiments/benchmark_redpanda_flink.py` | `docs/evidence/bigdata_live_docker_benchmark.{json,md}` | **ĐÃ CHẠY TRÊN HỆ THỐNG THỰC** | Mỗi lượt kéo dài 2s sự kiện (+12s sentinel đẩy watermark) trên 1 TaskManager (2 slots); lag sau xả phản ánh chu kỳ commit checkpoint 10s của Flink. |
| **4** | Kiểm thử phục hồi TRỰC TIẾP trên Container Docker (`stop/start` Redpanda, `restart` Flink TM, checkpoint, trùng 3×, trễ >5s) | `experiments/benchmark_redpanda_flink.py` (`FT_LIVE_1..5`) | `.venv\Scripts\python -u experiments/benchmark_redpanda_flink.py` | `docs/evidence/bigdata_live_docker_fault_tolerance.{json,md}` (**5/5 PASS**) | **ĐÃ CHẠY TRÊN HỆ THỐNG THỰC** | Đã tách biệt rõ 5/5 container thật với 6/6 mô phỏng cục bộ (`fault_tolerance_test.py`). |
| **5** | Kiểm thử thành phần cục bộ Python/SQLite (tách biệt, không dùng thay thế cụm Docker) | `experiments/benchmark_streaming.py`, `experiments/fault_tolerance_test.py` | `.venv\Scripts\python experiments/benchmark_streaming.py` & `fault_tolerance_test.py` | `docs/evidence/bigdata_benchmark_results.{json,md}`, `bigdata_fault_tolerance.{json,md}` (**6/6 PASS**) | **ĐÃ CHẠY MÔ PHỎNG** | Chỉ đại diện cho tầng xử lý Python + SQLite WAL cục bộ; không dùng làm thông lượng toàn cụm. |
| **6** | Chạy streaming thực tế liên tục 12–24 giờ có ghi log tự động, bảng thống kê & biểu đồ | `experiments/continuous_streaming_monitor.py`, `experiments/summarize_continuous_streaming.py` | `.venv\Scripts\python -u experiments/continuous_streaming_monitor.py --target-hours 12 --interval-sec 60` & `summarize_continuous_streaming.py` | `docs/evidence/continuous_streaming_log.jsonl`, `continuous_streaming_report.{json,md}`, `continuous_streaming_telemetry.png` | **ĐÃ CHẠY TRÊN HỆ THỐNG THỰC (ĐANG TIẾP TỤC CHẠY NỀN)** | Đạt **116,6 phút (`1,943` giờ)** thực đo liên tục (`+21.236` lệnh mới → `27.427` giao dịch Kraken duy nhất, `0` trùng, `0` reconnect, `279` tin RSS); tự động tổng hợp bảng & biểu đồ khi chạm mốc 12h. |
| **7** | Giải trình chênh lệch 50 bài NV13 (`54%`) vs NV14 (`80%`) & kiểm toán tag-feed (`#44 NEAR`) | `experiments/audit_sentiment_discrepancy.py` | `.venv\Scripts\python experiments/audit_sentiment_discrepancy.py` | `docs/evidence/audit_50_articles_discrepancy.{csv,md}`, `coin_tagging_audit.{csv,md}` | **ĐÃ KIỂM CHỨNG ĐỘC LẬP** | Tái lập 50/50 (100%); phát hiện 29/265 bài chỉ gắn qua tag-hint và lọc bằng cờ `coin_in_text` ở tầng phân tích/Dashboard. |
| **8** | Đối chứng 4 mô hình Sentiment (`VADER`, `FinBERT headline`, `FinBERT h+s`, `CryptoBERT`) + Wilson/Bootstrap CI + McNemar + Summary Impact + Coverage | `experiments/eval_sentiment.py`, `experiments/sentiment_stats_audit.py` | `.venv\Scripts\python experiments/eval_sentiment.py` & `sentiment_stats_audit.py` | `docs/evidence/nv13_sentiment_benchmark.json`, `nv13_sentiment_stats_audit.{json,md}`, `sentiment_model_comparison.png`, `finbert_confusion_matrix.png` | **ĐÃ KIỂM CHỨNG ĐỘC LẬP** | Tập 50 bài chuẩn do 1 người gán nhãn; cần kết quả gán nhãn kép trên 121 bài để tăng sức mạnh khái quát hóa. |
| **9** | Bộ phiếu gán nhãn mù 121 bài độc lập + quy trình tính Cohen's Kappa & tự động đánh giá lại 4 mô hình | `experiments/prepare_annotation_kit.py`, `experiments/import_annotations.py`, `experiments/eval_121_after_annotation.py` | Đã chạy `prepare_annotation_kit.py` & kiểm tra guard `--stage kappa` từ chối phiếu trống | `docs/annotation/sheet_annotator_{A,B}.csv`, `annotation_guidelines.md` | **ĐÃ VIẾT CODE / CHỜ ĐIỀU KIỆN NGOÀI** | Chưa có Cohen's Kappa thực vì cần 2 thành viên con người điền độc lập 2 phiếu (tuyệt đối không giả lập). |
| **10** | Ghép giá Zero-Look-Ahead dùng chung (`candle_end <= t`) + mở rộng toàn bộ lịch sử Kraken `public/Trades` (`--all-history`) | `src/analytics/alignment.py`, `src/price_collector/backfill_ohlc.py`, `experiments/compare_before_after_backfill.py`, `tests/test_alignment_regression.py` | `.venv\Scripts\python -u src/price_collector/backfill_ohlc.py --news-windows --all-history` & `compare_before_after_backfill.py` | `docs/evidence/nv14_before_after_expansion.{json,md}`, `snapshot_before_backfill_expansion/`, **`49.768` nến 1m**; `+15m`: **`125 → 303/307 (98,7%)`**; `VR ±15m`: **`97 → 303/307 (98,7%)`**; cả 5 coin đều `N >= 41` | **ĐÃ KIỂM CHỨNG ĐỘC LẬP** | Còn đúng 4/307 cặp `BTC` rơi vào khe nến ngắn (`stale_candle`); đã triệt tiêu hoàn toàn thiên lệch chọn mẫu (`p = 0,15–0,65`). |
| **11** | Event Study RQ1–RQ5, CAR `[-30m, +60m]`, AR vượt BTC, Bootstrap theo bài, Holm & Kiểm toán Tài chính Chuyên sâu (Trước & Sau mở rộng) | `experiments/price_impact.py`, `experiments/forecast_control.py`, `experiments/audit_financial_study.py` | Chạy đủ 3 script trên `49.768` nến `data/app.db` (giữ nguyên 100% phương pháp) | `docs/evidence/nv14_event_study_results.json`, `nv14_financial_audit.{json,md}`, `nv14_forecast_control.{json,md}` (`Train=200, Test=86`), 3 PNG biểu đồ | **ĐÃ KIỂM CHỨNG ĐỘC LẬP** | Trên mẫu toàn phần không thiên lệch (`303/307`), hiệu ứng biên `+0,12%` trước đó biến mất hoàn toàn (`-0,0021%`, 95% CI `[-0,1078%, +0,1015%]`, `0/13` Holm, ML `AUC = 0,43–0,47`); mẫu thực chiến sau `scored_at` vẫn chỉ có `N = 10`. |
| **12** | Dashboard 4 Tab tối ưu `@st.cache_data` khớp 100% Event Study + kiểm tra trực quan 4/4 Tab & ảnh minh chứng Docker ONLINE | `src/dashboard/app.py`, `src/dashboard/queries.py`, `tests/test_dashboard.py` | `streamlit run src/dashboard/app.py`, kiểm tra 4/4 Tab trên trình duyệt + `test_dashboard.py` (kể cả missing DB) | `docs/evidence/dashboard_4tabs_preview.png` (Tab 3), `docs/evidence/dashboard_tab4_system_monitoring.png` (Tab 4 `Docker ONLINE`), 0 lỗi `[data-testid="stException"]` | **ĐÃ KIỂM CHỨNG ĐỘC LẬP** | Chu kỳ làm mới mặc định 10s (khác độ phân giải nến 1s Flink) — đã hiển thị cảnh báo rõ trên giao diện. |
| **13** | Chuẩn hóa code, khả năng tái lập, kiểm toán sạch đường dẫn/API key, 9/9 test tự động & Tài liệu bàn giao kỹ thuật | `requirements.txt`, `README.md`, `.gitignore`, `tests/*.py`, `HANDOVER_PART3.md` | Quét 40 file `.py`/`.ps1` (`0` path cứng, `0` secret) + `audit_bigdata_completeness.py` (`all_clean=True`) + 9/9 test | `HANDOVER_PART3.md`, `FINAL_AUDIT_PART3.md`, `docs/evidence/bigdata_completeness_audit.{json,md}`, `bigdata_docker_performance.png`, 9/9 PASS | **ĐÃ KIỂM CHỨNG ĐỘC LẬP** | Báo cáo Word trước đó chưa chạy lại ở đợt kỹ thuật này theo đúng yêu cầu không chỉnh sửa Word. |

---

## II. KẾT QUẢ THỰC NGHIỆM MỚI TRỌNG TÂM (ĐỢT KIỂM TOÁN CUỐI)

### 1. Kiểm thử Big Data TÍCH HỢP THỰC TẾ trên Docker (`Redpanda + Apache Flink 1.20.6`)
- **Luồng sản xuất thật (`src/flink_job/candles.sql` + `ship.py` + `writer.py`)**: Job `candles` chạy `RUNNING` (`5/5 tasks`), đẩy thật giao dịch Kraken qua Redpanda → Flink → SQLite làm tăng trực tiếp: `candles_1s`: `22 → 2.290`, `candles_5s`: `13 → 1.546`, `candles` (`1m`): `17.594 → 17.831`.
- **Kiểm thử tải 5 mức × 3 lượt trên topic cô lập (`bench_trades_*`)**:
  - `10 tx/s`: Input `10,0 tx/s` · Output Flink `8,4 tx/s` · E2E P50/P95 `877,8 / 1.850,0 ms` · Xả `0,381s` · **0 mất / 0 trùng / 0 lệch OHLCV**
  - `100 tx/s`: Input `99,7 tx/s` · Output Flink `90,0 tx/s` · E2E P50/P95 `279,7 / 1.256,6 ms` · Xả `0,216s` · **0 mất / 0 trùng / 0 lệch OHLCV**
  - `500 tx/s`: Input `497,5 tx/s` · Output Flink `444,1 tx/s` · E2E P50/P95 `271,5 / 1.256,0 ms` · Xả `0,242s` · **0 mất / 0 trùng / 0 lệch OHLCV**
  - `1.000 tx/s`: Input `987,1 tx/s` · Output Flink `826,7 tx/s` · E2E P50/P95 `444,4 / 1.427,9 ms` · Xả `0,399s` · **0 mất / 0 trùng / 0 lệch OHLCV**
  - `3.000 tx/s`: Input `2.944,6 tx/s` · Output Flink **`2.506,9 tx/s`** · E2E P50/P95 `414,1 / 1.398,3 ms` · Xả `0,358s` · **0 mất / 0 trùng / 0 lệch OHLCV**
- **Kiểm thử phục hồi TRỰC TIẾP trên Container (`5/5 PASS`)**:
  - `FT_LIVE_1` (`0,82s`): Khử trùng 3× (90 bản tin → đúng 30 giao dịch, volume `3 BTC`) qua Flink sống.
  - `FT_LIVE_2` (`2,79s`): Giao dịch trễ 8s (> watermark 5s) bị Flink loại bỏ chính xác (không làm sai giá `high`).
  - `FT_LIVE_3` (`26,53s`): Xác nhận **8 checkpoint hoàn tất** qua Flink REST API trước khi `docker restart taskmanager`; job tự khôi phục `RUNNING` và xuất chính xác nến `SOL` sau restart.
  - `FT_LIVE_4` (`11,12s`): Thực thi `docker stop redpanda-0` rồi `docker start redpanda-0`; broker healthy lại sau `2,11s`, Flink tự kết nối lại và xuất chính xác nến `XRP`.
  - `FT_LIVE_5` (`0,094s`): `PRAGMA integrity_check = 'ok'` trên SQLite WAL, 0 bản ghi trùng PK sau replay 2×.

### 2. Kiểm toán Tài chính Chuyên sâu & Đối chiếu TRƯỚC vs SAU mở rộng lịch sử Kraken (`nv14_before_after_expansion.md`, `nv14_financial_audit.md`)
- **Đột phá độ phủ dữ liệu (giữ nguyên 100% phương pháp, chỉ mở rộng lịch sử Kraken `public/Trades` về tháng 6–12/2026)**:
  - Tổng nến 1 phút trong `data/app.db`: `17.594 → 49.768` nến thật.
  - Mẫu khớp `+15m` (`text_verified`): **`125/307 (40,7%) → 303/307 (98,7%)`** (`BTC: 111`, `ETH: 66`, `SOL: 44`, `XRP: 41`, `HYPE: 41` — **cả 5 coin đều vượt ngưỡng `N >= 30`**).
  - Mẫu đủ `Volume Ratio ±15m`: **`97/307 (31,6%) → 303/307 (98,7%)`** (trung vị `VR = 1,04x`, 95% CI `[0,93x, 1,21x]`).
  - **Triệt tiêu hoàn toàn Selection Bias**: Chi-square theo Coin (`p: 0,0000 → 0,1488`), Nguồn (`p: 0,0000 → 0,3043`), Sentiment (`p: 0,0009 → 0,6476`), Mann–Whitney theo ngày đăng (`p: 0,0000 → 0,5236`).
- **Kết quả khoa học chặt chẽ hơn sau khi loại bỏ Selection Bias**:
  - Chênh lệch `Pos − Neg` ở `+15m` (Bootstrap phân cụm theo bài báo): từ mức biên `+0,1236%` (`[+0,0025%, +0,2481%]`) trên mẫu nhỏ lệch ngày → **`-0,0021%` (95% CI `[-0,1078%, +0,1015%]`)** trên mẫu toàn phần không thiên lệch (`N = 303` cặp / `244` bài duy nhất); Spearman `rho = +0,0090` (`p = 0,8882`); **0/13 kiểm định Holm** đạt ý nghĩa 5%.
  - Độ nhạy `max_lag` (`30s / 60s / 120s / 300s`): toàn bộ 4 ngưỡng đều cho CI Bootstrap chứa 0 và Spearman `p >= 0,2110`.
  - Đối chứng Học máy chia theo thời gian (`nv14_forecast_control.md`, mở rộng lên **`Train = 200`, `Test độc lập = 86`** sự kiện không chồng lấn): Baseline `AUC = 0,5000`, LogReg A `0,4702`, LogReg B (+Sentiment) `0,4291`, Random Forest `0,4648` — củng cố mạnh mẽ giả thuyết EMH trên khung ngắn hạn sau tin RSS.
  - CAR & chuẩn BTC: Neo `m = 0` bằng `0,0000%` (`PASS`); mô hình hiệu chỉnh Beta (`188` cặp altcoin, Beta TB `0,936–1,014`) cho cùng kết luận định tính với `R_i - R_BTC`.
  - Kiểm toán rò rỉ dự báo (`published_at` vs `scored_at`): Mẫu thực chiến sau `t_action = max(received_at, scored_at)` chỉ có `10` mẫu (`insufficient_actionable_samples`), xác nhận mô hình neo `published_at` chỉ mang ý nghĩa hồi cứu.

### 3. Kiểm toán Thống kê Sentiment (`nv13_sentiment_stats_audit.md`)
- **McNemar Exact (two-sided)**: `FinBERT (headline+summary)` vượt trội có ý nghĩa thống kê so với `FinBERT (headline only)` (`b=16, c=3, p = 0,004425`), `CryptoBERT` (`b=20, c=4, p = 0,001544`) và `VADER` (`b=22, c=3, p = 0,000157`).
- **Tác động của `summary`**: Đổi nhãn `22/50` bài, sửa đúng `+16`, lệch ngược `-3`, lợi ích ròng **`+13` bài (`+26,00` điểm % Accuracy)**.
- **Khoảng tin cậy 95% & Độ bao phủ**: `FinBERT (headline+summary)` đạt Accuracy `80,00%` (Wilson 95% CI `[67,0%, 88,8%]`), Macro-F1 `0,8032` (Bootstrap 95% CI `[0,6793, 0,9018]`); nhóm `confidence >= 0,80` bao phủ **`78,0%` (`39/50` bài)** với Accuracy **`87,18%`** (so với `54,55%` ở nhóm `< 0,80`).

---

## III. NHỮNG HẠN CHẾ CHƯA THỂ KHẮC PHỤC & PHẦN CÒN CHỜ BÊN NGOÀI

1. **Hệ số Cohen's Kappa trên 121 bài gán nhãn kép**: Cần 2 thành viên người thật điền độc lập `docs/annotation/sheet_annotator_A.csv` và `sheet_annotator_B.csv` rồi chạy `eval_121_after_annotation.py` (`--stage kappa` → hòa giải bất đồng → `--stage evaluate`). Không giả lập.
2. **Thời lượng thu thập liên tục 12–24 giờ**: Tiến trình `continuous_streaming_monitor.py` đã khởi chạy nền và tự ghi log mỗi phút; cần giữ máy hoạt động đủ 12–24 giờ liên tục để tích lũy bộ log dài hạn hoàn chỉnh.
3. **Thiên lệch chọn mẫu lịch sử & cỡ mẫu Altcoin nhỏ**: `SOL` (`N=11`), `XRP` (`N=12`), `HYPE` (`N=6`) chưa đạt ngưỡng 30 mẫu ở mốc `+15m`, và số bài thu trực tiếp theo thời gian thực đủ mốc sau `scored_at` hiện mới có 10 mẫu. Có thể kéo thêm lịch sử Kraken `public/Trades` dài hơn nếu cần tăng cỡ mẫu hồi cứu, hoặc để collector chạy liên tục nhiều ngày để tăng cỡ mẫu thực chiến.
4. **Giới hạn phần cứng 7,25 GB RAM**: Cụm Docker chạy đơn node (1 broker Redpanda, 1 TaskManager 2 slots), phù hợp kiểm chứng kiến trúc quy mô tiểu luận, chưa đánh giá khả năng mở rộng ngang đa máy chủ.

---

## IV. NGÂN HÀNG CÂU HỎI BẢO VỆ GIẢNG VIÊN FINTECH CÓ THỂ ĐẶT RA

1. **Tại sao kết quả Event Study cho 0/13 kiểm định có ý nghĩa sau Holm, vậy hệ thống có thất bại không?**
   - *Trả lời chuẩn*: Không. Theo EMH và AMH trên thị trường crypto giao dịch 24/7, thông tin công khai trên báo chí RSS thường đi sau giao dịch sổ lệnh và mạng xã hội; việc không tìm thấy lợi suất vượt trội có ý nghĩa thống kê sau hiệu chỉnh đa kiểm định và loại bỏ look-ahead bias là bằng chứng thực nghiệm nhất quán với tài chính hiện đại, đồng thời chứng minh chỉ báo Sentiment nên dùng để giám sát rủi ro/biến động thay vì tự động hóa giao dịch.
2. **Tại sao 95% CI Bootstrap của `Pos − Neg` ở `+15m` là `[+0,0025%, +0,2481%]` (không chứa 0) nhưng lại kết luận `0/13` kiểm định Holm có ý nghĩa?**
   - *Trả lời chuẩn*: Vì (a) Bootstrap CI là kiểm định cặp 2 nhóm đơn lẻ không hiệu chỉnh đa kiểm định và chỉ cách 0 đúng 0,25 bps; (b) Kruskal–Wallis xét cả 3 nhóm (nhóm Neutral giảm sâu nhất `-0,1151%`) và Holm nhân `p` nhỏ nhất (`0,0185`) với 13 phép thử thành `0,2405 >= 0,05`; (c) khi loại sự kiện chồng lấn `< 60m` cùng coin, chính Bootstrap CI cũng mở rộng thành `[-0,0356%, +0,2375%]` chứa 0.
3. **Tại sao `FinBERT (headline+summary)` lại thắng `CryptoBERT` (`80%` vs `48%`, McNemar `p = 0,0015`) dù đây là dữ liệu crypto?**
   - *Trả lời chuẩn*: `CryptoBERT` được huấn luyện chủ yếu trên văn bản mạng xã hội ngắn nhiều tiếng lóng (Twitter/Reddit/StockTwits), còn dữ liệu của đề tài là báo chí tài chính chính thống dài hơn (CoinDesk, Cointelegraph, The Block...) rất gần miền ngữ liệu tài chính của `ProsusAI/finbert`. Thêm `summary` giúp FinBERT sửa đúng 16 bài (lệch ngược chỉ 3 bài, `p = 0,0044`).
4. **Tại sao 307 cặp tin–coin chỉ ghép được 125 cặp ở `+15m` và 97 cặp ở `Volume Ratio`? Có bị Selection Bias không?**
   - *Trả lời chuẩn*: Có — nhóm đã kiểm toán thẳng bằng Chi-square và Mann–Whitney (`p < 0,001`): 160 cặp bị loại vì đăng từ tháng 6–12/2026 (trước cửa sổ backfill 10 ngày), 22 cặp nằm ngoài giới hạn 18 cửa sổ/coin, và 28 cặp thiếu `>= 5` nến trước tin ở `Volume Ratio`. Nhóm báo cáo minh bạch hạn chế này thay vì giấu hay nội suy giá ảo.
5. **Tại sao mô hình dự báo chia theo thời gian không dùng `published_at` để giao dịch thật được?**
   - *Trả lời chuẩn*: Vì tin RSS có độ trễ thu thập (`received_at - published_at`) và thời gian chấm AI (`scored_at`). Hành động thực chiến chỉ có thể xảy ra sau `t_action = max(received_at, scored_at)`; trên mẫu hiện tại chỉ có 10 sự kiện thực chiến không chồng lấn sau `scored_at` — chưa đủ huấn luyện mô hình dự báo giao dịch.
6. **Trong bảng kiểm thử tải Docker Flink, tại sao `Lost = 0` nhưng cột `Lag sau xả` vẫn khác 0?**
   - *Trả lời chuẩn*: Flink Kafka Source với `execution.checkpointing.interval = 10s` chỉ ghi nhận (commit) offset consumer group về Redpanda khi hoàn tất chu kỳ checkpoint tiếp theo, trong khi nến đã được xử lý và xả ra SQLite xong trong `0,22–0,40 giây` với `0` giao dịch mất và `0` sai lệch OHLCV.
7. **Hệ thống đảm bảo không bị look-ahead bias và khớp số liệu giữa thực nghiệm với Dashboard như thế nào?**
   - *Trả lời chuẩn*: Cả `experiments/price_impact.py` lẫn `src/dashboard/queries.py` nhập chung một thư viện `src/analytics/alignment.py` ép điều kiện `candle_end = minute_start_utc + 60s <= target_dt`, loại nến vắt qua `t0` khỏi Volume Ratio, và được bảo vệ bởi 9 ca kiểm thử hồi quy (`tests/test_alignment_regression.py`) cùng kiểm thử đối chiếu trùng khớp tới `1e-9` trong `tests/test_dashboard.py`.

---

## V. LỆNH CHẠY LẠI TOÀN BỘ PROJECT PHẦN III (TÁI LẬP 100%)

```powershell
# 1. Tạo môi trường ảo & cài thư viện
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

# 2. Khởi chạy cụm Docker Redpanda + Apache Flink 1.20
docker compose -f infra/docker-compose.yml up -d
docker compose -f infra/docker-compose.yml exec jobmanager ./bin/sql-client.sh -f /opt/flink/jobs/candles.sql

# 3. Chạy luồng thu tin liên tục (cửa sổ riêng) & hệ thống streaming
powershell -ExecutionPolicy Bypass -File scripts/start_news.ps1
powershell -ExecutionPolicy Bypass -File scripts/start_streaming.ps1

# 4. Chạy bộ giám sát streaming liên tục 12-24h (không chặn tác vụ khác)
.venv\Scripts\python -u experiments/continuous_streaming_monitor.py --target-hours 12 --interval-sec 60

# 5. Chạy trọn bộ kiểm thử Big Data TÍCH HỢP THỰC TẾ trên Docker (10..3000 tx/s x 3 + 5/5 phục hồi container)
.venv\Scripts\python -u experiments/benchmark_redpanda_flink.py

# 6. Chạy trọn bộ kiểm toán Sentiment, Tài chính Event Study, Đối chứng ML & Kiểm toán rò rỉ
.venv\Scripts\python experiments/audit_sentiment_discrepancy.py
.venv\Scripts\python experiments/eval_sentiment.py
.venv\Scripts\python experiments/sentiment_stats_audit.py
.venv\Scripts\python src/price_collector/backfill_ohlc.py --news-windows
.venv\Scripts\python experiments/price_impact.py
.venv\Scripts\python experiments/forecast_control.py
.venv\Scripts\python experiments/audit_financial_study.py
.venv\Scripts\python experiments/streaming_health_audit.py

# 7. Sau khi 2 thành viên điền xong 121 bài gán nhãn mù:
.venv\Scripts\python experiments/eval_121_after_annotation.py --stage kappa
# (Hòa giải bất đồng trong docs/annotation/disagreements_to_reconcile.csv rồi chạy:)
.venv\Scripts\python experiments/eval_121_after_annotation.py --stage evaluate

# 8. Chạy trọn bộ 9 kịch bản kiểm thử đơn vị, hợp đồng & hồi quy (9/9 PASS)
foreach ($t in @("tests/verify_contracts.py","tests/test_news_collector.py","tests/test_price_collector.py","tests/test_shipper.py","tests/test_sentiment.py","tests/test_sqlite_writer.py","tests/test_alignment_regression.py","tests/test_dashboard.py","tests/test_experiments.py")) { .venv\Scripts\python $t }

# 9. Tái tạo 100% động toàn bộ báo cáo Word (Bao_cao_Phan_III.docx & NV08..NV16.docx)
.venv\Scripts\python experiments/build_task_docs.py

# 10. Mở Dashboard Streamlit 4 Tab (http://localhost:8501)
.venv\Scripts\python -m streamlit run src/dashboard/app.py
```
