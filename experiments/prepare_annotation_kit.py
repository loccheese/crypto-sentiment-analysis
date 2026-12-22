"""Section 3: Prepare a blind dual-annotator package (100-150 real articles) + guidelines.

Strictly excludes ALL model predictions from the worksheets so two human annotators can label
independently for a genuine pre-reconciliation Cohen's Kappa calculation.

Run from repo root:
    .venv\\Scripts\\python experiments/prepare_annotation_kit.py
"""
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT_DIR = ROOT / "docs" / "annotation"
BENCH_50 = ROOT / "experiments" / "finbert_eval_benchmark.jsonl"

sys.path.insert(0, str(ROOT / "src" / "news_collector"))
import collect as news_collect

COINS = ["BTC", "ETH", "SOL", "XRP", "HYPE"]


def build_annotation_kit(per_coin_target=25, seed=2026):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    raw_path = DATA / "news_raw.jsonl"
    if not raw_path.exists():
        raise FileNotFoundError(f"{raw_path} not found")

    dev_urls = set()
    if BENCH_50.exists():
        for line in BENCH_50.read_text(encoding="utf-8").splitlines():
            if line.strip():
                dev_urls.add(json.loads(line)["url"].strip())

    # Deduplicate by news_key and restrict to text-verified articles NOT in the 50-article dev/audit set
    seen_keys = set()
    pool_by_coin = {c: [] for c in COINS}
    for line in raw_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        nk = rec.get("news_key", "")
        url = rec.get("url", "").strip()
        if not nk or nk in seen_keys or url in dev_urls:
            continue
        seen_keys.add(nk)
        txt = f"{rec.get('headline', '')} {rec.get('summary') or ''}"
        matched_coins = news_collect.tag_coins(txt, extra=())
        if not matched_coins:
            continue
        # Assign to primary coin (first matched in COINS order) so each article appears once cleanly
        primary_coin = matched_coins[0]
        if primary_coin in pool_by_coin:
            pool_by_coin[primary_coin].append({
                "news_key": nk,
                "primary_coin": primary_coin,
                "all_text_coins": ",".join(matched_coins),
                "source": rec.get("source", ""),
                "published_at": rec.get("published_at", ""),
                "headline": rec.get("headline", ""),
                "summary": (rec.get("summary") or "")[:350],
                "url": url,
            })

    rng = random.Random(seed)
    selected = []
    counts_by_coin = {}
    for coin in COINS:
        candidates = pool_by_coin[coin]
        rng.shuffle(candidates)
        take = candidates[:per_coin_target]
        counts_by_coin[coin] = len(take)
        selected.extend(take)

    # Sort deterministically and assign sequential item_id
    selected.sort(key=lambda r: (r["primary_coin"], r["published_at"]), reverse=True)
    fields = [
        "item_id", "news_key", "primary_coin", "all_text_coins", "source", "published_at",
        "headline", "summary", "url", "article_sentiment_label", "coin_impact_label", "notes",
    ]
    rows_out = []
    for idx, rec in enumerate(selected, start=1):
        rows_out.append({
            "item_id": idx,
            **rec,
            "article_sentiment_label": "",
            "coin_impact_label": "",
            "notes": "",
        })

    for annotator in ("A", "B"):
        csv_path = OUT_DIR / f"sheet_annotator_{annotator}.csv"
        with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows_out)

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    guide = [
        "# Hướng dẫn gán nhãn độc lập bộ dữ liệu đánh giá Sentiment (Mục 3)",
        "",
        f"- **Thời điểm trích mẫu**: `{ts}` (seed=`{seed}`, **tách hoàn toàn** khỏi 50 bài kiểm toán/chỉnh quy tắc `finbert_eval_benchmark.jsonl`).",
        f"- **Tổng số bài trích xuất**: **`{len(rows_out)}`** bài duy nhất có nhắc trực tiếp tên/ticker coin trong văn bản (`BTC`: {counts_by_coin['BTC']}, `ETH`: {counts_by_coin['ETH']}, `SOL`: {counts_by_coin['SOL']}, `XRP`: {counts_by_coin['XRP']}, `HYPE`: {counts_by_coin['HYPE']}).",
        "- **Nguyên tắc mù (Blind annotation)**: Hai phiếu `sheet_annotator_A.csv` và `sheet_annotator_B.csv` **không hiển thị** bất kỳ dự đoán nào của FinBERT, CryptoBERT hay VADER.",
        "",
        "## 1. Phân biệt rõ hai cột nhãn bắt buộc",
        "1. **`article_sentiment_label`** *(Cảm xúc tổng thể của bài báo)*: Đánh giá sắc thái chung của tiêu đề + tóm tắt (`positive`, `neutral`, `negative`).",
        "2. **`coin_impact_label`** *(Tác động kỳ vọng riêng lên `primary_coin`)*: Đánh giá tác động đối với riêng đồng coin trong cột `primary_coin` (`positive`, `neutral`, `negative`).",
        "   - *Ví dụ phân biệt*: Tiêu đề *'Ether reclaims No. 2 spot from USDT as Bitcoin slips below $45K'* có `coin_impact_label = positive` đối với `ETH`, nhưng `negative` đối với `BTC`.",
        "",
        "## 2. Quy ước 3 nhãn chuẩn",
        "- **`positive`**: Tin mang tín hiệu tích cực rõ rệt (dòng vốn ETF đổ vào, chấp thuận pháp lý, nâng cấp mạng lưới thành công, tăng trưởng doanh thu/TVL, hợp tác tổ chức lớn, phục hồi giá mạnh).",
        "- **`negative`**: Tin mang tín hiệu tiêu cực rõ rệt (bị tấn công exploit/hack, rút ròng ETF, kiện tụng/cấm đoán pháp lý, thanh lý đòn bẩy quy mô lớn, sập mạng, suy giảm thanh khoản/giá mạnh).",
        "- **`neutral`**: Tin tường thuật trung tính, tổng hợp tin trong ngày, thông báo bảo trì định kỳ, lịch mở khóa token theo thông lệ, phân tích hai chiều không nghiêng hẳn về hướng nào, hoặc chuyển ví on-chain chưa rõ mục đích bán/mua.",
        "",
        "## 3. Quy trình kiểm tra đồng thuận (Cohen's Kappa) & Hòa giải",
        "1. Hai thành viên điền độc lập vào `docs/annotation/sheet_annotator_A.csv` và `docs/annotation/sheet_annotator_B.csv`.",
        "2. Chạy lệnh kiểm tra tự động trước khi hòa giải:",
        "   ```powershell",
        "   .venv\\Scripts\\python experiments/import_annotations.py docs/annotation/sheet_annotator_A.csv docs/annotation/sheet_annotator_B.csv",
        "   ```",
        "3. Script tự kiểm tra ô trống/nhãn sai, tính **Cohen's Kappa thực tế** giữa 2 người gán trước hòa giải và xuất file `docs/annotation/disagreements_to_reconcile.csv` để hai thành viên thảo luận chốt nhãn cuối cùng.",
    ]
    (OUT_DIR / "annotation_guidelines.md").write_text("\n".join(guide) + "\n", encoding="utf-8")
    print(f"Prepared blind dual-annotation kit: {len(rows_out)} unique articles ({counts_by_coin}) -> {OUT_DIR}")
    return len(rows_out), counts_by_coin


if __name__ == "__main__":
    build_annotation_kit()
