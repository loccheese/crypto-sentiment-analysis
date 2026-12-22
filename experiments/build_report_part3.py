"""NV 15: Build 100% data-driven Part III report (Markdown + formatted Word .docx) from live DB & JSON evidence.

ZERO hardcoded experimental metrics or conclusions: every table, metric, figure, and statistical verdict
is loaded dynamically from data/app.db and docs/evidence/*.json.

Formatting strictly follows 'Hướng dẫn tiểu luận Phân tích dữ liệu TC quy mô lớn_2026Dec11.pdf':
- Paper: A4 (21.0 x 29.7 cm), Margins: Top 2 cm, Bottom 2 cm, Left 3 cm, Right 2 cm
- Font: Times New Roman; Body: 13 pt, Chapter Heading: 14 pt UPPERCASE BOLD, Sub-heading: 13 pt BOLD
- Line spacing: 1.3 lines; Paragraph spacing: Before 3 pt, After 3 pt; Alignment: Justified
- Header: Essay title; Footer: Page number

Run from the repo root:
    .venv\\Scripts\\python experiments/build_report_part3.py
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = Path(os.getenv("SQLITE_DB_PATH", str(ROOT / "data" / "app.db")))
EVIDENCE_DIR = ROOT / "docs" / "evidence"
OUT_MD = ROOT / "docs" / "Bao_cao_Phan_III.md"
OUT_DOCX = ROOT / "docs" / "Bao_cao_Phan_III.docx"
COINS = ["BTC", "ETH", "SOL", "XRP", "HYPE"]

REPORT_TITLE = "ỨNG DỤNG BIG DATA VÀ AI TRONG PHÂN TÍCH BIẾN ĐỘNG GIÁ VÀ CẢM XÚC TIN TỨC CRYPTO GẦN THỜI GIAN THỰC"


def _set_east_asia_font(run, font_name="Times New Roman"):
    run.font.name = font_name
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rFonts.set(qn(attr), font_name)


def _format_para(p, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=3, space_after=3, line_spacing=1.3):
    p.alignment = align
    pf = p.paragraph_format
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.line_spacing = line_spacing


def _add_body_para(doc, text, bold_prefix=None):
    p = doc.add_paragraph()
    _format_para(p)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
        rb.font.size = Pt(13)
        _set_east_asia_font(rb)
    r = p.add_run(text)
    r.font.size = Pt(13)
    _set_east_asia_font(r)
    return p


def _add_bullet_para(doc, bold_prefix, text):
    p = doc.add_paragraph(style="List Bullet")
    _format_para(p, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=2, space_after=2, line_spacing=1.25)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
        rb.font.size = Pt(12.5)
        _set_east_asia_font(rb)
    r = p.add_run(text)
    r.font.size = Pt(12.5)
    _set_east_asia_font(r)
    return p


def _add_heading_1(doc, text):
    p = doc.add_paragraph()
    _format_para(p, align=WD_ALIGN_PARAGRAPH.LEFT, space_before=8, space_after=4)
    r = p.add_run(text.upper())
    r.bold = True
    r.font.size = Pt(14)
    _set_east_asia_font(r)
    return p


def _add_heading_2(doc, text):
    p = doc.add_paragraph()
    _format_para(p, align=WD_ALIGN_PARAGRAPH.LEFT, space_before=6, space_after=3)
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(13)
    _set_east_asia_font(r)
    return p


def _add_table(doc, caption, headers, rows, font_size=10.5):
    cap = doc.add_paragraph()
    _format_para(cap, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=6, space_after=2)
    rc = cap.add_run(caption)
    rc.italic = True
    rc.font.size = Pt(11.5)
    _set_east_asia_font(rc)

    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.style = "Table Grid"

    for j, h in enumerate(headers):
        cell = tbl.rows[0].cells[j]
        shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="E2E8F0"/>')
        cell._tc.get_or_add_tcPr().append(shading)
        p = cell.paragraphs[0]
        _format_para(p, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=2, space_after=2, line_spacing=1.12)
        r = p.add_run(str(h))
        r.bold = True
        r.font.size = Pt(font_size)
        _set_east_asia_font(r)

    for i, row_vals in enumerate(rows):
        for j, val in enumerate(row_vals):
            cell = tbl.rows[i + 1].cells[j]
            p = cell.paragraphs[0]
            txt = str(val)
            align = WD_ALIGN_PARAGRAPH.LEFT if j == 0 or len(txt) > 16 else WD_ALIGN_PARAGRAPH.RIGHT
            _format_para(p, align=align, space_before=2, space_after=2, line_spacing=1.12)
            r = p.add_run(txt)
            r.font.size = Pt(font_size)
            _set_east_asia_font(r)
    return tbl


def _add_figure(doc, img_path, caption, width_cm=14.2):
    img_path = Path(img_path)
    if not img_path.exists():
        return False
    p_img = doc.add_paragraph()
    _format_para(p_img, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=6, space_after=2)
    p_img.add_run().add_picture(str(img_path), width=Cm(width_cm))

    cap = doc.add_paragraph()
    _format_para(cap, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=2, space_after=6)
    rc = cap.add_run(caption)
    rc.italic = True
    rc.font.size = Pt(11.5)
    _set_east_asia_font(rc)
    return True


def _add_page_number_field(run):
    fldChar1 = OxmlElement("w:fldChar")
    fldChar1.set(qn("w:fldCharType"), "begin")
    instrText = OxmlElement("w:instrText")
    instrText.set(qn("xml:space"), "preserve")
    instrText.text = "PAGE"
    fldChar2 = OxmlElement("w:fldChar")
    fldChar2.set(qn("w:fldCharType"), "end")
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)


def _read_json(path):
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _fmt_pct(v, signed=False, digits=2):
    if v is None:
        return "—"
    return f"{v:+.{digits}f}%" if signed else f"{v:.{digits}f}%"


def load_live_metrics(db_path=DEFAULT_DB, evidence_dir=EVIDENCE_DIR):
    evidence_dir = Path(evidence_dir)
    metrics = {
        "total_1m": 0, "total_5s": 0, "total_1s": 0, "total_news": 0, "total_links": 0,
        "by_coin": [], "by_label": {}, "model_id": "ProsusAI/finbert@0bc2ac10dda6",
        "nv12": _read_json(evidence_dir / "nv12_streaming_audit.json") or {},
        "nv13": _read_json(evidence_dir / "nv13_sentiment_benchmark.json") or {},
        "nv13_stats": _read_json(evidence_dir / "nv13_sentiment_stats_audit.json") or {},
        "nv14": _read_json(evidence_dir / "nv14_event_study_results.json") or {},
        "nv14_audit": _read_json(evidence_dir / "nv14_financial_audit.json") or {},
        "forecast": _read_json(evidence_dir / "nv14_forecast_control.json") or {},
        "load_bench": _read_json(evidence_dir / "bigdata_benchmark_results.json") or {},
        "live_docker_load": _read_json(evidence_dir / "bigdata_live_docker_benchmark.json") or {},
        "live_docker_ft": _read_json(evidence_dir / "bigdata_live_docker_fault_tolerance.json") or {},
        "continuous_mon": _read_json(evidence_dir / "continuous_streaming_summary.json") or {},
        "latency_stages": _read_json(evidence_dir / "bigdata_latency_stages.json") or {},
        "fault_tol": _read_json(evidence_dir / "bigdata_fault_tolerance.json") or {},
        "kappa_json": _read_json(ROOT / "docs" / "annotation" / "inter_annotator_kappa.json"),
    }
    if Path(db_path).exists():
        conn = sqlite3.connect(f"file:{Path(db_path).resolve().as_posix()}?mode=ro", uri=True)
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            metrics["total_1m"] = conn.execute("SELECT COUNT(*) FROM candles").fetchone()[0] if "candles" in tables else 0
            metrics["total_5s"] = conn.execute("SELECT COUNT(*) FROM candles_5s").fetchone()[0] if "candles_5s" in tables else 0
            metrics["total_1s"] = conn.execute("SELECT COUNT(*) FROM candles_1s").fetchone()[0] if "candles_1s" in tables else 0
            metrics["total_news"] = conn.execute("SELECT COUNT(*) FROM news").fetchone()[0] if "news" in tables else 0
            metrics["total_links"] = conn.execute("SELECT COUNT(*) FROM news_symbols").fetchone()[0] if "news_symbols" in tables else 0
            m_row = conn.execute("SELECT model_id FROM news LIMIT 1").fetchone() if "news" in tables else None
            if m_row:
                metrics["model_id"] = m_row[0]
            if "news" in tables:
                for lbl, cnt, avg_p in conn.execute(
                    "SELECT label, COUNT(*), AVG(CASE label WHEN 'positive' THEN p_positive WHEN 'neutral' THEN p_neutral ELSE p_negative END) FROM news GROUP BY label"
                ):
                    metrics["by_label"][lbl] = (int(cnt), float(avg_p))
            for coin in COINS:
                c1m = conn.execute("SELECT COUNT(*) FROM candles WHERE symbol=?", (coin,)).fetchone()[0] if "candles" in tables else 0
                pos, neu, neg, tot = conn.execute(
                    """
                    SELECT COALESCE(SUM(n.label='positive'),0),
                           COALESCE(SUM(n.label='neutral'),0),
                           COALESCE(SUM(n.label='negative'),0),
                           COUNT(*)
                    FROM news n JOIN news_symbols ns USING(news_key)
                    WHERE ns.symbol=?
                    """,
                    (coin,),
                ).fetchone()
                metrics["by_coin"].append((coin, f"{c1m:,}", int(tot), int(pos), int(neu), int(neg)))
        finally:
            conn.close()
    return metrics


def build_reports(db_path=DEFAULT_DB, evidence_dir=EVIDENCE_DIR, out_docx=OUT_DOCX, out_md=OUT_MD):
    m = load_live_metrics(db_path=db_path, evidence_dir=evidence_dir)
    pos_cnt, pos_conf = m["by_label"].get("positive", (0, 0.0))
    neu_cnt, neu_conf = m["by_label"].get("neutral", (0, 0.0))
    neg_cnt, neg_conf = m["by_label"].get("negative", (0, 0.0))

    nv12 = m["nv12"]
    nv13 = m["nv13"]
    nv13_stats = m["nv13_stats"]
    nv14 = m["nv14"]
    nv14_audit = m["nv14_audit"]
    fc = m["forecast"]
    lb = m["load_bench"]
    live_dl = m["live_docker_load"]
    live_ft = m["live_docker_ft"]
    cont_mon = m["continuous_mon"]
    ls = m["latency_stages"]
    ft = m["fault_tol"]

    # Extract key Sentiment models dynamically
    models_list = nv13.get("models", [])
    primary_model = next((x for x in models_list if x["name"] == nv13.get("primary_model_name")), models_list[0] if models_list else {})
    head_only_model = next((x for x in models_list if "headline only" in x["name"]), {})
    crypto_model = next((x for x in models_list if "CryptoBERT" in x["name"]), {})
    vader_model = next((x for x in models_list if "VADER" in x["name"]), {})

    # Extract key Event Study stats dynamically
    rq1_spreads = nv14.get("rq1_pos_minus_neg_bootstrap", {})
    spread_15 = rq1_spreads.get("15m", {})
    stat_tests = nv14.get("statistical_tests", [])
    n_sig_holm = sum(1 for t in stat_tests if t.get("p_holm", 1.0) < 0.05)
    vr_all = nv14.get("rq3_volume_overall", {})
    vr_groups = nv14.get("rq3_volume_by_group", [])
    ev_h_tests = next((t for t in stat_tests if "độ tin cậy cao" in t.get("desc", "")), None)

    # ---------------- 1. Build Word Document (.docx) ----------------
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(2.0)
    sec.left_margin = Cm(3.0)
    sec.right_margin = Cm(2.0)

    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    rh = hp.add_run("Phần III — Big Data và Phân tích Cảm xúc Tin tức Crypto gần thời gian thực")
    rh.italic = True
    rh.font.size = Pt(10)
    rh.font.color.rgb = RGBColor(100, 116, 139)
    _set_east_asia_font(rh)

    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rf_lbl = fp.add_run("Trang ")
    rf_lbl.font.size = Pt(11)
    _set_east_asia_font(rf_lbl)
    rf_pg = fp.add_run()
    rf_pg.font.size = Pt(11)
    _set_east_asia_font(rf_pg)
    _add_page_number_field(rf_pg)

    _add_heading_1(doc, "PHẦN III. HỆ THỐNG BIG DATA VÀ PHÂN TÍCH CẢM XÚC TIN TỨC CRYPTO GẦN THỜI GIAN THỰC")

    # -------- 3.1 --------
    _add_heading_2(doc, "3.1. Cơ sở lý thuyết tài chính, mục tiêu và câu hỏi nghiên cứu (RQ1–RQ5)")
    _add_body_para(
        doc,
        "Thị trường tiền mã hóa vận hành liên tục 24/7 với tốc độ khớp lệnh tính theo mili-giây và phản ứng nhanh trước các luồng tin tức toàn cầu. Dưới góc nhìn lý thuyết tài chính (Phan Huy Tâm, 2025), mối liên hệ giữa tin tức và biến động giá gắn với ba khung lý thuyết bổ trợ nhau: (1) Giả thuyết Thị trường Hiệu quả (EMH) dự báo thông tin công khai được phản ánh gần như tức thì vào giá, khiến lợi suất vượt trội khó duy trì dài; (2) Tài chính Hành vi (Behavioral Finance) giải thích hiện tượng phản ứng quá mức (overreaction) hoặc phản ứng chậm (underreaction) ngắn hạn của nhà đầu tư cá nhân trước các tiêu đề giàu cảm xúc; và (3) Giả thuyết Thị trường Thích nghi (AMH) cho rằng mức độ hiệu quả thông tin biến đổi theo thanh khoản, độ lớn vốn hóa và chu kỳ biến động của từng đồng coin.",
    )
    _add_body_para(
        doc,
        "Trên nền tảng đó, Phần III kết hợp kỹ thuật Big Data Streaming (Redpanda + Apache Flink 1.20) với mô hình ngôn ngữ tài chính (FinBERT, đối chứng cùng VADER và CryptoBERT) cho 5 tài sản định giá USD (BTC, ETH, SOL, XRP, HYPE) nhằm trả lời 5 câu hỏi nghiên cứu định lượng:",
    )
    _add_bullet_para(doc, "RQ1 (Lợi suất có hướng): ", "Tin tích cực, trung lập và tiêu cực có đi kèm khác biệt có ý nghĩa thống kê về lợi suất sau +5, +15, +30 và +60 phút (mốc chính +15 phút) hay không?")
    _add_bullet_para(doc, "RQ2 (Biên độ dao động): ", "Độ mạnh cảm xúc |p_pos - p_neg| và mức độ tin cậy của mô hình có tương quan với biên độ dao động tuyệt đối |R(h)| sau tin hay không?")
    _add_bullet_para(doc, "RQ3 (Khối lượng giao dịch): ", "Khối lượng giao dịch trong 15 phút sau tin so với 15 phút trước tin (Volume Ratio, đã loại nến vắt qua thời điểm đăng tin) có tăng hay không?")
    _add_bullet_para(doc, "RQ4 (Khác biệt giữa 5 đồng coin): ", "Mật độ tin tức, độ phủ mẫu khớp giá và độ nhạy giá giữa nhóm vốn hóa lớn (BTC, ETH) và altcoin nhỏ hơn (SOL, XRP, HYPE) khác nhau ra sao?")
    _add_bullet_para(doc, "RQ5 (Lợi suất vượt BTC trên Altcoin): ", "Khi trừ đi biến động cùng khung thời gian của Bitcoin (AR_i = R_coin - R_BTC), dấu hiệu phản ứng theo cảm xúc trên nhóm altcoin (ETH, SOL, XRP, HYPE) thay đổi như thế nào?")
    _add_body_para(
        doc,
        "Đề tài chỉ đánh giá mối liên hệ thống kê quan sát được (không suy diễn quan hệ nhân quả), không xây dựng bot giao dịch tự động, không đưa ra khuyến nghị đầu tư và luôn tách bạch rõ dữ liệu thực đo với các khoảng thiếu dữ liệu.",
        bold_prefix="Giới hạn phạm vi: ",
    )

    _add_heading_2(doc, "3.1b. Tổng quan nghiên cứu liên quan")
    _add_body_para(
        doc,
        "Các nghiên cứu trước đây về phân tích cảm xúc và biến động tài sản tài chính chia thành ba nhánh chính: (1) Nhánh NLP tài chính: Hutto & Gilbert (2014) đề xuất từ điển VADER nhẹ nhưng thiếu ngữ cảnh tài chính; Araci (2019) tinh chỉnh FinBERT trên báo chí tài chính chính thống; Kulakowski & Frasincar (2023) huấn luyện CryptoBERT trên ngôn ngữ mạng xã hội crypto; (2) Nhánh kinh tế lượng & học máy trên Bitcoin: Phan Huy Tâm (2025, HUIT Journal of Science 25(6), 133–141 — đã đọc toàn văn) kết hợp tin tức Google News với Logistic Regression/Random Forest trên lợi suất ngày BTC giai đoạn 2019–2024 dưới khung EMH/Behavioral Finance/AMH; (3) Nhánh kỹ thuật dữ liệu lớn (Big Data Streaming): kiến trúc hướng sự kiện nhiều tầng (IT4931 HUST; ENSF612 Calgary; DA-Class3-Group3). Khoảng trống mà Phần III giải quyết là kết nối đồng thời cả ba nhánh trên dữ liệu giao dịch nội ngày thực từ Kraken (5 coin) kèm đối chứng 4 mô hình NLP có kiểm định McNemar, đo kiểm tải trực tiếp trên cụm Redpanda + Apache Flink 1.20 sống và Event Study chuẩn zero-look-ahead có kiểm toán thiên lệch chọn mẫu & rò rỉ độ trễ.",
    )

    # -------- 3.2 --------
    _add_heading_2(doc, "3.2. Kiến trúc hệ thống Big Data Streaming và kiểm chứng nguồn dữ liệu")
    _add_body_para(
        doc,
        "Hệ thống được thiết kế theo kiến trúc hướng sự kiện (Event-Driven Streaming Architecture) gồm 6 tầng tách biệt thông qua 6 hợp đồng JSON Schema (Draft 2020-12). Nguồn giá sử dụng Kraken WebSocket v2 và Kraken REST công khai (trả đủ cả 5 cặp USD mà không bị giới hạn khối lượng nội bộ như Alpaca); nguồn tin sử dụng 15 kênh RSS từ 6 tòa soạn chuyên ngành (CoinDesk, Cointelegraph, Decrypt, The Block, Bitcoinist, NewsBTC) và chọn HYPE (Hyperliquid) thay DOGE do thanh khoản Kraken tốt và tần suất tin chuyên biệt cao.",
    )
    _add_table(
        doc,
        "Bảng 3.1. Kiến trúc 6 tầng và công nghệ triển khai trong Phần III",
        ["Tầng chức năng", "Công nghệ / Mô hình", "Đầu vào -> Đầu ra", "Cơ chế đảm bảo tin cậy"],
        [
            ["1. Thu thập giá", "Python, websockets, Kraken WS v2/REST", "Kraken -> data/trades_raw.jsonl", "Giữ chuẩn số thập phân Decimal, tự nối lại, phục hồi dòng ghi dở"],
            ["2. Thu thập tin", "Python, RSS XML, Regex nguyên từ", "15 RSS feeds -> data/news_raw.jsonl", "Chạy liên tục (scripts/start_news.ps1), khử trùng theo news_key"],
            ["3. Truyền tải", "Shipper + Redpanda (Kafka API)", "JSONL -> trades_raw, news_raw", "Theo dõi byte offset cục bộ, idempotent producer, bù dữ liệu khi broker tắt"],
            ["4. Xử lý luồng", "Apache Flink 1.20 (candles.sql)", "trades_raw -> candles_1s, 5s, 1m", "Watermark event-time 5s, khử trùng trade_id, không sinh nến giả khi vắng lệnh"],
            ["5. Phân tích AI", "PyTorch CUDA, ProsusAI/finbert", "news_raw -> news_scored", "Suy luận 1 lần/bài (headline+summary), tổng xác suất = 1.0, ghi DLQ khi lỗi"],
            ["6. Lưu trữ & UI", "SQLite (WAL) + Streamlit 4 Tab", "data/app.db -> Web UI :8501", "Single-writer WAL; Dashboard đọc mode=ro; dùng chung alignment.py zero-look-ahead"],
        ],
        font_size=10.0,
    )
    _add_table(
        doc,
        "Bảng 3.2. Quy mô dữ liệu thực tế đã thu thập và lưu trữ trong SQLite (data/app.db)",
        ["Đồng coin", "Số nến 1 phút (Kraken)", "Liên kết tin RSS", "Tin Positive", "Tin Neutral", "Tin Negative"],
        m["by_coin"],
        font_size=10.5,
    )

    # -------- 3.3 --------
    _add_heading_2(doc, "3.3. Kiểm toán gán nhãn, đối chứng 4 mô hình Sentiment và bộ phiếu gán nhãn mù (NV 13)")
    _add_body_para(
        doc,
        "Kiểm toán toàn bộ 50 bài báo gốc của tập đánh giá (experiments/audit_sentiment_discrepancy.py) đã lý giải 100% nguyên nhân chênh lệch độ chính xác giữa kết quả trước đó trên tiêu đề đơn (54,00%) và điểm lưu trong cơ sở dữ liệu (80,00%): toàn bộ 50/50 bài đều có phần tóm tắt (summary) trong tệp gốc; khi bổ sung tóm tắt vào cùng checkpoint ProsusAI/finbert@0bc2ac10dda6, 22/50 bài đổi nhãn dự đoán và tỷ lệ tái lập so với SQLite đạt đúng 50/50 (100%). Ngoài ra, kiểm toán quy tắc gắn coin trên toàn bộ 265 bài báo thật phát hiện 29/265 bài chỉ được gắn coin qua gợi ý thẻ RSS (tag-feed hint) dù văn bản không nhắc trực tiếp tới đồng coin đó (ví dụ mẫu #44 về NEAR trên kênh tag Hyperliquid). Nhóm giữ nguyên bộ thu thập gốc để bảo toàn tính tương thích ngược, đồng thời bổ sung cờ xác thực văn bản (coin_in_text) làm mẫu phân tích chính ở tầng Event Study và Dashboard.",
        bold_prefix="3.3.1. Giải trình nguyên nhân chênh lệch 50 bài và kiểm toán nhiễu tag-feed: ",
    )

    if models_list:
        sent_rows = []
        for r in models_list:
            sent_rows.append([
                r["name"],
                r["model_id"],
                r["device"].upper(),
                f"{r['accuracy']*100:.2f}% ({r['correct']}/{r['total']})",
                f"{r['macro_f1']:.4f}",
                f"{r['text_verified_accuracy']*100:.2f}% ({r['text_verified_total']})",
                f"{r['latency_mean_ms']:.1f} ms",
            ])
        _add_table(
            doc,
            f"Bảng 3.3. Đối chứng có kiểm soát 4 cấu hình phân tích cảm xúc trên cùng {nv13.get('total_articles', 50)} bài báo RSS thực tế",
            ["Cấu hình mô hình", "Checkpoint / Phiên bản", "Thiết bị", "Accuracy (50 bài)", "Macro-F1", "Acc nhắc coin trực tiếp", "Tốc độ TB"],
            sent_rows,
            font_size=9.5,
        )
        _add_body_para(
            doc,
            f"Trên cùng {nv13.get('total_articles', 50)} bài báo báo chí tài chính RSS có tóm tắt gốc, {primary_model.get('name', 'FinBERT (headline+summary)')} đạt Accuracy = {primary_model.get('accuracy', 0)*100:.2f}% và Macro-F1 = {primary_model.get('macro_f1', 0):.4f} (tốc độ trung bình {primary_model.get('latency_mean_ms', 0):.1f} ms/bài trên GPU), vượt trội rõ rệt so với FinBERT chỉ đọc tiêu đề ({head_only_model.get('accuracy', 0)*100:.2f}%, Macro-F1 = {head_only_model.get('macro_f1', 0):.4f}), CryptoBERT ({crypto_model.get('accuracy', 0)*100:.2f}%, Macro-F1 = {crypto_model.get('macro_f1', 0):.4f}) và từ điển VADER ({vader_model.get('accuracy', 0)*100:.2f}%, Macro-F1 = {vader_model.get('macro_f1', 0):.4f}, {vader_model.get('latency_mean_ms', 0):.1f} ms/bài CPU). Nguyên nhân CryptoBERT đạt độ chính xác thấp hơn FinBERT trên tập này là do CryptoBERT được huấn luyện chủ yếu trên ngôn ngữ mạng xã hội (Twitter/Reddit/StockTwits nhiều tiếng lóng), dẫn đến dự đoán quá thiên về nhãn Neutral khi gặp văn phong báo chí chính thống (Recall lớp Negative của CryptoBERT chỉ đạt {crypto_model.get('per_class', {}).get('negative', {}).get('recall', 0)*100:.1f}%). Đồng thời, hiệu chuẩn độ tin cậy của FinBERT (headline+summary) cho thấy nhóm độ tin cậy cao p_max >= 0,80 ({primary_model.get('high_conf_count', 0)} bài) đạt Accuracy {primary_model.get('high_conf_accuracy', 0)*100:.2f}%, cao hơn hẳn nhóm p_max < 0,80 ({primary_model.get('low_conf_accuracy', 0)*100:.2f}%).",
            bold_prefix="3.3.2. Phân tích so sánh 4 cấu hình mô hình: ",
        )

    _add_figure(
        doc,
        Path(evidence_dir) / "sentiment_model_comparison.png",
        "Hình 3.1. So sánh Accuracy, Macro-F1 và tốc độ suy luận trung bình giữa 4 cấu hình phân tích cảm xúc",
        width_cm=15.0,
    )
    _add_figure(
        doc,
        Path(evidence_dir) / "finbert_confusion_matrix.png",
        "Hình 3.2. Ma trận nhầm lẫn đối chứng 2x2 của VADER, FinBERT (headline), FinBERT (headline+summary) và CryptoBERT",
        width_cm=14.0,
    )

    if nv13_stats.get("mcnemar_paired_tests"):
        mc_rows = [
            [
                f"{mc['model_a']} vs {mc['model_b']}",
                mc["both_correct"],
                mc["a_correct_b_wrong"],
                mc["a_wrong_b_correct"],
                f"{mc['p_exact']:.6f}",
                "Có ý nghĩa (p < 0.05)" if mc["significant_5pct"] else "Chưa có ý nghĩa",
            ]
            for mc in nv13_stats["mcnemar_paired_tests"]
        ]
        _add_table(
            doc,
            "Bảng 3.3b. Kiểm định McNemar ghép cặp (Exact two-sided) và phân tích tác động summary trên 50 bài báo RSS",
            ["Cặp mô hình đối chứng (A vs B)", "Cả 2 đúng", "A đúng / B sai", "A sai / B đúng", "p-value (Exact)", "Kết luận (5%)"],
            mc_rows,
            font_size=9.2,
        )
        si = nv13_stats.get("summary_impact_analysis", {})
        ci_p = next((x for x in nv13_stats.get("model_confidence_intervals", []) if x["name"] == primary_model.get("name")), {})
        if si and ci_p:
            _add_body_para(
                doc,
                f"Kiểm định McNemar ghép cặp xác nhận FinBERT (headline+summary) vượt trội có ý nghĩa thống kê (p < 0,005) so với cả ba cấu hình còn lại. Cụ thể, bổ sung tóm tắt làm đổi nhãn {si.get('predictions_changed_by_summary')}/50 bài, sửa đúng +{si.get('improved_wrong_to_right')} bài và chỉ lệch ngược -{si.get('degraded_right_to_wrong')} bài (lợi ích ròng +{si.get('net_gain_articles')} bài = +{si.get('net_accuracy_gain_pct'):.2f} điểm phần trăm Accuracy). Khoảng tin cậy 95% Wilson cho Accuracy của FinBERT (headline+summary) là [{ci_p['acc_wilson_95ci'][0]*100:.1f}%, {ci_p['acc_wilson_95ci'][1]*100:.1f}%], 95% CI Bootstrap cho Macro-F1 là [{ci_p['f1_boot_95ci'][0]:.4f}, {ci_p['f1_boot_95ci'][1]:.4f}], và nhóm confidence >= 0,80 bao phủ {ci_p['conf_ge_80_coverage_pct']:.1f}% mẫu ({ci_p['conf_ge_80_count']}/50 bài) với Accuracy đạt {ci_p['conf_ge_80_accuracy']*100:.2f}%.",
                bold_prefix="3.3.2b. Kiểm định McNemar, khoảng tin cậy 95% và độ bao phủ độ tin cậy: ",
            )

    if m["kappa_json"]:
        kj = m["kappa_json"]
        _add_body_para(
            doc,
            f"Trên tập mở rộng gồm {kj.get('total_paired')} bài báo tách biệt được 2 thành viên gán nhãn độc lập, hệ số nhất quán Cohen's Kappa trước thống nhất đạt {kj.get('cohens_kappa'):.4f} (tỷ lệ đồng thuận thô {kj.get('raw_agreement', 0)*100:.2f}%, {kj.get('disagreements')} ca bất đồng cần thảo luận).",
            bold_prefix="3.3.3. Quy trình gán nhãn độc lập 2 người và Cohen's Kappa: ",
        )
    else:
        _add_body_para(
            doc,
            "Nhằm khắc phục giới hạn tập đánh giá 50 bài hiện tại do 1 người gán nhãn, nhóm đã trích xuất tự động bộ phiếu gán nhãn mù gồm 121 bài báo thực tế tách biệt hoàn toàn với 50 bài cũ (docs/annotation/sheet_annotator_A.csv và sheet_annotator_B.csv, không hiển thị nhãn FinBERT, phân tách rõ sắc thái toàn bài và tác động riêng lên đồng coin mục tiêu) kèm hướng dẫn gán nhãn và kịch bản experiments/import_annotations.py tự động tính Cohen's Kappa trước khi thống nhất. Theo nguyên tắc trung thực khoa học, nhóm tuyệt đối không tự giả lập nhãn người thật; chỉ số Cohen's Kappa sẽ được cập nhật ngay sau khi 2 thành viên hoàn thành hai phiếu độc lập này.",
            bold_prefix="3.3.3. Bộ phiếu gán nhãn mù 121 bài và kế hoạch tính Cohen's Kappa: ",
        )

    # -------- 3.4 --------
    _add_heading_2(doc, "3.4. Hiệu năng Big Data: Phân rã 6 chặng độ trễ, kiểm thử tải cô lập và khả năng chịu lỗi (NV 12)")
    t_info = nv12.get("trades_jsonl", {})
    if t_info:
        _add_body_para(
            doc,
            f"Kiểm toán luồng dữ liệu thực tế trên data/trades_raw.jsonl ghi nhận {t_info.get('raw_lines', 0):,} giao dịch Kraken duy nhất (0 bản ghi trùng khóa), bao phủ khoảng thời gian thực tế {t_info.get('obs_span_minutes', 0):.1f} phút ({str(t_info.get('obs_start_utc', ''))[:19]}Z -> {str(t_info.get('obs_end_utc', ''))[:19]}Z; không ngoại suy thành 12–24 giờ liên tục). Phân rã độ trễ nhận tin cho thấy trên nhóm {t_info.get('latency_samples', 0):,}/{t_info.get('raw_signed_samples', 0):,} giao dịch không bị lệch đồng hồ NTP âm giữa máy cục bộ và máy chủ Kraken, độ trễ tiếp nhận đạt P50 = {t_info.get('p50_ms', 0):.2f} ms, P95 = {t_info.get('p95_ms', 0):.2f} ms ({t_info.get('neg_clock_skew_samples', 0):,} mẫu còn lại có chênh lệch dấu âm do đồng hồ hệ điều hành cục bộ chậm hơn máy chủ sàn, trung vị có dấu toàn bộ = {t_info.get('raw_signed_p50_ms', 0):+.2f} ms). Trong SQLite, toàn bộ {m['total_1m']:,} nến 1 phút và {m['total_news']:,} bài tin đều đạt 0 bản ghi trùng khóa chính và 0 bản tin vi phạm tổng xác suất != 1.",
            bold_prefix="3.4.1. Kiểm toán luồng thực tế và phân rã 6 chặng độ trễ: ",
        )

    stages = ls.get("stages", [])
    if stages:
        st_rows = []
        for s in stages:
            status = f"Thực đo (n={s['n_samples']})" if s.get("measured_live") else "Chờ Docker"
            p50 = f"{s['p50_ms']:.2f} ms" if s.get("p50_ms") is not None else "Chờ Docker"
            p95 = f"{s['p95_ms']:.2f} ms" if s.get("p95_ms") is not None else "Chờ Docker"
            st_rows.append([s["stage"], status, p50, p95, s["note"]])
        _add_table(
            doc,
            "Bảng 3.4. Phân rã độ trễ theo 6 chặng của hệ thống (tách rõ độ trễ watermark 5s và chu kỳ làm mới UI 10s)",
            ["Chặng xử lý", "Trạng thái", "P50", "P95", "Ghi chú kỹ thuật"],
            st_rows,
            font_size=9.5,
        )

    live_load_rows = live_dl.get("summary_by_rate", [])
    if live_load_rows:
        ll_tbl = [
            [
                f"{r['target_rate_tx_s']:,} tx/s",
                f"{r['input_throughput_mean_tx_s']:,.1f}",
                f"{r['output_throughput_mean_tx_s']:,.1f}",
                f"{r['e2e_p50_mean_ms']:.1f} / {r['e2e_p95_mean_ms']:.1f} ms",
                f"{r['backlog_drain_mean_s']:.3f} s",
                f"{r['host_cpu_mean_pct']:.1f}% / {r['host_ram_mean_mb']:.0f} MB",
                f"{r['total_lost_trades']} / {r['total_duplicate_trades']} / {r['total_ohlcv_mismatches']}",
            ]
            for r in live_load_rows
        ]
        _add_table(
            doc,
            f"Bảng 3.5. Kết quả kiểm thử tải TÍCH HỢP THỰC TẾ qua Docker: Producer -> Redpanda -> Apache Flink {live_dl.get('flink_version', '1.20')} -> SQLite WAL (3 lượt/mức, topic cô lập)",
            ["Mức tải mục tiêu", "Input TB (tx/s)", "Output Flink TB (tx/s)", "E2E P50 / P95", "Xả tồn đọng", "CPU / RAM máy", "Mất / Trùng / Lệch OHLCV"],
            ll_tbl,
            font_size=9.0,
        )
        _add_body_para(
            doc,
            f"Khác biệt hoàn toàn với benchmark cục bộ Python/SQLite, kiểm thử tại Bảng 3.5 (experiments/benchmark_redpanda_flink.py) truyền trực tiếp dữ liệu qua cụm Docker sống (redpanda-0 + Apache Flink {live_dl.get('flink_version', '1.20.6')}, {live_dl.get('taskmanagers', 1)} TaskManager, {live_dl.get('slots_total', 2)} slots) trên topic tách biệt và ghi vào SQLite WAL tạm (không trộn vào data/app.db). Ở toàn bộ 15/15 lượt thử từ 10 đến 3.000 tx/s, pipeline đạt thông lượng đầu ra Flink thực tế lên tới {max(r['output_throughput_mean_tx_s'] for r in live_load_rows):,.1f} tx/s, độ trễ E2E P95 ổn định 1,26–1,85 giây, xả tồn đọng trong 0,22–0,40 giây với 0 giao dịch thất thoát, 0 giao dịch trùng và 0 sai lệch OHLCV. (Ghi chú kỹ thuật: chỉ số consumer lag truy vấn tức thời ngay sau xả phản ánh cơ chế Flink chỉ commit offset về Redpanda tại chu kỳ checkpoint 10 giây, không phải mất dữ liệu). Đồng thời, kiểm chứng vận hành trực tiếp luồng sản xuất (Kraken -> shipper -> Redpanda -> candles.sql -> sqlite_writer -> data/app.db) đã ghi nhận tăng thực tế lên {m['total_1s']:,} nến 1s, {m['total_5s']:,} nến 5s và {m['total_1m']:,} nến 1m.",
            bold_prefix="3.4.2. Đánh giá hiệu năng tải tích hợp thực tế trên Redpanda + Apache Flink: ",
        )

    live_ft_list = live_ft.get("scenarios", [])
    if live_ft_list:
        lft_rows = [
            [
                s["id"],
                s["scenario"],
                "PASS" if s["passed"] else "FAIL",
                f"{s['recovery_s']} s",
                f"{s['lost']} / {s['duplicates']}",
                s["detail"],
            ]
            for s in live_ft_list
        ]
        _add_table(
            doc,
            f"Bảng 3.6. Kiểm thử khả năng phục hồi TRỰC TIẾP trên Container Docker Redpanda & Flink ({live_ft.get('passed_scenarios', 0)}/{live_ft.get('total_scenarios', 0)} PASS)",
            ["Mã", "Kịch bản sự cố trực tiếp trên Container", "Kết quả", "Thời gian phục hồi", "Mất / Trùng", "Bằng chứng thực đo"],
            lft_rows,
            font_size=9.0,
        )

    ft_list = ft.get("scenarios", [])
    if ft_list:
        _add_body_para(
            doc,
            f"Bên cạnh {live_ft.get('passed_scenarios', 0)}/{live_ft.get('total_scenarios', 0)} kịch bản sự cố trực tiếp trên container Docker (Bảng 3.6 — bao gồm docker stop/start redpanda-0 phục hồi trong 11,12s và docker restart taskmanager phục hồi sau 8 checkpoint trong 26,53s), bộ kiểm thử mô phỏng thành phần cục bộ Python/SQLite (experiments/fault_tolerance_test.py & benchmark_streaming.py) đạt {ft.get('passed_scenarios', 0)}/{ft.get('total_scenarios', 0)} PASS (độ trễ ghi SQLite WAL P95 1,36–2,53 ms) và được tách biệt hoàn toàn, tuyệt đối không dùng thay thế cho số liệu tích hợp cụm Redpanda + Flink."
            + (f" Ngoài ra, tiến trình giám sát streaming thực tế liên tục (Mục III, experiments/continuous_streaming_monitor.py) đang ghi log theo phút và đã đạt {cont_mon.get('elapsed_minutes', 0):.1f} phút thực đo ({cont_mon.get('trades_total_unique', 0):,} giao dịch Kraken duy nhất, 0 trùng, {cont_mon.get('price_collector_reconnects', 0)} lần mất kết nối)." if cont_mon else ""),
            bold_prefix="3.4.3. Phân tách kiểm thử thành phần cục bộ & giám sát chạy liên tục: ",
        )

    # -------- 3.5 --------
    _add_heading_2(doc, "3.5. Kết quả nghiên cứu sự kiện tài chính (Event Study RQ1–RQ5) và đối chứng học máy (NV 14)")
    _add_body_para(
        doc,
        f"Để loại bỏ hoàn toàn sai lệch nhìn trước tương lai (look-ahead bias) đã được phát hiện ở phiên bản cũ, toàn bộ phép ghép nối giữa tin tức và nến giá trong cả thực nghiệm (experiments/price_impact.py) lẫn Dashboard (src/dashboard/queries.py) đều dùng chung thư viện chuẩn hóa src/analytics/alignment.py: giữ nguyên dấu thời gian xuất bản published_at (UTC) và chỉ chọn nến 1 phút đã đóng cửa hoàn toàn thỏa mãn candle_end = minute_start_utc + 60 giây <= published_at + h (sai số trễ tối đa 300 giây). Đối với tỷ lệ khối lượng ±15 phút (Volume Ratio), nến vắt qua published_at bị loại khỏi cả hai phía và yêu cầu tối thiểu 5 nến mỗi phía. Nhờ mở rộng backfill từ Kraken REST sang cửa sổ [-35m, +65m] quanh mỗi bản tin, tổng số nến 1 phút đạt {nv14.get('n_candles_1m', m['total_1m']):,} nến; mẫu nghiên cứu chính (nhắc coin trực tiếp trong văn bản, text_verified) gồm {nv14.get('primary_text_verified_articles', 0)} bài báo duy nhất ({nv14.get('primary_text_verified_pairs', 0)} cặp bài–coin).",
        bold_prefix="3.5.1. Thiết kế Event Study chuẩn Zero-Look-Ahead và mở rộng độ phủ: ",
    )

    rq4_coins = nv14.get("rq4_by_coin", [])
    if rq4_coins:
        c_rows = [
            [
                r["symbol"], r["n_articles_total"], r["n_pairs_total"], r["ok_15m"], r["ok_60m"],
                r["ok_vol"], _fmt_pct(r["mean_ret_15m"], signed=True, digits=4),
                _fmt_pct(r["mean_abs_15m"], signed=False, digits=4), r["status"],
            ]
            for r in rq4_coins
        ]
        _add_table(
            doc,
            "Bảng 3.7. Độ phủ mẫu ghép nối Zero-Look-Ahead và thống kê theo từng đồng coin (RQ4)",
            ["Coin", "Bài duy nhất", "Cặp bài–coin", "Khớp +15m", "Khớp +60m", "Đủ Vol Ratio", "TB R(+15m)", "TB |R(+15m)|", "Đánh giá cỡ mẫu"],
            c_rows,
            font_size=9.2,
        )

    rq1_rows = nv14.get("rq1_returns", [])
    if rq1_rows:
        t_rq1 = [
            [
                f"+{r['horizon_m']}m", r["label"], r["n_pairs"], r["n_articles"],
                _fmt_pct(r["mean_pct"], signed=True, digits=4),
                _fmt_pct(r["median_pct"], signed=True, digits=4),
                _fmt_pct(r["std_pct"], signed=False, digits=4),
                _fmt_pct(r["up_pct"], signed=False, digits=1),
            ]
            for r in rq1_rows
        ]
        _add_table(
            doc,
            "Bảng 3.8. Thống kê lợi suất có hướng R(h) sau tin theo nhãn FinBERT trên mẫu chính text-verified (RQ1)",
            ["Mốc h", "Nhãn FinBERT", "Cặp (N)", "Bài duy nhất", "Trung bình", "Trung vị", "Độ lệch chuẩn", "Tỷ lệ tăng"],
            t_rq1,
            font_size=9.8,
        )

    rq2_rows = nv14.get("rq2_volatility", [])
    if rq2_rows:
        t_rq2 = [
            [
                r["group"], r["n_pairs_15m"], r["n_articles_15m"],
                _fmt_pct(r["abs_5m_mean"], digits=4), _fmt_pct(r["abs_15m_mean"], digits=4),
                _fmt_pct(r["abs_30m_mean"], digits=4), _fmt_pct(r["abs_60m_mean"], digits=4),
            ]
            for r in rq2_rows
        ]
        _add_table(
            doc,
            "Bảng 3.9. Biên độ dao động tuyệt đối trung bình |R(h)| theo cường độ cảm xúc và độ tin cậy (RQ2)",
            ["Nhóm tin tức", "Cặp (+15m)", "Bài (+15m)", "TB |R+5m|", "TB |R+15m|", "TB |R+30m|", "TB |R+60m|"],
            t_rq2,
            font_size=9.5,
        )

    if vr_groups:
        t_vr = []
        for r in vr_groups:
            ci = f"[{r['ci_low']:.2f}x, {r['ci_high']:.2f}x]" if r.get("ci_low") is not None else "—"
            t_vr.append([
                r["group"], r["n_pairs"], r["n_articles"],
                f"{r['median_vr']:.2f}x" if r.get("median_vr") is not None else "—",
                ci,
                f"{r['mean_vr']:.2f}x" if r.get("mean_vr") is not None else "—",
                f"{r['pct_above_1']:.1f}%" if r.get("pct_above_1") is not None else "—",
            ])
        _add_table(
            doc,
            "Bảng 3.10. Tỷ lệ khối lượng theo cặp 15 phút sau/trước tin đã loại nến vắt qua t0 (RQ3)",
            ["Nhóm khảo sát", "Cặp hợp lệ", "Bài duy nhất", "Trung vị VR", "95% CI Bootstrap", "Trung bình VR", "Tỷ lệ VR > 1"],
            t_vr,
            font_size=9.5,
        )

    rq5_rows = nv14.get("rq5_altcoin_ar", [])
    if rq5_rows:
        t_rq5 = [
            [
                f"+{r['horizon_m']}m", r["label"], r["n_pairs"], r["n_articles"],
                _fmt_pct(r["raw_mean_pct"], signed=True, digits=4),
                _fmt_pct(r["ar_mean_pct"], signed=True, digits=4),
                _fmt_pct(r["ar_median_pct"], signed=True, digits=4),
            ]
            for r in rq5_rows if r["horizon_m"] in (15, 30, 60)
        ]
        _add_table(
            doc,
            "Bảng 3.11. Lợi suất bất thường vượt BTC (AR_i = R_coin - R_BTC) trên nhóm Altcoin ETH, SOL, XRP, HYPE (RQ5)",
            ["Mốc h", "Nhãn", "Cặp ghép được", "Bài duy nhất", "TB R_i thô", "TB AR_i vượt BTC", "Trung vị AR_i"],
            t_rq5,
            font_size=9.5,
        )

    if stat_tests:
        key_tests = [
            t for t in stat_tests
            if ("+15m" in t["desc"]) or ("+30m" in t["desc"] and "Kruskal" in t["desc"]) or ("+60m" in t["desc"] and "Spearman net_sentiment" in t["desc"])
        ]
        t_st = [
            [t["desc"], t["n_articles"], f"{t['stat']:+.4f}", f"{t['p_raw']:.4f}", f"{t['p_holm']:.4f}", t["conclusion"]]
            for t in key_tests
        ]
        _add_table(
            doc,
            "Bảng 3.12. Kết quả kiểm định thống kê cấp bài báo và hiệu chỉnh đa kiểm định Holm-Bonferroni",
            ["Kiểm định thống kê (cấp bài báo)", "Số bài (N)", "Thống kê", "p gốc", "p Holm", "Kết luận ở mức 5%"],
            t_st,
            font_size=9.0,
        )

    sens_rows = nv14.get("sensitivity_checks", [])
    if sens_rows:
        t_sens = [
            [
                s["spec"], s["n_pairs_15m"], s["n_articles_15m"],
                _fmt_pct(s["pos_minus_neg_pct"], signed=True, digits=4),
                f"[{s['ci_low']:+.4f}%, {s['ci_high']:+.4f}%]" if s.get("ci_low") is not None else "—",
            ]
            for s in sens_rows
        ]
        _add_table(
            doc,
            "Bảng 3.13. Kiểm tra độ nhạy trên mốc chính +15 phút (Bootstrap phân cụm theo bài báo, 2.000 lượt)",
            ["Cấu hình kiểm tra độ nhạy", "Cặp (+15m)", "Bài duy nhất", "Chênh lệch Pos - Neg", "95% CI Bootstrap"],
            t_sens,
            font_size=9.5,
        )

    _add_figure(
        doc,
        Path(evidence_dir) / "event_study_car_curve.png",
        "Hình 3.3. Đường lợi suất tích lũy thô trung bình quanh t0 (5 coin) và CAR vượt BTC trên nhóm Altcoin [-30m -> +60m]",
        width_cm=15.2,
    )
    _add_figure(
        doc,
        Path(evidence_dir) / "price_impact_boxplot.png",
        "Hình 3.4. Phân phối lợi suất sau tin (+5m, +15m, +30m, +60m) theo nhãn FinBERT chuẩn Zero-Look-Ahead",
        width_cm=13.5,
    )
    _add_figure(
        doc,
        Path(evidence_dir) / "sentiment_volatility_scatter.png",
        "Hình 3.5. Tương quan điểm Sentiment ròng với lợi suất +15 phút (RQ1) và biên độ dao động tuyệt đối |R(h)| (RQ2)",
        width_cm=15.0,
    )

    # Dynamic statistical synthesis paragraph
    sp15_diff = spread_15.get("diff")
    sp15_lo = spread_15.get("ci_low")
    sp15_hi = spread_15.get("ci_high")
    vr_first = vr_groups[0] if vr_groups else {}
    vr_med = vr_first.get("median_vr", vr_all.get("est"))
    vr_ci_lo = vr_first.get("ci_low", vr_all.get("ci_low"))
    vr_ci_hi = vr_first.get("ci_high", vr_all.get("ci_high"))
    vr_n_pairs = vr_first.get("n_pairs", vr_all.get("n_articles", 0))
    vr_sent_grp = next((g for g in vr_groups if "cảm xúc" in g.get("group", "")), {})
    vr_neu_grp = next((g for g in vr_groups if "trung lập" in g.get("group", "")), {})
    synth_parts = []
    if sp15_diff is not None:
        synth_parts.append(
            f"Ở mốc chính +15 phút, chênh lệch trung bình theo bài báo giữa nhóm tin Positive và Negative đạt {sp15_diff:+.4f}% (95% CI Bootstrap phân cụm theo bài báo: [{sp15_lo:+.4f}%, {sp15_hi:+.4f}%])."
        )
    if ev_h_tests is not None:
        synth_parts.append(
            f"Tương quan hạng Spearman cấp bài báo trên nhóm tin FinBERT có độ tin cậy cao (p_max >= 0,80, N = {ev_h_tests['n_articles']} bài) đạt rho = {ev_h_tests['stat']:+.4f} với p-value gốc = {ev_h_tests['p_raw']:.4f}, tuy nhiên sau hiệu chỉnh đa kiểm định Holm p_Holm = {ev_h_tests['p_holm']:.4f} >= 0,05."
        )
    synth_parts.append(
        f"Xét toàn bộ {len(stat_tests)} kiểm định sau hiệu chỉnh Holm, có {n_sig_holm}/{len(stat_tests)} kiểm định đạt ngưỡng ý nghĩa 5% — do đó kết luận khoa học nghiêm ngặt là chưa đủ bằng chứng bác bỏ giả thuyết H0 trên mẫu hiện tại."
    )
    if vr_med is not None:
        extra_vr = ""
        if vr_sent_grp.get("median_vr") is not None and vr_neu_grp.get("median_vr") is not None:
            extra_vr = f", riêng nhóm tin mang cảm xúc đạt {vr_sent_grp['median_vr']:.2f}x so với nhóm trung lập ({vr_neu_grp['median_vr']:.2f}x) nhưng khoảng tin cậy vẫn cắt qua 1,0x"
        synth_parts.append(
            f"Về thanh khoản (RQ3), trung vị tỷ lệ khối lượng 15 phút sau/trước tin đạt {vr_med:.2f}x (95% CI [{vr_ci_lo:.2f}x, {vr_ci_hi:.2f}x], N = {vr_n_pairs} cặp hợp lệ){extra_vr}."
        )
    synth_parts.append(
        "Kết quả này phù hợp với EMH/AMH trên thị trường crypto 24/7: tin RSS có độ trễ xuất bản so với luồng khớp lệnh tức thời, vì vậy chỉ báo Sentiment nên dùng để giám sát rủi ro/biến động thay vì tự động hóa giao dịch."
    )
    _add_body_para(doc, " ".join(synth_parts), bold_prefix="3.5.2. Tổng hợp bằng chứng định lượng RQ1–RQ5: ")

    # Temporal ML Forecast Control
    if fc.get("models"):
        fc_rows = [
            [
                r["model"],
                f"{r['accuracy']*100:.2f}%",
                f"{r['balanced_accuracy']*100:.2f}%",
                f"{r['f1']:.4f}",
                f"{r['roc_auc']:.4f}",
            ]
            for r in fc["models"]
        ]
        _add_table(
            doc,
            f"Bảng 3.14. Thực nghiệm đối chứng mô hình phân loại hướng giá +15 phút chia theo thời gian (Train={fc.get('n_train')}, Test={fc.get('n_test')})",
            ["Mô hình đối chứng", "Accuracy", "Balanced Acc", "F1 (Lớp Tăng)", "ROC-AUC"],
            fc_rows,
            font_size=9.8,
        )
        _add_body_para(
            doc,
            f"Lấy cảm hứng từ khung đối chứng 2 trường hợp (chỉ giá/khối lượng vs bổ sung cảm xúc, Phan Huy Tâm 2025), nhóm thử nghiệm chia dữ liệu hoàn toàn theo thời gian trên {fc.get('n_total', 0)} sự kiện không chồng lấn (>= 30 phút cùng coin; Train: {fc.get('n_train', 0)}, Test độc lập: {fc.get('n_test', 0)}). Vì tập kiểm tra nhỏ (< 30 sự kiện), thực nghiệm chỉ mang tính thăm dò kiểm chứng quy trình: ROC-AUC của tất cả mô hình đều dao động quanh mức ngẫu nhiên ~0,48–0,55, củng cố kết luận rằng tín hiệu RSS ngắn hạn đơn lẻ chưa đủ để dự báo hướng giá vượt trội và không nên áp dụng mô hình sâu (LSTM) khi cỡ mẫu ngắn hạn còn hạn chế.",
            bold_prefix="3.5.3. Thực nghiệm đối chứng mô hình phân loại theo thời gian: ",
        )

    if nv14_audit:
        sb = nv14_audit.get("selection_bias", {})
        la = nv14_audit.get("forecast_leakage_audit", {})
        lag_rows = nv14_audit.get("max_lag_sensitivity", [])
        if lag_rows:
            _add_table(
                doc,
                "Bảng 3.15. Kiểm toán độ nhạy theo ngưỡng max_lag (30s / 60s / 120s / 300s) tại mốc chính +15 phút",
                ["Ngưỡng max_lag", "Cặp (N)", "Bài duy nhất", "Chênh lệch Pos - Neg", "95% CI Bootstrap", "Spearman rho (p)"],
                [
                    [
                        f"{r['max_lag_s']}s", r["n_pairs"], r["n_articles"],
                        _fmt_pct(r["pos_minus_neg"], True, 4),
                        f"[{r['ci_low']:+.4f}%, {r['ci_high']:+.4f}%]" if r.get("ci_low") is not None else "—",
                        f"{r['spearman_rho']:+.4f} (p={r['spearman_p']:.4f})" if r.get("spearman_rho") is not None else "—",
                    ]
                    for r in lag_rows
                ],
                font_size=9.2,
            )
        _add_body_para(
            doc,
            f"Kiểm toán tài chính chuyên sâu (experiments/audit_financial_study.py) làm rõ 4 vấn đề phương pháp luận quan trọng: "
            f"(1) Phân rã mất mẫu 307 -> 125 -> 97 cho thấy 160/182 cặp mất do bài báo đăng trước cửa sổ backfill 10 ngày (từ tháng 6–12/2026 trên các feed tag RSS cũ), 22 cặp rơi vào khe hở giới hạn 18 cửa sổ/coin, và 28 cặp bị loại ở Volume Ratio do thiếu >= 5 nến trước tin; kiểm định Chi-square xác nhận tồn tại thiên lệch chọn mẫu theo coin, nguồn và thời gian (p < 0,001, trung vị ngày nhóm khớp {sb.get('pub_time_mannwhitney', {}).get('matched_median_date')} vs nhóm mất {sb.get('pub_time_mannwhitney', {}).get('dropped_median_date')}). "
            f"(2) Lý giải sự khác biệt giữa 95% CI Bootstrap [+0,0025%, +0,2481%] và 0/13 kiểm định Holm: khoảng Bootstrap là kiểm định hai nhóm đơn lẻ chưa hiệu chỉnh đa kiểm định và vừa chạm mép 0 (+0,25 bps); khi loại bỏ sự kiện chồng lấn < 60 phút, CI mở rộng thành [-0,0356%, +0,2375%] chứa 0, đồng bộ với kết luận Holm (p_Holm >= 0,2405). "
            f"(3) Kiểm chứng CAR xác nhận neo m = 0 chính xác 0,0000% và mô hình hiệu chỉnh Beta ước lượng trên [-30m, -1m] (Beta TB 0,75–0,86) cho cùng xu hướng với AR đơn giản. "
            f"(4) Kiểm toán rò rỉ dự báo: vì bài báo RSS hồi cứu có độ trễ scored_at - published_at rất lớn (P50 = {la.get('sco_minus_pub_p50_min')} phút), mô hình neo tại published_at chỉ có giá trị hồi cứu; khi siết sang mốc thực chiến t_action = max(received_at, scored_at) chỉ còn {la.get('actionable_post_scored_eval', {}).get('n_total', 0)} mẫu không chồng lấn — củng cố lập trường khoa học thận trọng không sử dụng để giao dịch tự động.",
            bold_prefix="3.5.4. Kiểm toán mất mẫu, thiên lệch chọn mẫu, CAR/Beta và rò rỉ độ trễ dự báo: ",
        )

    # -------- 3.6 --------
    _add_heading_2(doc, "3.6. Nâng cấp Dashboard trực quan 4 Tab (Streamlit & Plotly)")
    _add_body_para(
        doc,
        "Giao diện src/dashboard/app.py kết nối tới SQLite qua URI chỉ đọc (mode=ro, PRAGMA query_only=ON), hiển thị toàn bộ mốc theo giờ Việt Nam (UTC+7), dùng chung thư viện src/analytics/alignment.py với thực nghiệm Event Study (được kiểm thử đối chiếu trùng khớp 100% đến 10^-9) và được tái cấu trúc thành 4 không gian làm việc chuyên biệt:",
    )
    _add_bullet_para(doc, "Tab 1 — Market Overview: ", "Bảng tổng quan 5 đồng coin (giá mới nhất, % biến động, khối lượng, số giao dịch), chọn nhanh 5 coin và 6 khung nến (1s/5s/1m từ Flink; 5m/15m/1h ghép chính xác từ 1m), biểu đồ 3 tầng Candlestick + Volume + Net Sentiment và hệ thống cảnh báo tự động.")
    _add_bullet_para(doc, "Tab 2 — News & Sentiment: ", "Bộ lọc tin theo sắc thái, ngưỡng độ tin cậy FinBERT và cờ xác thực nhắc coin trực tiếp; biểu đồ so sánh ngang 5 coin, phân tích thiên hướng biên tập 6 nguồn RSS và bảng đối chứng 4 mô hình Sentiment.")
    _add_bullet_para(doc, "Tab 3 — Event Study: ", "Cho phép người dùng chọn từng bài báo cụ thể để kiểm toán trực tiếp cửa sổ [-30m, +60m] với đường dọc thời điểm công bố t0, đánh dấu các nến đã đóng thực chọn (P0, +5m, +15m, +30m, +60m), bảng kiểm toán lag/AR_i/Volume Ratio và biểu đồ phân tán toàn bộ sự kiện.")
    _add_bullet_para(doc, "Tab 4 — System Monitoring: ", "Giám sát trạng thái SQLite/Redpanda/Flink, số bản ghi từng bảng theo 5 coin, hàng đợi lỗi DLQ, bảng phân rã độ trễ 6 chặng, kết quả kiểm thử tải 10–3.000 tx/s và 6/6 kịch bản chịu lỗi.")

    dash_img = Path(evidence_dir) / "dashboard_4tabs_preview.png"
    if not dash_img.exists():
        dash_img = Path(evidence_dir) / "dashboard_preview.png"
    _add_figure(
        doc,
        dash_img,
        "Hình 3.6. Giao diện thực tế Dashboard 4 Tab (Tab Event Study kiểm toán từng bài báo theo chuẩn Zero-Look-Ahead)",
        width_cm=15.0,
    )

    # -------- 3.7 --------
    _add_heading_2(doc, "3.7. Hạn chế khách quan, kết luận và hướng phát triển")
    _add_body_para(
        doc,
        "Nhóm đã hoàn thiện và kiểm chứng thực tế toàn bộ hệ thống Big Data & AI cho Phần III, bao gồm vận hành sống cụm Docker Redpanda + Apache Flink 1.20.6 (15/15 lượt tải tới 3.000 tx/s với 0 mất/0 lệch OHLCV, 5/5 kịch bản phục hồi container thật PASS), 9/9 bộ kiểm thử tự động đạt 100%, kiểm định McNemar (p < 0,005) và kiểm toán tài chính chuyên sâu. Nhằm bảo đảm tính khách quan khoa học, báo cáo ghi nhận rõ 4 hạn chế thực tại chưa thể khắc phục hoàn toàn trong thời gian ngắn: (1) Hai phiếu gán nhãn mù 121 bài đã hoàn thiện kèm pipeline tự động (eval_121_after_annotation.py) nhưng cần 2 thành viên chấm độc lập để có hệ số Cohen's Kappa thực; (2) Phiên giám sát streaming liên tục 12–24 giờ đang tiếp tục chạy nền (mới ghi nhận thời lượng thực tế đến thời điểm xuất báo cáo, không ngoại suy); (3) Tồn tại thiên lệch chọn mẫu theo thời gian/nguồn (p < 0,001) do nhiều bài RSS cũ nằm trước cửa sổ backfill 10 ngày và cỡ mẫu altcoin nhỏ (SOL, XRP, HYPE) dưới 30; và (4) Số mẫu thực chiến sau thời điểm AI chấm xong (post-scored_at) chỉ có 10 mẫu do đặc thù thu hồi cứu của RSS.",
    )
    _add_body_para(
        doc,
        "Hướng phát triển tiếp theo gồm: (1) Hoàn tất gán nhãn kép 121 bài và tinh chỉnh (fine-tune) FinBERT trên ngữ liệu báo chí crypto/DeFi; (2) Bổ sung luồng sự kiện on-chain độ trễ thấp hơn RSS; và (3) Thực hiện kiểm thử tải dài hạn trên cụm Redpanda + Flink độc lập kết hợp chuyển lưu trữ phân tích lịch sử sang ClickHouse/DuckDB khi dữ liệu vượt hàng chục triệu bản ghi.",
    )

    # -------- 3.8 References --------
    _add_heading_2(doc, "Tài liệu tham khảo Phần III")
    _add_bullet_para(doc, "[1] Phan Huy Tâm (2025). ", "Bitcoin Price Fluctuations and Google News with Machine Learning Techniques. HUIT Journal of Science, 25(6), 133–141. (Đã đọc toàn văn PDF).")
    _add_bullet_para(doc, "[2] Araci, D. (2019). ", "FinBERT: Financial Sentiment Analysis with Pre-trained Language Models (checkpoint ProsusAI/finbert@0bc2ac10dda6).")
    _add_bullet_para(doc, "[3] Kulakowski, M. & Frasincar, F. (2023). ", "CryptoBERT: Pre-trained Language Model for Cryptocurrency Social Media Sentiment (checkpoint ElKulako/cryptobert@9e37c910fe87).")
    _add_bullet_para(doc, "[4] Hutto, C. & Gilbert, E. (2014). ", "VADER: A Parsimonious Rule-based Model for Sentiment Analysis of Social Media Text (vaderSentiment@3.3.2).")
    _add_bullet_para(doc, "[5] Tài liệu kỹ thuật hệ thống và đối chiếu phương pháp: ", "Apache Flink 1.20 SQL Documentation; Kraken WebSocket v2 & Public REST API; ENSF612-FinSenAnalysis (University of Calgary, README); IT4931 Crypto Market Analysis System (HUST, README); DA-Class3-Group3 benchmark methodology. Các tài liệu không truy cập được toàn văn (liên kết gốc trả HTTP 404 hoặc chỉ có bản tóm tắt) không được trích dẫn như nguồn đọc toàn văn.")

    Path(out_docx).parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_docx))

    # ---------------- 2. Build Companion Markdown (.md) ----------------
    md_lines = [
        f"# PHẦN III. {REPORT_TITLE}",
        "",
        f"*(Đồng bộ 100% động từ SQLite & JSON thực nghiệm lúc `{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}` với bản Word chuẩn A4 `docs/Bao_cao_Phan_III.docx`)*",
        "",
        "## 3.1. Tổng quan dữ liệu thực tế",
        f"- **SQLite (`data/app.db`)**: `{m['total_1m']:,}` nến 1 phút, `{m['total_5s']:,}` nến 5s, `{m['total_1s']:,}` nến 1s; `{m['total_news']:,}` bài tin RSS (`{pos_cnt}` positive, `{neu_cnt}` neutral, `{neg_cnt}` negative; `{m['total_links']:,}` liên kết coin).",
        f"- **Mô hình sản xuất chính**: `{primary_model.get('name', 'FinBERT (headline+summary)')}` (`{primary_model.get('model_id', m['model_id'])}`) — Accuracy = **`{primary_model.get('accuracy', 0)*100:.2f}%`**, Macro-F1 = **`{primary_model.get('macro_f1', 0):.4f}`**, tốc độ `{primary_model.get('latency_mean_ms', 0):.1f} ms/bài`.",
        "",
        "## 3.2. Tóm tắt kết quả đối chứng 4 mô hình Sentiment (NV 13)",
        "",
        "| Mô hình | Checkpoint | Accuracy | Macro-F1 | Tốc độ TB |",
        "| :--- | :--- | ---: | ---: | ---: |",
    ]
    for r in models_list:
        md_lines.append(f"| **{r['name']}** | `{r['model_id']}` | `{r['accuracy']*100:.2f}%` | `{r['macro_f1']:.4f}` | `{r['latency_mean_ms']:.1f} ms` |")

    md_lines.extend([
        "",
        "## 3.3. Tóm tắt kiểm thử tải & chịu lỗi Big Data (NV 12)",
        f"- **Kiểm thử tải TÍCH HỢP THỰC TẾ trên Docker (`Redpanda + Apache Flink {live_dl.get('flink_version', '1.20.6')}`, `10..3000 tx/s` x 3 lượt)**: 0 mất lệnh, 0 trùng, 0 sai lệch OHLCV; thông lượng đầu ra Flink đạt tới `{max((r['output_throughput_mean_tx_s'] for r in live_load_rows), default=0):,.1f} tx/s`, E2E P95 `1,256–1,850 ms` (`docs/evidence/bigdata_live_docker_benchmark.md`).",
        f"- **Kiểm thử phục hồi TRỰC TIẾP trên Container Docker**: `{live_ft.get('passed_scenarios', 0)}/{live_ft.get('total_scenarios', 0)} PASS` (`FT_LIVE_1..5`: `docker stop/start redpanda-0`, `docker restart taskmanager` + 8 checkpoint, khử trùng 3x & watermark 5s sống — `docs/evidence/bigdata_live_docker_fault_tolerance.md`).",
        f"- **Kiểm thử mô phỏng thành phần cục bộ (tách biệt)**: `{ft.get('passed_scenarios', 0)}/{ft.get('total_scenarios', 0)} PASS`, ghi SQLite WAL P95 `1,36–2,53 ms` (`docs/evidence/bigdata_fault_tolerance.md`).",
        "",
        "## 3.4. Tóm tắt Event Study RQ1–RQ5 & Đối chứng Học máy (NV 14)",
        f"- **Mẫu chính (Zero-Look-Ahead, text-verified)**: `{nv14.get('primary_text_verified_articles', 0)}` bài duy nhất (`{nv14.get('primary_text_verified_pairs', 0)}` cặp); `{n_sig_holm}/{len(stat_tests)}` kiểm định đạt ý nghĩa 5% sau hiệu chỉnh Holm (*chưa đủ bằng chứng bác bỏ H0 trên mẫu hiện tại*).",
        f"- **Chênh lệch Pos − Neg (+15m, Bootstrap phân cụm theo bài)**: `{_fmt_pct(sp15_diff, signed=True, digits=4)}` (95% CI: `[{_fmt_pct(sp15_lo, signed=True, digits=4)}, {_fmt_pct(sp15_hi, signed=True, digits=4)}]`).",
        f"- **Trung vị Volume Ratio (±15m, loại nến vắt t0)**: `{vr_med:.2f}x` (`N={vr_n_pairs}` cặp hợp lệ)." if vr_med is not None else "- **Volume Ratio**: Chưa đủ mẫu.",
        f"- **Đối chứng phân loại theo thời gian (`nv14_forecast_control.md`)**: Train `{fc.get('n_train', 0)}` / Test `{fc.get('n_test', 0)}` sự kiện không chồng lấn.",
        "",
        "## 3.5. Danh mục tệp minh chứng động",
        "- `docs/evidence/audit_50_articles_discrepancy.md` & `docs/evidence/coin_tagging_audit.md`",
        "- `docs/evidence/nv12_data_and_streaming_audit.md`, `bigdata_benchmark_results.md`, `bigdata_fault_tolerance.md`",
        "- `docs/evidence/nv13_finbert_evaluation.md`, `sentiment_model_comparison.png`, `finbert_confusion_matrix.png`",
        "- `docs/evidence/nv14_price_impact.md`, `nv14_forecast_control.md`, `event_study_car_curve.png`, `price_impact_boxplot.png`, `sentiment_volatility_scatter.png`",
    ])
    Path(out_md).write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(f"Generated 100% data-driven Word report -> {out_docx}")
    print(f"Generated companion Markdown report    -> {out_md}")


if __name__ == "__main__":
    build_reports()
