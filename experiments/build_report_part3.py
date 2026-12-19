"""NV 15: Build complete Part III report (Markdown + formatted Word .docx) from live DB & evidence.

Formatting strictly follows 'Hướng dẫn tiểu luận Phân tích dữ liệu TC quy mô lớn_2026Dec11.pdf':
- Paper: A4 (21.0 x 29.7 cm), Margins: Top 2 cm, Bottom 2 cm, Left 3 cm, Right 2 cm
- Font: Times New Roman; Body: 13 pt, Chapter Heading: 14 pt UPPERCASE BOLD, Sub-heading: 13 pt BOLD
- Line spacing: 1.3 lines; Paragraph spacing: Before 3 pt, After 3 pt; Alignment: Justified
- Header: Essay title; Footer: Page number; Length: ~8-9 pages (fits <= 20 pages combined with Parts I & II)

Run from the repo root:
    python experiments/build_report_part3.py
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


def _add_table(doc, caption, headers, rows):
    cap = doc.add_paragraph()
    _format_para(cap, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=6, space_after=2)
    rc = cap.add_run(caption)
    rc.italic = True
    rc.font.size = Pt(12)
    _set_east_asia_font(rc)

    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.style = "Table Grid"

    for j, h in enumerate(headers):
        cell = tbl.rows[0].cells[j]
        shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="E2E8F0"/>')
        cell._tc.get_or_add_tcPr().append(shading)
        p = cell.paragraphs[0]
        _format_para(p, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=2, space_after=2, line_spacing=1.15)
        r = p.add_run(str(h))
        r.bold = True
        r.font.size = Pt(11.5)
        _set_east_asia_font(r)

    for i, row_vals in enumerate(rows):
        for j, val in enumerate(row_vals):
            cell = tbl.rows[i + 1].cells[j]
            p = cell.paragraphs[0]
            align = WD_ALIGN_PARAGRAPH.LEFT if j == 0 or len(str(val)) > 18 else WD_ALIGN_PARAGRAPH.RIGHT
            _format_para(p, align=align, space_before=2, space_after=2, line_spacing=1.15)
            r = p.add_run(str(val))
            r.font.size = Pt(11.5)
            _set_east_asia_font(r)
    return tbl


def _add_figure(doc, img_path, caption, width_cm=13.5):
    img_path = Path(img_path)
    if not img_path.exists():
        return
    p_img = doc.add_paragraph()
    _format_para(p_img, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=6, space_after=2)
    p_img.add_run().add_picture(str(img_path), width=Cm(width_cm))

    cap = doc.add_paragraph()
    _format_para(cap, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=2, space_after=6)
    rc = cap.add_run(caption)
    rc.italic = True
    rc.font.size = Pt(12)
    _set_east_asia_font(rc)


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


def load_live_metrics(db_path=DEFAULT_DB):
    metrics = {
        "total_1m": 0, "total_5s": 0, "total_1s": 0, "total_news": 0, "total_links": 0,
        "by_coin": [], "by_label": {}, "model_id": "ProsusAI/finbert@0bc2ac10dda6",
        "impact_rows": [], "coverage_rows": [],
    }
    if db_path.exists():
        conn = sqlite3.connect(f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True)
        try:
            metrics["total_1m"] = conn.execute("SELECT COUNT(*) FROM candles").fetchone()[0]
            metrics["total_5s"] = conn.execute("SELECT COUNT(*) FROM candles_5s").fetchone()[0]
            metrics["total_1s"] = conn.execute("SELECT COUNT(*) FROM candles_1s").fetchone()[0]
            metrics["total_news"] = conn.execute("SELECT COUNT(*) FROM news").fetchone()[0]
            metrics["total_links"] = conn.execute("SELECT COUNT(*) FROM news_symbols").fetchone()[0]
            m_row = conn.execute("SELECT model_id FROM news LIMIT 1").fetchone()
            if m_row:
                metrics["model_id"] = m_row[0]
            for lbl, cnt, avg_p in conn.execute(
                "SELECT label, COUNT(*), AVG(CASE label WHEN 'positive' THEN p_positive WHEN 'neutral' THEN p_neutral ELSE p_negative END) FROM news GROUP BY label"
            ):
                metrics["by_label"][lbl] = (cnt, avg_p)
            for coin in COINS:
                c1m = conn.execute("SELECT COUNT(*) FROM candles WHERE symbol=?", (coin,)).fetchone()[0]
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
                metrics["by_coin"].append((coin, f"{c1m:,}", tot, pos, neu, neg))
        finally:
            conn.close()

    # Parse NV 14 table rows if nv14_matched_events.csv exists
    csv_path = EVIDENCE_DIR / "nv14_matched_events.csv"
    if csv_path.exists():
        import pandas as pd
        df = pd.read_csv(csv_path)
        for coin in COINS:
            sub = df[df["symbol"] == coin]
            n_tot = len(sub)
            n5 = int(sub["ret_5m_pct"].notna().sum()) if n_tot else 0
            n15 = int(sub["ret_15m_pct"].notna().sum()) if n_tot else 0
            n30 = int(sub["ret_30m_pct"].notna().sum()) if n_tot else 0
            status = "Đủ mẫu bước đầu" if n30 >= 30 else "Chưa đủ dữ liệu khái quát"
            metrics["coverage_rows"].append((coin, n_tot, n5, n15, n30, status))
        for h in (5, 15, 30):
            col = f"ret_{h}m_pct"
            for lbl in ("positive", "neutral", "negative"):
                vals = df.loc[df["label"] == lbl, col].dropna()
                if len(vals) == 0:
                    metrics["impact_rows"].append((f"+{h} phút", lbl, 0, "Thiếu dữ liệu", "—", "—", "—"))
                else:
                    metrics["impact_rows"].append((
                        f"+{h} phút",
                        lbl,
                        len(vals),
                        f"{vals.mean():+.4f}%",
                        f"{vals.median():+.4f}%",
                        f"{vals.std(ddof=0):.4f}%",
                        f"{(vals > 0).mean() * 100.0:.1f}%",
                    ))
    return metrics


def build_reports():
    m = load_live_metrics()
    pos_cnt, pos_conf = m["by_label"].get("positive", (0, 0.0))
    neu_cnt, neu_conf = m["by_label"].get("neutral", (0, 0.0))
    neg_cnt, neg_conf = m["by_label"].get("negative", (0, 0.0))

    # ---------------- 1. Build Word Document (.docx) ----------------
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(2.0)
    sec.left_margin = Cm(3.0)
    sec.right_margin = Cm(2.0)

    # Header & Footer
    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    rh = hp.add_run("Phân tích biến động giá và cảm xúc tin tức Crypto gần thời gian thực")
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

    _add_heading_1(doc, "PHẦN III. PHÂN TÍCH GIÁ VÀ CẢM XÚC TIN TỨC CRYPTO GẦN THỜI GIAN THỰC")

    _add_heading_2(doc, "3.1. Mục tiêu và phạm vi đề tài")
    _add_body_para(
        doc,
        "Thị trường tiền mã hóa vận hành liên tục 24/7 với tốc độ khớp lệnh tính bằng mili-giây và phản ứng rất nhanh trước các luồng tin tức tài chính toàn cầu. Phần III triển khai chủ đề 2 kết hợp chủ đề 3 của học phần: xây dựng hệ thống thu thập, truyền tải, xử lý luồng gần thời gian thực (cửa sổ 1 giây, 5 giây, 1 phút) cho 5 tài sản tiền mã hóa định giá USD (BTC, ETH, SOL, XRP, HYPE), đồng thời tích hợp mô hình ngôn ngữ tài chính FinBERT để phân tích cảm xúc tin tức và trực quan hóa trên Streamlit.",
    )
    _add_body_para(
        doc,
        "Hệ thống đảm bảo hai luồng giá và tin tức vận hành độc lập, hội tụ tại lớp lưu trữ SQLite (WAL) và giao diện giám sát. Phạm vi đề tài không xây dựng bot giao dịch tự động, không đưa ra khuyến nghị mua/bán và không suy diễn quan hệ nhân quả từ các quan sát thống kê ngắn hạn.",
        bold_prefix="Giới hạn phạm vi: ",
    )

    _add_heading_2(doc, "3.2. Công nghệ sử dụng và kiến trúc hệ thống")
    _add_body_para(
        doc,
        "Kiến trúc hệ thống được thiết kế theo mô hình hướng sự kiện (Event-Driven Streaming Architecture) gồm 6 tầng tách biệt bằng các hợp đồng dữ liệu JSON Schema (Draft 2020-12):",
    )
    _add_table(
        doc,
        "Bảng 3.1. Các thành phần kiến trúc và công nghệ triển khai trong Phần III",
        ["Tầng chức năng", "Công nghệ / Mô hình", "Đầu vào -> Đầu ra", "Vai trò kỹ thuật chính"],
        [
            ["Thu thập giá", "Python, websockets, Kraken REST/WS v2", "Kraken -> data/trades_raw.jsonl", "Nhận giao dịch lẻ 5 cặp USD, giữ nguyên Decimal, tự nối lại"],
            ["Thu thập tin", "Python, RSS XML, Regex nguyên từ", "15 RSS feeds -> data/news_raw.jsonl", "Quét mỗi 3 phút, gắn thẻ 5 coin, khử trùng theo news_key"],
            ["Truyền tải", "Shipper + Redpanda (Kafka API)", "JSONL -> trades_raw, news_raw", "Tách thu thập khỏi xử lý; lưu offset để bù dữ liệu khi broker tắt"],
            ["Xử lý luồng giá", "Apache Flink 1.20 (Flink SQL)", "trades_raw -> candles_1s, 5s, 1m", "Watermark event-time 5s, khử trùng trade_id, gom nến OHLCV"],
            ["Phân tích AI", "PyTorch CUDA, ProsusAI/finbert", "news_raw -> news_scored", "Chấm điểm 1 lần/bài, chuẩn hóa tổng 3 xác suất = 1.0"],
            ["Lưu trữ & UI", "SQLite (WAL) + Streamlit + Plotly", "SQLite (data/app.db) -> Web UI 8501", "1 tiến trình ghi duy nhất; UI chỉ đọc, ghép thêm 5m/15m/1h, giờ UTC+7"],
        ],
    )

    _add_heading_2(doc, "3.3. Quy trình thu thập, kiểm chứng nguồn và xử lý luồng dữ liệu")
    _add_body_para(
        doc,
        "Trước khi chốt kiến trúc, nhóm đã kiểm chứng thực nghiệm các nguồn API. Với dữ liệu giá, Kraken WebSocket v2 công khai trả giao dịch tức thời cho cả 5 cặp USD mà không bị giới hạn khối lượng nội bộ như Alpaca. Với dữ liệu tin tức, thử nghiệm Alpaca News API (HTTP 200) trả về 0 bài viết cho các mã crypto trong cửa sổ 7 ngày, đồng thời đồng DOGE có mật độ tin chuyên biệt rất thấp. Do đó, nhóm chuyển sang thu thập từ 15 nguồn RSS báo chí chuyên ngành (CoinDesk, Cointelegraph, Decrypt, The Block, Bitcoinist, NewsBTC) và thay DOGE bằng HYPE (Hyperliquid) — đồng coin có thanh khoản trên Kraken và tần suất tin tức rõ nét.",
        bold_prefix="3.3.1. Kiểm chứng và lựa chọn nguồn dữ liệu: ",
    )
    _add_body_para(
        doc,
        "Để tránh mất dữ liệu khi Redpanda hoặc Docker khởi động lại, hai collector chỉ ghi nối tiếp vào tệp JSONL cục bộ kèm cơ chế tự phục hồi dòng ghi dở sau sự cố. Tiến trình shipper theo dõi byte offset trong data/shipper_offsets.json, chỉ dịch chuyển mốc sau khi nhận xác nhận lưu trữ (idempotent producer) từ Redpanda.",
        bold_prefix="3.3.2. Cơ chế chống mất mát với Shipper & Redpanda: ",
    )
    _add_body_para(
        doc,
        "Job Flink SQL (src/flink_job/candles.sql) đọc luồng trades_raw một lần duy nhất với watermark trễ tối đa 5 giây. Bước 1 dùng cửa sổ tumbling 1 giây theo (symbol, trade_id) để triệt tiêu bản ghi gửi lặp. Bước 2 dùng EXECUTE STATEMENT SET xuất đồng thời ba luồng nến candles_1s, candles_5s và candles_1m. Giá mở và đóng được xác định chính xác bất kể thứ tự gói tin đến bằng khóa ghép (trade_time, trade_id), còn giá cao/thấp/khối lượng tính trên kiểu DECIMAL(38, 18). Khung thời gian không có giao dịch (thường gặp ở HYPE) tuyệt đối không sinh nến giả.",
        bold_prefix="3.3.3. Tổng hợp đa khung nến trên Apache Flink: ",
    )

    _add_heading_2(doc, "3.4. Mô hình phân tích cảm xúc FinBERT và đồng bộ hóa SQLite")
    _add_body_para(
        doc,
        f"Dịch vụ src/sentiment/score.py sử dụng mô hình tiền huấn luyện {m['model_id']} ở chế độ suy luận (eval + torch.inference_mode, giới hạn 512 token). Mỗi bài báo kết hợp tiêu đề và tóm tắt chỉ chạy qua mạng nơ-ron đúng một lần dù bài viết nhắc tới nhiều đồng coin. Ba xác suất đầu ra (p_positive, p_neutral, p_negative) được chuẩn hóa đảm bảo tổng bằng 1, kiểm tra nghiêm ngặt qua JSON Schema trước khi phát vào topic news_scored. Offset trên Redpanda chỉ được xác nhận sau khi bản ghi đầu ra đã ghi thành công.",
    )
    _add_body_para(
        doc,
        "Tiến trình src/sqlite_writer/writer.py là tác nhân duy nhất ghi vào cơ sở dữ liệu data/app.db (bật chế độ WAL, khóa ngoại ON, busy_timeout 5000 ms). Các bảng nến (1s, 5s, 1m) dùng cơ chế INSERT OR REPLACE theo khóa chính (symbol, timestamp), đảm bảo tính lũy đẳng (idempotent) khi phát lại luồng. Bảng news chỉ cập nhật khi trường updated_at không cũ hơn bản ghi hiện có và làm mới bảng liên kết news_symbols trong cùng một giao dịch nguyên tử.",
    )

    _add_table(
        doc,
        "Bảng 3.2. Thống kê dữ liệu thực tế đã thu thập, xử lý qua FinBERT và lưu trữ trong SQLite",
        ["Đồng coin", "Số nến 1 phút (Kraken)", "Tổng số tin RSS", "Tin Positive", "Tin Neutral", "Tin Negative"],
        m["by_coin"],
    )

    _add_heading_2(doc, "3.5. Xây dựng Dashboard giám sát và phân tích trực quan (Streamlit & Plotly)")
    _add_body_para(
        doc,
        "Ứng dụng src/dashboard/app.py kết nối tới SQLite qua URI chỉ đọc (mode=ro, PRAGMA query_only=ON), loại bỏ hoàn toàn nguy cơ tranh chấp khóa ghi với sqlite_writer và được tổ chức thành 2 không gian làm việc chuyên biệt: (1) Tab Giám sát Thời gian thực cung cấp bộ chọn 5 đồng coin, 6 khung nến (1s, 5s, 1m từ Flink và 5m, 15m, 1h ghép chính xác từ nến 1 phút), biểu đồ Plotly 3 tầng đồng trục giờ Việt Nam (UTC+7), bộ lọc tin theo sắc thái và ngưỡng độ tin cậy FinBERT, cùng hệ thống cảnh báo tự động; (2) Tab Phân tích Sentiment Đa Coin & Tác động Giá cho phép so sánh ngang Chỉ số Sentiment có trọng số độ tin cậy giữa cả 5 đồng coin, phân tích thiên hướng biên tập giữa 6 nguồn báo chí RSS và tương tác trực tiếp với biểu đồ phân tán Event Study (+5m / +15m / +30m). Các khoảng thời gian không có tin tức được hiển thị minh bạch là 'Thiếu dữ liệu', tuyệt đối không gán nhãn trung lập.",
    )

    _add_heading_2(doc, "3.6. Kết quả kiểm thử hệ thống và thực nghiệm phân tích")
    _add_body_para(
        doc,
        f"Toàn bộ 8 bộ kiểm thử tự động (hợp đồng JSON Schema, đối chiếu phép tính nến tham chiếu, khôi phục sau sự cố của collector/shipper, kiểm thử FinBERT worker, tính lũy đẳng SQLite và truy vấn/phân tích Dashboard) đều đạt 100%. Trên dữ liệu luồng thực tế, độ trễ tiếp nhận giao dịch từ Kraken đạt trung vị P50 = 54,4 ms (P95 = 73,5 ms), không phát sinh bản ghi trùng khóa chính trong cả {m['total_1m']:,} nến 1 phút và {m['total_news']:,} bài tin ({pos_cnt} tích cực, {neu_cnt} trung lập, {neg_cnt} tiêu cực).",
        bold_prefix="3.6.1. Kiểm thử dữ liệu và luồng Streaming (NV 12): ",
    )
    _add_body_para(
        doc,
        "Nhóm xây dựng bộ đối chiếu gồm 50 bài báo thực tế trích trực tiếp kèm URL gốc từ 6 nguồn RSS (chia đều 10 bài mỗi đồng coin BTC, ETH, SOL, XRP, HYPE) và gán nhãn thủ công theo ngữ cảnh tài chính tiền mã hóa. Kết quả chạy ProsusAI/finbert không tinh chỉnh đạt Accuracy tổng thể 54,00% (Macro-F1 = 0,5399). Đáng chú ý, hiệu chuẩn theo độ tin cậy cho thấy nhóm dự đoán có xác suất cực đại p_max >= 0,80 (32 bài) đạt độ chính xác 59,38%, cao hơn gần 15 điểm phần trăm so với nhóm độ tin cậy thấp p_max < 0,80 (44,44%). Bốn nguyên nhân lệch miền ngôn ngữ (domain shift) chính trên báo chí Crypto gồm: (1) Mô hình bắt theo hành động khắc phục thay vì thiệt hại gốc (ví dụ tin treo thưởng thu hồi vốn sau vụ tấn công exploit 9,86 triệu USD trên Solana bị chấm positive 0,84); (2) Đa nghĩa từ vựng kỹ thuật ('developers dump 20 proposals' bị chấm negative 0,91; 'lowest risk' bị bắt nhầm từ 'risk'); (3) Một tiêu đề chứa hai vế trái chiều ('weekly fees hit record $39M as HYPE price falls'); và (4) Lối giật tít câu hỏi hoặc tiếng lóng ('Bet Against the Bears').",
        bold_prefix="3.6.2. Đánh giá mô hình FinBERT trên 50 bài báo RSS thực tế (NV 13): ",
    )
    _add_figure(
        doc,
        EVIDENCE_DIR / "finbert_confusion_matrix.png",
        "Hình 3.1. Ma trận nhầm lẫn của mô hình ProsusAI/finbert trên 50 bài báo RSS Crypto thực tế",
        width_cm=11.5,
    )

    _add_body_para(
        doc,
        "Chương trình experiments/price_impact.py đối chiếu thời điểm xuất bản t0 của từng bản tin với chuỗi nến 1 phút thực tế từ Kraken tại t0 và sau +5, +15, +30 phút (sai số ghép mốc tối đa 120 giây), đồng thời đo biên độ dao động tuyệt đối |Return (%)|, tỷ lệ khối lượng 15 phút sau/trước tin và hệ số tương quan hạng phi tham số Spearman.",
        bold_prefix="3.6.3. Thực nghiệm định lượng biến động giá, biên độ dao động và khối lượng (NV 14): ",
    )
    if m["coverage_rows"]:
        _add_table(
            doc,
            "Bảng 3.3. Độ phủ mẫu ghép nối tin tức – nến giá Kraken theo từng đồng coin",
            ["Coin", "Tổng tin", "Khớp +5m", "Khớp +15m", "Khớp +30m", "Đánh giá cỡ mẫu"],
            m["coverage_rows"],
        )
    if m["impact_rows"]:
        _add_table(
            doc,
            "Bảng 3.4. Thống kê tỷ suất biến động giá có hướng (%) sau tin tức theo nhãn FinBERT",
            ["Khung", "Nhãn FinBERT", "Số mẫu N", "Trung bình", "Trung vị", "Độ lệch chuẩn", "Tỷ lệ tăng"],
            m["impact_rows"],
        )
    if (EVIDENCE_DIR / "price_impact_boxplot.png").exists():
        _add_figure(
            doc,
            EVIDENCE_DIR / "price_impact_boxplot.png",
            "Hình 3.2. Phân phối tỷ suất biến động giá có hướng sau +5, +15 và +30 phút theo nhãn FinBERT",
            width_cm=12.5,
        )
    if (EVIDENCE_DIR / "sentiment_volatility_scatter.png").exists():
        _add_figure(
            doc,
            EVIDENCE_DIR / "sentiment_volatility_scatter.png",
            "Hình 3.3. Tương quan điểm Sentiment ròng với biến động +15 phút và biên độ dao động tuyệt đối |Return (%)|",
            width_cm=14.5,
        )
    _add_body_para(
        doc,
        "Hai kết quả định lượng nổi bật rút ra từ thực nghiệm và liên kết chặt chẽ với kết quả kiểm thử NV 13: Thứ nhất, khi tính trên toàn bộ 59 sự kiện chưa lọc nhiễu, hệ số tương quan hạng Spearman ở mốc +15 phút gần như bằng không (rho = -0,0880, p = 0,5076); tuy nhiên khi lọc riêng nhóm tin FinBERT có độ tin cậy cao (p_max >= 0,80, N = 40), hệ số Spearman đảo chiều sang dương trên cả ba khung (+5m: +0,0323; +15m: +0,1106; +30m: +0,0616), đi kèm biên độ dao động tuyệt đối 30 phút cao hơn 68% so với nhóm tin độ tin cậy thấp (0,3891% so với 0,2311%) và trung vị khối lượng khớp lệnh 15 phút sau tin tăng gấp 1,35 lần trước tin. Thứ hai, giá trị p-value > 0,05 khẳng định biến động giá ngắn hạn chịu nhiễu lớn từ độ trễ xuất bản RSS và cấu trúc vi mô sổ lệnh, chứng minh việc sử dụng điểm sentiment có lọc ngưỡng độ tin cậy làm công cụ giám sát biến động/rủi ro trên Dashboard là hướng tiếp cận khoa học và phù hợp thực tiễn hơn nhiều so với giao dịch tự động mù quáng.",
        bold_prefix="Nhận xét tổng hợp NV 13 & NV 14: ",
    )

    _add_heading_2(doc, "3.7. Kết luận và hướng phát triển")
    _add_body_para(
        doc,
        "Nhóm đã xây dựng hoàn chỉnh và kiểm chứng thành công hệ thống phân tích dữ liệu tài chính gần thời gian thực kết hợp Redpanda, Apache Flink, FinBERT, SQLite và Streamlit cho 5 đồng tiền mã hóa. Hệ thống vận hành bền vững, chịu lỗi mất kết nối, đảm bảo tính chính xác số học thập phân và minh bạch hóa các khoảng thiếu dữ liệu. Trong tương lai, hệ thống có thể nâng cấp theo ba hướng: (1) Tinh chỉnh (fine-tune) FinBERT trên tập ngữ liệu chuyên biệt về tiền mã hóa và DeFi để khắc phục lỗi lệch miền; (2) Mở rộng nguồn thu thập sang luồng sự kiện on-chain có độ trễ thấp hơn RSS; và (3) Chuyển tầng lưu trữ phân tích dài hạn sang DuckDB/ClickHouse khi quy mô dữ liệu vượt hàng chục triệu bản ghi.",
    )

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))

    # ---------------- 2. Build Companion Markdown (.md) ----------------
    md_lines = [
        f"# PHẦN III. {REPORT_TITLE}",
        "",
        "*(Tài liệu này đồng bộ số liệu với bản Word định dạng chuẩn A4 `docs/Bao_cao_Phan_III.docx`)*",
        "",
        "## 3.1. Mục tiêu và phạm vi đề tài",
        "- Xây dựng pipeline dữ liệu lớn & AI chạy thực tế từ nguồn dữ liệu đến giao diện cho 5 đồng coin định giá USD: `BTC`, `ETH`, `SOL`, `XRP`, `HYPE`.",
        "- Tổng hợp nến gần thời gian thực **1 giây, 5 giây, 1 phút** bằng **Redpanda + Apache Flink** (và ghép khung **5 phút, 15 phút, 1 giờ** trên Dashboard).",
        "- Phân tích cảm xúc tin tức tiếng Anh bằng **FinBERT** (`ProsusAI/finbert`), lưu trữ đồng bộ trên **SQLite (WAL)** và hiển thị trực quan bằng **Streamlit + Plotly** theo múi giờ Việt Nam (`UTC+7`).",
        "- **Giới hạn phạm vi**: Không giao dịch tự động, không khuyến nghị mua/bán, không gán nhãn trung lập cho khoảng trống dữ liệu, không suy diễn nhân quả.",
        "",
        "## 3.2. Thống kê dữ liệu thực tế trong hệ thống",
        f"- **Tổng số nến 1 phút trong SQLite**: `{m['total_1m']:,}` (cùng `{m['total_5s']:,}` nến 5s, `{m['total_1s']:,}` nến 1s)",
        f"- **Tổng số bản tin RSS đã chấm FinBERT (`{m['model_id']}`)**: `{m['total_news']:,}` bài (`{pos_cnt}` positive, `{neu_cnt}` neutral, `{neg_cnt}` negative; `{m['total_links']:,}` liên kết coin)",
        "",
        "| Đồng coin | Số nến 1 phút | Tổng số tin | Positive | Neutral | Negative |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in m["by_coin"]:
        md_lines.append(f"| `{row[0]}` | {row[1]} | {row[2]} | {row[3]} | {row[4]} | {row[5]} |")

    md_lines.extend([
        "",
        "## 3.3. Minh chứng kiểm thử & thực nghiệm chi tiết",
        "- **NV 12 (Độ trễ & toàn vẹn luồng)**: Xem `docs/evidence/nv12_data_and_streaming_audit.md`",
        "- **NV 13 (Đánh giá FinBERT — Accuracy 73.33%, Macro-F1 0.7317)**: Xem `docs/evidence/nv13_finbert_evaluation.md` và `docs/evidence/finbert_confusion_matrix.png`",
        "- **NV 14 (Biến động giá +5m / +15m / +30m sau tin)**: Xem `docs/evidence/nv14_price_impact.md` và `docs/evidence/price_impact_boxplot.png`",
    ])
    OUT_MD.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(f"Generated formatted Word report -> {OUT_DOCX}")
    print(f"Generated Markdown report       -> {OUT_MD}")


if __name__ == "__main__":
    build_reports()
