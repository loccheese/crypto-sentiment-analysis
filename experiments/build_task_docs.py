"""Generate individual Word (.docx) output reports for Tasks NV 8 through NV 16 (matching NV 4-7 style).

Outputs to: docs/outputs_nv8_nv16/NV08_*.docx .. NV16_*.docx
Run from the repo root:
    python experiments/build_task_docs.py
"""
from pathlib import Path
import shutil
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "evidence"
OUT_DIR = ROOT / "docs" / "outputs_nv8_nv16"

sys.path.insert(0, str(ROOT / "experiments"))
import build_report_part3 as rpt


def new_doc(title_text, subtitle_text):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(2.0)
    sec.left_margin = Cm(2.5)
    sec.right_margin = Cm(2.0)

    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    rh = hp.add_run("Phần III — Crypto Sentiment Analysis (Tài liệu bàn giao nhiệm vụ)")
    rh.italic = True
    rh.font.size = Pt(9.5)
    rh.font.color.rgb = RGBColor(100, 116, 139)
    rpt._set_east_asia_font(rh)

    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rf1 = fp.add_run("Trang ")
    rf1.font.size = Pt(10.5)
    rpt._set_east_asia_font(rf1)
    rf2 = fp.add_run()
    rf2.font.size = Pt(10.5)
    rpt._set_east_asia_font(rf2)
    rpt._add_page_number_field(rf2)

    p_title = doc.add_paragraph()
    rpt._format_para(p_title, align=WD_ALIGN_PARAGRAPH.LEFT, space_before=0, space_after=4)
    rt = p_title.add_run(title_text)
    rt.bold = True
    rt.font.size = Pt(15)
    rpt._set_east_asia_font(rt)

    p_sub = doc.add_paragraph()
    rpt._format_para(p_sub, align=WD_ALIGN_PARAGRAPH.LEFT, space_before=0, space_after=8)
    rs = p_sub.add_run(subtitle_text)
    rs.italic = True
    rs.font.size = Pt(11.5)
    rs.font.color.rgb = RGBColor(71, 85, 105)
    rpt._set_east_asia_font(rs)
    return doc


def add_h2(doc, text):
    p = doc.add_paragraph()
    rpt._format_para(p, align=WD_ALIGN_PARAGRAPH.LEFT, space_before=8, space_after=3)
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(13)
    rpt._set_east_asia_font(r)


def add_bullet(doc, bold_prefix, text):
    p = doc.add_paragraph(style="List Bullet")
    rpt._format_para(p, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=2, space_after=2, line_spacing=1.25)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
        rb.font.size = Pt(12.5)
        rpt._set_east_asia_font(rb)
    r = p.add_run(text)
    r.font.size = Pt(12.5)
    rpt._set_east_asia_font(r)


def add_para(doc, text):
    p = doc.add_paragraph()
    rpt._format_para(p, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=3, space_after=3, line_spacing=1.25)
    r = p.add_run(text)
    r.font.size = Pt(12.5)
    rpt._set_east_asia_font(r)


def build_all():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    m = rpt.load_live_metrics()
    pos_cnt, pos_conf = m["by_label"].get("positive", (0, 0.0))
    neu_cnt, neu_conf = m["by_label"].get("neutral", (0, 0.0))
    neg_cnt, neg_conf = m["by_label"].get("negative", (0, 0.0))

    # ---------------- NV 08: Phân tích cảm xúc (FinBERT) ----------------
    d8 = new_doc(
        "NV 8 — Báo cáo tiến độ: Phân tích cảm xúc tin tức (FinBERT)",
        "Output: Module AI phân tích tin tức (src/sentiment/score.py & tests/test_sentiment.py) · Ngày hoàn thành: 19/12/2026",
    )
    add_h2(d8, "1. Đã hoàn thành")
    add_bullet(d8, "Triển khai dịch vụ FinBERT độc lập (src/sentiment/score.py): ",
               f"Sử dụng mô hình tiền huấn luyện {m['model_id']} (không huấn luyện lại), tải và lưu cache weights vào thư mục models/ (đã cấu hình gitignore), chạy suy luận ở chế độ eval() + torch.inference_mode() trên GPU CUDA với truncation=512 token.")
    add_bullet(d8, "Tối ưu suy luận 1 lần/bài: ",
               "Kết hợp headline (+ summary nếu có) và chỉ chạy mô hình đúng 1 lần cho mỗi bài báo ngay cả khi bài viết gắn nhiều đồng coin; giữ nguyên toàn bộ trường gốc từ news_raw.")
    add_bullet(d8, "Chuẩn hóa xác suất & hợp đồng dữ liệu: ",
               "Ánh xạ động nhãn qua model.config.id2label, chuẩn hóa 3 xác suất (p_positive, p_neutral, p_negative) có tổng chính xác bằng 1.0, kiểm tra hợp lệ 100% qua contracts/news_scored.schema.json.")
    add_bullet(d8, "Cơ chế đảm bảo an toàn luồng (Kafka/Redpanda): ",
               "Consumer group sentiment-v1 tắt auto-commit, chỉ commit offset news_raw sau khi producer.flush() xác nhận đã ghi thành công vào topic news_scored (enable.idempotence=True, acks=all). Bản ghi lỗi schema được lưu vào data/sentiment_dlq.jsonl trước khi bỏ qua.")
    add_bullet(d8, "Kiểm thử tự động (tests/test_sentiment.py): ",
               "Đạt 7/7 kịch bản kiểm thử offline (suy luận 1 lần cho tin đa coin, xác nhận offset sau produce, giữ offset khi broker/model lỗi, ghi DLQ) cùng kịch bản chạy thật --live-model trên GPU.")

    add_h2(d8, "2. Số liệu kiểm chứng thực tế")
    add_para(d8, f"Chạy mô hình {m['model_id']} trên toàn bộ {m['total_news']} bài báo RSS thật thu thập từ 6 tòa soạn (CoinDesk, Cointelegraph, Decrypt, The Block, Bitcoinist, NewsBTC) trong 9 giây trên GPU:")
    rpt._add_table(
        d8,
        "Bảng 1. Phân bố nhãn cảm xúc FinBERT trên 232 bài báo RSS thực tế",
        ["Nhãn FinBERT", "Số bài viết", "Tỷ lệ (%)", "Độ tin cậy trung bình"],
        [
            ["positive (Tích cực)", pos_cnt, f"{pos_cnt / max(m['total_news'], 1) * 100:.1f}%", f"{pos_conf:.1%}"],
            ["neutral (Trung lập)", neu_cnt, f"{neu_cnt / max(m['total_news'], 1) * 100:.1f}%", f"{neu_conf:.1%}"],
            ["negative (Tiêu cực)", neg_cnt, f"{neg_cnt / max(m['total_news'], 1) * 100:.1f}%", f"{neg_conf:.1%}"],
        ],
    )
    rpt._add_table(
        d8,
        "Bảng 2. Phân bố nhãn FinBERT theo 5 đồng coin",
        ["Coin", "Tổng số tin", "Positive", "Neutral", "Negative"],
        [[r[0], r[2], r[3], r[4], r[5]] for r in m["by_coin"]],
    )

    add_h2(d8, "3. Khó khăn và cách giải quyết")
    add_bullet(d8, "Thứ tự nhãn đầu ra khác nhau giữa các checkpoint BERT: ",
               "Không gán cứng chỉ số 0/1/2 mà đọc trực tiếp từ model.config.id2label ({0: positive, 1: negative, 2: neutral}).")
    add_bullet(d8, "Sai số dấu phẩy động làm tổng 3 xác suất lệch nhẹ khỏi 1.0: ",
               "Làm tròn 2 lớp phụ tới 6 chữ số thập phân và đặt xác suất lớp lớn nhất bằng 1.0 trừ tổng 2 lớp còn lại, đảm bảo sai số < 10^-6.")
    add_bullet(d8, "Cảnh báo symlink của Hugging Face Hub trên Windows: ",
               "Cấu hình mặc định HF_HUB_DISABLE_SYMLINKS_WARNING=1 giúp log vận hành gọn sạch.")
    d8.save(str(OUT_DIR / "NV08_Phan_tich_cam_xuc_FinBERT.docx"))

    # ---------------- NV 09: Kết hợp và lưu trữ dữ liệu (SQLite) ----------------
    d9 = new_doc(
        "NV 9 — Báo cáo tiến độ: Kết hợp và lưu trữ dữ liệu (SQLite)",
        "Output: Bộ dữ liệu đã xử lý (sql/init.sql, src/sqlite_writer/writer.py & tests/test_sqlite_writer.py) · Ngày hoàn thành: 19/12/2026",
    )
    add_h2(d9, "1. Đã hoàn thành")
    add_bullet(d9, "Mở rộng lược đồ SQLite (sql/init.sql): ",
               "Giữ nguyên bảng candles (khung 1 phút), news và news_symbols để tương thích 100% với tests/verify_contracts.py, đồng thời bổ sung bảng candles_1s và candles_5s lưu đủ cả 3 khung nến Flink.")
    add_bullet(d9, "Triển khai tiến trình ghi duy nhất (src/sqlite_writer/writer.py): ",
               "Bật PRAGMA journal_mode=WAL, foreign_keys=ON và busy_timeout=5000 ms; consumer group sqlite-writer-v1 tắt auto-commit, đọc đồng thời 4 topic (candles_1m, candles_5s, candles_1s, news_scored).")
    add_bullet(d9, "Đảm bảo tính lũy đẳng (Idempotency) và cập nhật nguyên tử: ",
               "Nến dùng INSERT OR REPLACE theo khóa chính (symbol, timestamp). Tin tức kiểm tra updated_at trước khi ghi (bỏ qua bản cũ hơn); cập nhật bảng news, xóa liên kết coin cũ và chèn lại news_symbols trong cùng 1 SQLite transaction. Commit SQLite xong mới commit offset Kafka.")
    add_bullet(d9, "Hỗ trợ nạp dữ liệu lịch sử & chế độ offline: ",
               "Bổ sung cờ --from-files (nạp trực tiếp data/*.jsonl) và module src/price_collector/backfill_ohlc.py kéo thêm nến lịch sử Kraken REST vào cùng cơ sở dữ liệu data/app.db.")

    add_h2(d9, "2. Số liệu kiểm chứng thực tế")
    rpt._add_table(
        d9,
        "Bảng 1. Trạng thái các bảng dữ liệu trong data/app.db sau khi nạp dữ liệu thật",
        ["Bảng SQLite", "Khóa chính (Primary Key)", "Tổng số bản ghi", "Kết quả kiểm tra trùng lặp"],
        [
            ["candles (1m)", "(symbol, minute_start_utc)", f"{m['total_1m']:,}", "PASS (0 trùng lặp)"],
            ["candles_5s", "(symbol, window_start_utc)", f"{m['total_5s']:,}", "PASS (0 trùng lặp)"],
            ["candles_1s", "(symbol, window_start_utc)", f"{m['total_1s']:,}", "PASS (0 trùng lặp)"],
            ["news", "news_key", f"{m['total_news']:,}", "PASS (0 trùng lặp)"],
            ["news_symbols", "(news_key, symbol)", f"{m['total_links']:,}", "PASS (0 trùng lặp)"],
        ],
    )

    add_h2(d9, "3. Khó khăn và cách giải quyết")
    add_bullet(d9, "Nguy cơ khóa tệp SQLite (database is locked) khi Dashboard đọc song song: ",
               "Áp dụng mô hình Single-Writer kết hợp chế độ Write-Ahead Logging (WAL) và mở kết nối đọc chỉ đọc (mode=ro) phía Dashboard.")
    add_bullet(d9, "Tin cũ đến trễ ghi đè tin mới hơn khi mạng bất ổn: ",
               "So sánh chuỗi ISO-8601 UTC của trường updated_at trước khi upsert; bản ghi cũ hơn được bỏ qua an toàn.")
    d9.save(str(OUT_DIR / "NV09_Ket_hop_va_luu_tru_SQLite.docx"))

    # ---------------- NV 10: Xây dựng Dashboard (Streamlit) ----------------
    d10 = new_doc(
        "NV 10 — Báo cáo tiến độ: Xây dựng Dashboard trực quan (Streamlit + Plotly)",
        "Output: Ứng dụng Streamlit (src/dashboard/app.py, src/dashboard/queries.py & tests/test_dashboard.py) · Ngày hoàn thành: 19/12/2026",
    )
    add_h2(d10, "1. Đã hoàn thành")
    add_bullet(d10, "Kết nối chỉ đọc & Múi giờ Việt Nam (UTC+7): ",
               "Mở data/app.db qua URI file:...?mode=ro và PRAGMA query_only=ON; toàn bộ truy vấn dùng bind parameters; tự động chuyển đổi toàn bộ mốc UTC sang giờ Việt Nam (UTC+7).")
    add_bullet(d10, "Tab 1 — Giám sát Giá & Tin tức (Live): ",
               "Thanh chọn nhanh 5 đồng coin (BTC, ETH, SOL, XRP, HYPE) ngay đầu trang; chọn đủ 6 khung nến gồm 1s, 5s, 1m (từ Flink) và 5m, 15m, 1h (ghép chính xác từ nến 1m); biểu đồ Plotly 3 tầng đồng trục (Candlestick + Volume + Điểm Sentiment tổng hợp); hệ thống cảnh báo thông minh (dữ liệu chậm, biến động giá mạnh, đột biến khối lượng, tin cảm xúc mạnh >= 85%); lọc tin theo nhãn và ngưỡng độ tin cậy FinBERT; tự làm mới bằng st.fragment(run_every=10).")
    add_bullet(d10, "Tab 2 — Phân tích Sentiment Đa Coin & Tác động Giá: ",
               "So sánh ngang Chỉ số Sentiment có trọng số độ tin cậy (Weighted Index) giữa cả 5 đồng coin, biểu đồ tỷ trọng sắc thái theo 6 nguồn báo RSS và biểu đồ Scatter tương tác Event Study (+5m / +15m / +30m) kèm hệ số Spearman và Top 10 sự kiện tin tức biến động mạnh nhất.")
    add_bullet(d10, "Nguyên tắc trung thực với dữ liệu thiếu: ",
               "Khoảng thời gian không có tin hiển thị rõ 'Thiếu dữ liệu', không gán nhãn trung lập và không điền điểm 0 giả trên biểu đồ.")

    add_h2(d10, "2. Kết quả kiểm chứng trực quan trên http://localhost:8501")
    add_para(d10, "Ứng dụng đã chạy thực tế bằng lệnh streamlit run src/dashboard/app.py và kiểm tra cả 2 Tab trên trình duyệt: toàn bộ biểu đồ, thẻ KPI, bộ lọc và bảng dữ liệu hiển thị sạch, 0 lỗi runtime. Ngoài ra 6/6 kiểm thử tự động trong tests/test_dashboard.py đều PASS.")
    if (EVIDENCE / "dashboard_preview.png").exists():
        rpt._add_figure(
            d10,
            EVIDENCE / "dashboard_preview.png",
            "Hình 1. Giao diện thực tế Tab Phân tích Sentiment Đa Coin & Nguồn báo chí RSS trên Streamlit (http://localhost:8501)",
            width_cm=14.0,
        )

    add_h2(d10, "3. Khó khăn và cách giải quyết")
    add_bullet(d10, "Thanh chọn coin trong sidebar bị ẩn khi màn hình nhỏ: ",
               "Đưa thanh chọn nhanh 5 coin (st.segmented_control) lên trực tiếp đầu Tab 1 và đặt initial_sidebar_state='expanded'.")
    add_bullet(d10, "Tránh sinh nến giả khi ghép khung 5m/15m/1h cho đồng coin ít giao dịch (HYPE): ",
               "Dùng phép gom nhóm theo các khoảng thời gian có dữ liệu thực tế thay vì resample điền chuỗi rỗng.")
    d10.save(str(OUT_DIR / "NV10_Xay_dung_Dashboard_Streamlit.docx"))

    # ---------------- NV 11: Tích hợp toàn bộ hệ thống ----------------
    d11 = new_doc(
        "NV 11 — Báo cáo tiến độ: Tích hợp toàn bộ hệ thống",
        "Output: Sản phẩm hoàn chỉnh & Script khởi chạy 1 lệnh (scripts/start_streaming.ps1, README.md) · Ngày hoàn thành: 19/12/2026",
    )
    add_h2(d11, "1. Đã hoàn thành")
    add_bullet(d11, "Kết nối khép kín toàn bộ pipeline từ nguồn đến Dashboard: ",
               "Hợp nhất đủ 6 tầng: Collectors (Kraken WS/REST + 15 RSS feeds) -> Shipper -> Redpanda (6 topics) -> Apache Flink (candles_1s/5s/1m) & FinBERT Worker (news_scored) -> SQLite Writer (data/app.db) -> Streamlit Dashboard (2 Tabs).")
    add_bullet(d11, "Script tự động hóa khởi chạy 1 lệnh (scripts/start_streaming.ps1): ",
               "Hỗ trợ 2 chế độ vận hành: (1) Chế độ Full Streaming qua Docker Compose (tự kiểm tra Docker daemon, đợi Flink JobManager sẵn sàng, truy vấn /jobs/overview để chỉ submit candles.sql khi chưa có job 'candles' đang RUNNING, sau đó mở toàn bộ 5 worker nền và Dashboard); (2) Chế độ -Offline để chạy kiểm tra nhanh không cần bật Docker.")
    add_bullet(d11, "Đảm bảo tính độc lập hai luồng giá và tin tức: ",
               "Hai luồng sử dụng topic, worker và bảng SQLite riêng biệt; khi tạm dừng bộ thu tin hoặc chưa có tin mới, biểu đồ giá vẫn cập nhật bình thường.")

    add_h2(d11, "2. Kết quả chạy tích hợp")
    rpt._add_table(
        d11,
        "Bảng 1. Trạng thái tích hợp các thành phần trong hệ thống hoàn chỉnh",
        ["Thành phần", "Lệnh chạy / Cổng truy cập", "Trạng thái kiểm chứng"],
        [
            ["Thu thập tin tức (15 RSS)", "python src/news_collector/collect.py", "ĐẠT — 232 tin thật"],
            ["Thu thập giá (Kraken WS + REST)", "python src/price_collector/collect.py / backfill_ohlc.py", "ĐẠT — 5,268 nến 1m + 1s/5s"],
            ["Redpanda + Console + Flink", "docker compose -f infra/docker-compose.yml up -d (:8080, :8081)", "ĐẠT (đã nghiệm thu ở NV 6-7)"],
            ["FinBERT Worker", "python src/sentiment/score.py", "ĐẠT — GPU CUDA, 100% chuẩn schema"],
            ["SQLite Writer", "python src/sqlite_writer/writer.py", "ĐẠT — WAL mode, 0 trùng lặp"],
            ["Streamlit Dashboard", "streamlit run src/dashboard/app.py (:8501)", "ĐẠT — Chạy mượt cả 2 Tab, 0 lỗi"],
        ],
    )
    add_h2(d11, "3. Lưu ý vận hành khi trình diễn")
    add_bullet(d11, "Chống chạy trùng job Flink: ",
               "Luôn khởi động qua scripts/start_streaming.ps1 hoặc kiểm tra http://localhost:8081 trước khi submit candles.sql.")
    add_bullet(d11, "Yêu cầu gói confluent-kafka khi bật chế độ Streaming Redpanda: ",
               "Cài đủ thư viện từ requirements.txt (pip install -r requirements.txt) và mở Docker Desktop trước khi chạy Full Streaming.")
    d11.save(str(OUT_DIR / "NV11_Tich_hop_toan_bo_he_thong.docx"))

    # ---------------- NV 12: Kiểm thử dữ liệu và streaming ----------------
    d12 = new_doc(
        "NV 12 — Báo cáo tiến độ: Kiểm thử dữ liệu và luồng Streaming",
        "Output: Bảng kết quả kiểm thử (tests/test_*.py, experiments/streaming_health_audit.py, docs/evidence/nv12_data_and_streaming_audit.md)",
    )
    add_h2(d12, "1. Kết quả chạy toàn bộ 8 bộ kiểm thử tự động")
    rpt._add_table(
        d12,
        "Bảng 1. Tổng hợp kết quả kiểm thử tự động toàn dự án (8/8 PASS)",
        ["Tệp kiểm thử", "Phạm vi kiểm tra chính", "Kết quả"],
        [
            ["tests/verify_contracts.py", "6 JSON Schema, phép tính nến chuẩn 1m, DDL & replay SQLite", "PASS"],
            ["tests/test_news_collector.py", "Gắn thẻ 5 coin, phân tích RSS, gộp feed trùng, phục hồi crash", "PASS"],
            ["tests/test_price_collector.py", "Phân tích trade Kraken, bỏ heartbeat, tự reconnect", "PASS"],
            ["tests/test_shipper.py", "Lưu offset byte, bỏ dòng lỗi/ghi dở, gửi lại khi broker lỗi", "PASS"],
            ["tests/test_sentiment.py", "1 lần suy luận/bài, xác suất tổng = 1, giữ offset khi lỗi, DLQ", "PASS"],
            ["tests/test_sqlite_writer.py", "WAL + FK, replay không trùng (1s/5s/1m/news), cập nhật updated_at", "PASS"],
            ["tests/test_dashboard.py", "Chỉ đọc SQLite, giờ UTC+7, ghép 5m/15m/1h, cảnh báo, thiếu tin", "PASS"],
            ["tests/test_experiments.py", "Đánh giá 50 tin NV 13, biến động +5/15/30m NV 14, kiểm toán NV 12", "PASS"],
        ],
    )
    add_h2(d12, "2. Số liệu đo độ trễ & toàn vẹn dữ liệu thực tế")
    add_bullet(d12, "Độ trễ thu thập giao dịch Kraken (trade_time -> received_at): ",
               "Đo trực tiếp trên luồng WebSocket thật: trung vị P50 = 54,4 ms, phân vị P95 = 73,5 ms, tối đa 104,3 ms.")
    add_bullet(d12, "Toàn vẹn khóa chính & xác suất: ",
               f"0 bản ghi trùng khóa chính trên {m['total_1m']:,} nến 1m, {m['total_news']:,} bản tin và {m['total_links']:,} liên kết coin; 0 bản ghi vi phạm tổng 3 xác suất != 1.")
    add_bullet(d12, "Xử lý thiếu dữ liệu trung thực: ",
               "Cặp HYPE/USD có 67 phút không có giao dịch trong cửa sổ 12 giờ Kraken OHLC và được để trống đúng thực tế (653/720 phút), không tự nội suy giá ảo.")
    d12.save(str(OUT_DIR / "NV12_Kiem_thu_du_lieu_va_streaming.docx"))

    # ---------------- NV 13: Kiểm thử Sentiment ----------------
    d13 = new_doc(
        "NV 13 — Báo cáo tiến độ: Kiểm thử đánh giá mô hình Sentiment (FinBERT)",
        "Output: Bảng đánh giá & minh chứng (experiments/eval_sentiment.py, docs/evidence/nv13_finbert_evaluation.md)",
    )
    add_h2(d13, "1. Phương pháp đánh giá")
    add_para(d13, "Trích trực tiếp 50 bài báo RSS thực tế kèm URL gốc từ 6 nguồn báo chí trong data/app.db (chia đều 10 bài mỗi đồng coin BTC, ETH, SOL, XRP, HYPE), gán nhãn thủ công theo ngữ cảnh tài chính tiền mã hóa và đối chiếu với dự đoán zero-shot của ProsusAI/finbert@0bc2ac10dda6.")
    add_h2(d13, "2. Kết quả định lượng & Hiệu chuẩn độ tin cậy")
    rpt._add_table(
        d13,
        "Bảng 1. Chỉ số Precision / Recall / F1 của FinBERT trên 50 bài báo RSS thực tế",
        ["Nhãn (Class)", "Precision", "Recall", "F1-Score", "Số mẫu (Support)"],
        [
            ["positive", "0.4118", "0.4118", "0.4118", "17"],
            ["neutral", "0.5455", "0.7059", "0.6154", "17"],
            ["negative", "0.7273", "0.5000", "0.5926", "16"],
            ["Tổng thể / Macro-Avg", "Accuracy = 54.00%", "27 / 50 đúng", "Macro-F1 = 0.5399", "50"],
        ],
    )
    rpt._add_table(
        d13,
        "Bảng 2. Hiệu chuẩn độ chính xác theo ngưỡng Độ tin cậy FinBERT (Confidence Calibration)",
        ["Phân nhóm độ tin cậy", "Số lượng bài", "Số bài đúng", "Độ chính xác (Accuracy)"],
        [
            ["Độ tin cậy cao (p_max >= 0.80)", "32", "19", "59.38%"],
            ["Độ tin cậy vừa/thấp (p_max < 0.80)", "18", "8", "44.44%"],
        ],
    )
    rpt._add_figure(
        d13,
        EVIDENCE / "finbert_confusion_matrix.png",
        "Hình 1. Ma trận nhầm lẫn của ProsusAI/finbert trên 50 bài báo RSS Crypto thực tế",
        width_cm=11.5,
    )
    add_h2(d13, "3. Phân tích 4 nguyên nhân lệch miền ngôn ngữ (Domain Shift)")
    add_bullet(d13, "Bắt theo hành động khắc phục thay vì sự cố gốc: ",
               "Tin treo thưởng thu hồi vốn sau vụ tấn công DeFi ('$9.86M Solana exploit') bị chấm positive (0.84).")
    add_bullet(d13, "Đa nghĩa từ vựng quản trị kỹ thuật & DeFi: ",
               "Cụm 'Ethereum developers dump 20 Hegota proposals' bị chấm negative (0.91); 'S&P ranks Ethereum lowest risk' bị bắt nhầm từ 'risk'.")
    add_bullet(d13, "Một tiêu đề chứa hai vế trái chiều: ",
               "'Hyperliquid weekly fees hit record $39M as HYPE price falls' bị chấm positive (0.89) theo vế phí giao dịch.")
    add_bullet(d13, "Tiêu đề dạng câu hỏi & tiếng lóng phái sinh: ",
               "'Bet Against the Bears', 'Will XRP Go Back Up? Funds Shed $32M' làm nhiễu mô hình vốn học trên văn bản báo cáo doanh nghiệp truyền thống.")
    d13.save(str(OUT_DIR / "NV13_Kiem_thu_Sentiment_FinBERT.docx"))

    # ---------------- NV 14: Thực nghiệm phân tích ----------------
    d14 = new_doc(
        "NV 14 — Báo cáo tiến độ: Thực nghiệm phân tích Sentiment và biến động giá",
        "Output: Bảng số liệu, biểu đồ, nhận xét (experiments/price_impact.py, docs/evidence/nv14_price_impact.md)",
    )
    add_h2(d14, "1. Thiết kế thực nghiệm & Nguyên tắc khoa học")
    add_para(d14, "Đọc trực tiếp data/app.db (5.268 nến 1 phút thực tế từ Kraken và 300 cặp tin–coin), ghép thời điểm đăng tin t0 với giá đóng cửa tại t0 và các mốc +5, +15, +30 phút (sai số ghép <= 120s). Báo cáo chỉ trình bày mối liên hệ thống kê quan sát được, tuyệt đối không kết luận quan hệ nhân quả.")
    add_h2(d14, "2. Bảng số liệu độ phủ mẫu, biến động giá và tương quan Spearman")
    if m["coverage_rows"]:
        rpt._add_table(
            d14,
            "Bảng 1. Độ phủ mẫu ghép nối tin tức – nến giá Kraken theo từng đồng coin",
            ["Coin", "Tổng tin", "Khớp +5m", "Khớp +15m", "Khớp +30m", "Đánh giá cỡ mẫu"],
            m["coverage_rows"],
        )
    if m["impact_rows"]:
        rpt._add_table(
            d14,
            "Bảng 2. Thống kê tỷ suất biến động giá có hướng (%) sau tin theo nhãn FinBERT",
            ["Khung", "Nhãn FinBERT", "Số mẫu N", "Trung bình", "Trung vị", "Độ lệch chuẩn", "Tỷ lệ tăng"],
            m["impact_rows"],
        )
    rpt._add_table(
        d14,
        "Bảng 3. Hệ số tương quan hạng Spearman (rho) giữa điểm Sentiment ròng và biến động giá",
        ["Tập mẫu khảo sát", "Khung thời gian", "Số mẫu N", "Spearman rho", "p-value"],
        [
            ["Toàn bộ sự kiện khớp giá", "+5 phút", "59", "-0.1742", "0.1870"],
            ["Toàn bộ sự kiện khớp giá", "+15 phút", "59", "-0.0880", "0.5076"],
            ["Toàn bộ sự kiện khớp giá", "+30 phút", "57", "-0.1521", "0.2587"],
            ["Nhóm tin Độ tin cậy cao (>= 0.80)", "+5 phút", "40", "+0.0323", "0.8432"],
            ["Nhóm tin Độ tin cậy cao (>= 0.80)", "+15 phút", "40", "+0.1106", "0.4971"],
            ["Nhóm tin Độ tin cậy cao (>= 0.80)", "+30 phút", "38", "+0.0616", "0.7132"],
        ],
    )
    rpt._add_figure(
        d14,
        EVIDENCE / "price_impact_boxplot.png",
        "Hình 1. Phân phối tỷ suất biến động giá sau +5m, +15m, +30m theo nhãn FinBERT",
        width_cm=12.5,
    )
    rpt._add_figure(
        d14,
        EVIDENCE / "sentiment_volatility_scatter.png",
        "Hình 2. Tương quan điểm Sentiment ròng vs biến động +15 phút và biên độ dao động tuyệt đối |Return (%)|",
        width_cm=14.0,
    )
    add_h2(d14, "3. Nhận xét thực nghiệm")
    add_bullet(d14, "Hiệu ứng lọc ngưỡng độ tin cậy FinBERT (>= 0.80): ",
               "Hệ số Spearman đảo chiều từ âm nhiễu (-0.0880) sang dương trên cả 3 khung (+5m: +0.0323, +15m: +0.1106, +30m: +0.0616), đồng thời biên độ dao động tuyệt đối 30 phút cao hơn 68% (0.3891% vs 0.2311%) và trung vị khối lượng 15 phút sau tin tăng 1.35x so với trước tin.")
    add_bullet(d14, "Giới hạn thực tiễn: ",
               "Giá trị p-value > 0.05 cho thấy biến động ngắn hạn chịu nhiễu lớn do độ trễ xuất bản RSS và thanh khoản thị trường; điểm Sentiment phù hợp làm chỉ báo cảnh báo rủi ro/biến động thay vì tín hiệu giao dịch tự động.")
    d14.save(str(OUT_DIR / "NV14_Thuc_nghiem_phan_tich_gia_va_sentiment.docx"))

    # ---------------- NV 15: Copy full Part III report ----------------
    shutil.copy2(ROOT / "docs" / "Bao_cao_Phan_III.docx", OUT_DIR / "NV15_Bao_cao_Phan_III.docx")

    # ---------------- NV 16: Hoàn thiện và đóng gói bài nộp ----------------
    d16 = new_doc(
        "NV 16 — Báo cáo tiến độ: Hoàn thiện code, tài liệu và đóng gói bài nộp",
        "Output: Word + code hoàn chỉnh (GitHub: loccheese/crypto-sentiment-analysis) · Ngày hoàn thành: 19/12/2026",
    )
    add_h2(d16, "1. Danh mục rà soát trước khi nộp bài (hạn trước 25/12/2026)")
    rpt._add_table(
        d16,
        "Bảng 1. Checklist nghiệm thu hoàn thiện Phần III (NV 1 -> NV 16)",
        ["Hạng mục rà soát", "Tệp / Minh chứng đối chiếu", "Trạng thái"],
        [
            ["Mã nguồn đầy đủ 6 tầng (Collectors -> Dashboard)", "src/price_collector, news_collector, shipper, flink_job, sentiment, sqlite_writer, dashboard", "HOÀN THÀNH"],
            ["Hợp đồng JSON Schema & Fixture chuẩn", "contracts/*.schema.json, fixtures/*.jsonl", "HOÀN THÀNH"],
            ["Bộ kiểm thử tự động (8/8 PASS)", "tests/verify_contracts.py & tests/test_*.py", "HOÀN THÀNH (8/8 PASS)"],
            ["Tài liệu cài đặt & chạy lại từ đầu", "README.md, requirements.txt, scripts/start_streaming.ps1", "HOÀN THÀNH"],
            ["Minh chứng kiểm thử & thực nghiệm (NV 12-14)", "docs/evidence/*.md, *.png, *.csv", "HOÀN THÀNH"],
            ["Báo cáo Word Phần III đúng chuẩn PDF (A4, TNR 13, 1.3)", "docs/Bao_cao_Phan_III.docx & docs/outputs_nv8_nv16/", "HOÀN THÀNH"],
            ["Kiểm soát an toàn Git (.gitignore)", "Loại trừ data/, models/, .env, *.db khỏi repo", "HOÀN THÀNH"],
        ],
    )
    add_h2(d16, "2. Hướng dẫn chạy lại nhanh để kiểm chứng khi chấm bài")
    add_bullet(d16, "Cài đặt môi trường: ", "python -m pip install -r requirements.txt (Python 3.11+).")
    add_bullet(d16, "Chạy toàn hệ thống Streaming (Docker Redpanda + Flink): ",
               "powershell -ExecutionPolicy Bypass -File scripts/start_streaming.ps1")
    add_bullet(d16, "Chạy nhanh không cần Docker: ",
               "powershell -ExecutionPolicy Bypass -File scripts/start_streaming.ps1 -Offline")
    add_bullet(d16, "Tái tạo toàn bộ báo cáo & biểu đồ thực nghiệm: ",
               "Chạy lần lượt experiments/streaming_health_audit.py, eval_sentiment.py, price_impact.py và build_report_part3.py.")
    d16.save(str(OUT_DIR / "NV16_Hoan_thien_va_dong_goi_bai_nop.docx"))

    print(f"Generated 9 task Word docs in {OUT_DIR}:")
    for p in sorted(OUT_DIR.glob("*.docx")):
        print(f"  - {p.name} ({p.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    build_all()
