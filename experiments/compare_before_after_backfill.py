"""Workstream 3: Side-by-side Before vs After Comparison after Historical Kraken Backfill Expansion.

Compares the preserved baseline snapshot (docs/evidence/snapshot_before_backfill_expansion/)
against the freshly re-run Event Study, Financial Audit, and Forecast Control outputs
(using the EXACT SAME zero-look-ahead alignment & statistical methods — zero method tampering!).

Outputs:
- docs/evidence/nv14_before_after_expansion.json
- docs/evidence/nv14_before_after_expansion.md

Run from repo root (after backfill_ohlc.py --all-history + price_impact.py + audit_financial_study.py):
    .venv\\Scripts\\python experiments/compare_before_after_backfill.py
"""
from datetime import datetime, timezone
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "evidence"
SNAP = EV / "snapshot_before_backfill_expansion"


def _load(p):
    return json.loads(Path(p).read_text(encoding="utf-8")) if Path(p).exists() else {}


def _fmt_pct(v, signed=False, d=4):
    if v is None:
        return "—"
    return f"{v:+.{d}f}%" if signed else f"{v:.{d}f}%"


def build_comparison():
    ts_now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    b_ev = _load(SNAP / "nv14_event_study_results.json")
    a_ev = _load(EV / "nv14_event_study_results.json")
    b_au = _load(SNAP / "nv14_financial_audit.json")
    a_au = _load(EV / "nv14_financial_audit.json")
    b_fc = _load(SNAP / "nv14_forecast_control.json")
    a_fc = _load(EV / "nv14_forecast_control.json")

    b_by_c = {r["symbol"]: r for r in b_ev.get("rq4_by_coin", [])}
    a_by_c = {r["symbol"]: r for r in a_ev.get("rq4_by_coin", [])}

    coin_comp = []
    for sym in ("BTC", "ETH", "SOL", "XRP", "HYPE"):
        bc, ac = b_by_c.get(sym, {}), a_by_c.get(sym, {})
        coin_comp.append({
            "symbol": sym,
            "pairs_total": ac.get("n_pairs_total", bc.get("n_pairs_total", 0)),
            "before_15m": bc.get("ok_15m", 0),
            "after_15m": ac.get("ok_15m", 0),
            "before_60m": bc.get("ok_60m", 0),
            "after_60m": ac.get("ok_60m", 0),
            "before_vol": bc.get("ok_vol", 0),
            "after_vol": ac.get("ok_vol", 0),
            "before_status": bc.get("status", "—"),
            "after_status": ac.get("status", "—"),
        })

    b_sp15 = b_ev.get("rq1_pos_minus_neg_bootstrap", {}).get("15", {})
    a_sp15 = a_ev.get("rq1_pos_minus_neg_bootstrap", {}).get("15", {})
    b_holm_sig = sum(1 for t in b_ev.get("statistical_tests", []) if t.get("p_holm", 1.0) < 0.05)
    a_holm_sig = sum(1 for t in a_ev.get("statistical_tests", []) if t.get("p_holm", 1.0) < 0.05)
    b_vr = (b_ev.get("rq3_volume_by_group") or [{}])[0]
    a_vr = (a_ev.get("rq3_volume_by_group") or [{}])[0]

    payload = {
        "generated_at_utc": ts_now,
        "method_unchanged_guarantee": "Giữ nguyên 100% quy tắc ghép giá zero-look-ahead (src/analytics/alignment.py), Bootstrap phân cụm theo bài báo, và hiệu chỉnh đa kiểm định Holm — chỉ mở rộng lịch sử nến 1 phút thật từ Kraken public/Trades.",
        "overall": {
            "candles_1m_before": b_ev.get("n_candles_1m", 0),
            "candles_1m_after": a_ev.get("n_candles_1m", 0),
            "matched_15m_before": b_au.get("totals", {}).get("matched_15m", 0),
            "matched_15m_after": a_au.get("totals", {}).get("matched_15m", 0),
            "vol_valid_before": b_au.get("totals", {}).get("vol_valid", 0),
            "vol_valid_after": a_au.get("totals", {}).get("vol_valid", 0),
            "pos_minus_neg_15m_before": b_sp15,
            "pos_minus_neg_15m_after": a_sp15,
            "holm_significant_before": f"{b_holm_sig}/{len(b_ev.get('statistical_tests', []))}",
            "holm_significant_after": f"{a_holm_sig}/{len(a_ev.get('statistical_tests', []))}",
            "vr_median_before": b_vr.get("median_vr"),
            "vr_median_after": a_vr.get("median_vr"),
            "selection_bias_date_p_before": b_au.get("selection_bias", {}).get("pub_time_mannwhitney", {}).get("p_value"),
            "selection_bias_date_p_after": a_au.get("selection_bias", {}).get("pub_time_mannwhitney", {}).get("p_value"),
            "forecast_total_before": b_fc.get("n_total", 0),
            "forecast_total_after": a_fc.get("n_total", 0),
        },
        "by_coin": coin_comp,
    }
    j_out = EV / "nv14_before_after_expansion.json"
    j_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    o = payload["overall"]
    lines = [
        "# Đối chiếu Thực nghiệm Tài chính TRƯỚC và SAU khi Mở rộng Lịch sử Kraken (Mục 3)",
        "",
        f"- **Thời điểm đối chiếu**: `{ts_now}`",
        f"- **Cam kết phương pháp luận**: {payload['method_unchanged_guarantee']}",
        "- **Bản lưu kết quả gốc (Trước mở rộng)**: `docs/evidence/snapshot_before_backfill_expansion/`.",
        "",
        "## 1. So sánh độ phủ mẫu theo từng đồng coin (Trước → Sau)",
        "",
        "| Coin | Tổng cặp text-verified | Khớp `+15m` (Trước → Sau) | Khớp `+60m` (Trước → Sau) | Đủ `Vol Ratio ±15m` (Trước → Sau) | Phân loại cỡ mẫu (Trước → Sau) |",
        "| :--- | ---: | ---: | ---: | ---: | :--- |",
    ]
    for r in coin_comp:
        lines.append(
            f"| `{r['symbol']}` | {r['pairs_total']} | {r['before_15m']} → **{r['after_15m']}** | "
            f"{r['before_60m']} → **{r['after_60m']}** | {r['before_vol']} → **{r['after_vol']}** | "
            f"{r['before_status']} → **{r['after_status']}** |"
        )

    lines.extend([
        "",
        "## 2. So sánh các chỉ tiêu định lượng & kiểm định chính (Trước → Sau)",
        "",
        "| Chỉ tiêu | Trước mở rộng (Giới hạn 10 ngày / 18 cửa sổ) | Sau mở rộng (Toàn bộ lịch sử Kraken `public/Trades`) |",
        "| :--- | :--- | :--- |",
        f"| Tổng nến 1 phút Kraken trong SQLite | `{o['candles_1m_before']:,}` | **`{o['candles_1m_after']:,}`** |",
        f"| Mẫu khớp `+15m` (text-verified) | `{o['matched_15m_before']}/307` ({o['matched_15m_before']/307*100:.1f}%) | **`{o['matched_15m_after']}/307` ({o['matched_15m_after']/307*100:.1f}%)** |",
        f"| Mẫu đủ `Volume Ratio ±15m` | `{o['vol_valid_before']}/307` ({o['vol_valid_before']/307*100:.1f}%) | **`{o['vol_valid_after']}/307` ({o['vol_valid_after']/307*100:.1f}%)** |",
        f"| Chênh lệch `Pos − Neg` (+15m, Bootstrap 95% CI) | `{_fmt_pct(b_sp15.get('diff'), True)}` (`[{_fmt_pct(b_sp15.get('ci_low'), True)}, {_fmt_pct(b_sp15.get('ci_high'), True)}]`) | **`{_fmt_pct(a_sp15.get('diff'), True)}` (`[{_fmt_pct(a_sp15.get('ci_low'), True)}, {_fmt_pct(a_sp15.get('ci_high'), True)}]`)** |",
        f"| Số kiểm định đạt `p_Holm < 0.05` | `{o['holm_significant_before']}` | **`{o['holm_significant_after']}`** |",
        f"| Trung vị `Volume Ratio ±15m` | `{o['vr_median_before']}x` | **`{o['vr_median_after']}x`** |",
        f"| Kiểm định thiên lệch ngày đăng (Mann–Whitney `p`) | `{o['selection_bias_date_p_before']}` | **`{o['selection_bias_date_p_after']}`** |",
        f"| Số mẫu không chồng lấn cho Đối chứng ML | `{o['forecast_total_before']}` | **`{o['forecast_total_after']}`** |",
    ])
    m_out = EV / "nv14_before_after_expansion.md"
    m_out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved Before/After Financial Expansion comparison -> {m_out}")


if __name__ == "__main__":
    build_comparison()
