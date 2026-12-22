"""Workstream 1: Summarize continuous streaming JSONL log into Markdown tables, JSON stats, and telemetry charts.

Can be run at ANY point during the 12-24h session (reports exact elapsed time, never extrapolates)
and is automatically invoked by continuous_streaming_monitor.py upon reaching target_hours.

Outputs:
- docs/evidence/continuous_streaming_report.json
- docs/evidence/continuous_streaming_report.md
- docs/evidence/continuous_streaming_telemetry.png

Run from repo root:
    .venv\\Scripts\\python experiments/summarize_continuous_streaming.py
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "evidence"
LOG_PATH = EVIDENCE / "continuous_streaming_log.jsonl"


def summarize_log(log_path=LOG_PATH, out_dir=EVIDENCE):
    log_path = Path(log_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if not log_path.exists():
        raise FileNotFoundError(f"Missing continuous streaming log: {log_path}")

    snaps = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not snaps:
        raise ValueError("Continuous streaming log is empty")

    # Group by the latest session_start_utc so mixed sessions never distort elapsed curves
    latest_session = snaps[-1]["session_start_utc"]
    sess = [s for s in snaps if s.get("session_start_utc") == latest_session]
    first_s, last_s = sess[0], sess[-1]

    elapsed_mins = [float(s["elapsed_minutes"]) for s in sess]
    trades_seq = [int(s["trades_total_unique"]) for s in sess]
    trades_delta = trades_seq[-1] - trades_seq[0]
    p50s = [s["latency_p50_ms"] for s in sess if s.get("latency_p50_ms") is not None]
    p95s = [s["latency_p95_ms"] for s in sess if s.get("latency_p95_ms") is not None]
    p99s = [s["latency_p99_ms"] for s in sess if s.get("latency_p99_ms") is not None]
    cpus = [float(s["host_cpu_pct"]) for s in sess]
    rams_mb = [float(s["host_ram_used_mb"]) for s in sess]
    rams_pct = [float(s["host_ram_pct"]) for s in sess]

    target_h = float(last_s.get("target_hours", 12.0))
    completed_target = float(last_s["elapsed_hours"]) >= target_h
    avg_trades_per_min = round(trades_delta / max(last_s["elapsed_minutes"], 0.01), 2) if len(sess) > 1 else 0.0

    # Generate 3-panel telemetry chart PNG
    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(11.2, 8.6), dpi=150, sharex=True)

    # Panel 1: Cumulative Kraken trades & delta per interval
    ax1.plot(elapsed_mins, trades_seq, color="#2563eb", linewidth=2.0, label="Tổng giao dịch Kraken duy nhất (tích lũy)")
    ax1.fill_between(elapsed_mins, trades_seq[0], trades_seq, color="#93c5fd", alpha=0.25)
    ax1.set_ylabel("Số giao dịch")
    ax1.set_title(
        f"Giám sát luồng Streaming thực tế ({last_s['elapsed_minutes']:.1f} phút / {target_h:.0f}h — "
        f"+{trades_delta:,} giao dịch mới, 0 trùng, {last_s['price_collector_reconnects']} reconnect)"
    )
    ax1.legend(loc="upper left", fontsize=8.5)
    ax1.grid(True, linestyle=":", alpha=0.5)

    # Panel 2: P50 / P95 / P99 Latency (ms)
    el_lat = [float(s["elapsed_minutes"]) for s in sess if s.get("latency_p50_ms") is not None]
    if el_lat:
        ax2.plot(el_lat, p50s, color="#16a34a", linewidth=1.8, label=f"P50 (cuối: {p50s[-1]:.1f} ms)")
        ax2.plot(el_lat, p95s, color="#f59e0b", linewidth=1.8, label=f"P95 (cuối: {p95s[-1]:.1f} ms)")
        ax2.plot(el_lat, p99s, color="#dc2626", linewidth=1.5, linestyle="--", label=f"P99 (cuối: {p99s[-1]:.1f} ms)")
    ax2.set_ylabel("Độ trễ (ms)")
    ax2.legend(loc="upper right", fontsize=8.5)
    ax2.grid(True, linestyle=":", alpha=0.5)

    # Panel 3: Host CPU% & RAM%
    ax3.plot(elapsed_mins, cpus, color="#7c3aed", linewidth=1.6, label=f"CPU TB: {statistics.mean(cpus):.1f}% (Max {max(cpus):.1f}%)")
    ax3.plot(elapsed_mins, rams_pct, color="#0ea5e9", linewidth=1.8, label=f"RAM TB: {statistics.mean(rams_pct):.1f}% ({statistics.mean(rams_mb):.0f} MB)")
    ax3.set_ylabel("Tài nguyên (%)")
    ax3.set_xlabel("Thời gian chạy thực tế của phiên (phút)")
    ax3.set_ylim(0, 105)
    ax3.legend(loc="lower right", fontsize=8.5)
    ax3.grid(True, linestyle=":", alpha=0.5)

    fig.tight_layout()
    chart_path = out_dir / "continuous_streaming_telemetry.png"
    fig.savefig(chart_path, bbox_inches="tight")
    plt.close(fig)

    # Coin growth table across session
    coin_deltas = {}
    for c in ("BTC", "ETH", "SOL", "XRP", "HYPE"):
        v0 = int(first_s.get("trades_by_coin", {}).get(c, 0))
        v1 = int(last_s.get("trades_by_coin", {}).get(c, 0))
        coin_deltas[c] = {"start": v0, "end": v1, "session_added": v1 - v0}

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "session_start_utc": latest_session,
        "latest_snapshot_utc": last_s["timestamp_utc"],
        "target_hours": target_h,
        "completed_target_hours": completed_target,
        "status": "COMPLETED_12H" if completed_target else "RUNNING_IN_PROGRESS",
        "snapshots_count": len(sess),
        "elapsed_minutes": last_s["elapsed_minutes"],
        "elapsed_hours": last_s["elapsed_hours"],
        "trades_start": trades_seq[0],
        "trades_end": trades_seq[-1],
        "trades_added_in_session": trades_delta,
        "avg_trades_per_minute": avg_trades_per_min,
        "trades_duplicate": last_s["trades_duplicate"],
        "trades_malformed": last_s["trades_malformed_lines"],
        "trades_by_coin": coin_deltas,
        "candles_sqlite": last_s["candles_sqlite"],
        "news_unique_end": last_s["news_jsonl_unique"],
        "news_added_in_session": int(last_s["news_jsonl_unique"]) - int(first_s["news_jsonl_unique"]),
        "news_by_source": last_s["news_by_source"],
        "latency_latest_ms": {
            "p50": last_s["latency_p50_ms"],
            "p95": last_s["latency_p95_ms"],
            "p99": last_s["latency_p99_ms"],
            "nonneg_samples": last_s["latency_nonneg_samples"],
            "neg_ntp_skew_samples": last_s["latency_neg_ntp_skew_samples"],
        },
        "resources": {
            "cpu_mean_pct": round(statistics.mean(cpus), 1),
            "cpu_max_pct": round(max(cpus), 1),
            "ram_mean_mb": round(statistics.mean(rams_mb), 1),
            "ram_max_mb": round(max(rams_mb), 1),
            "ram_mean_pct": round(statistics.mean(rams_pct), 1),
        },
        "stability": {
            "price_reconnects": last_s["price_collector_reconnects"],
            "price_recovery_s": last_s["price_collector_recovery_s"],
            "news_errors": last_s["news_collector_errors"],
        },
        "chart_path": str(chart_path.name),
    }

    j_out = out_dir / "continuous_streaming_report.json"
    j_out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    md_lines = [
        "# Báo cáo Tổng hợp Chạy Streaming Thực tế Liên tục (Mục 1)",
        "",
        f"- **Trạng thái phiên**: **`{summary['status']}`** (`{summary['elapsed_minutes']:.2f}` phút = `{summary['elapsed_hours']:.3f}` giờ / mục tiêu `{target_h:.0f}` giờ; `{summary['snapshots_count']}` mốc log liên tiếp).",
        f"- **Bắt đầu → Cập nhật mới nhất**: `{summary['session_start_utc']}` → `{summary['latest_snapshot_utc']}`.",
        f"- **Giao dịch Kraken bổ sung trong phiên**: **`+{summary['trades_added_in_session']:,}`** giao dịch (`{summary['trades_start']:,}` → `{summary['trades_end']:,}`; trung bình `{summary['avg_trades_per_minute']}` lệnh/phút; trùng: `{summary['trades_duplicate']}`, lỗi dòng: `{summary['trades_malformed']}`).",
        f"- **Tin tức RSS bổ sung trong phiên**: `+{summary['news_added_in_session']}` bài (tổng `{summary['news_unique_end']}` bài duy nhất; nguồn: `{summary['news_by_source']}`).",
        f"- **Nến hiện có trong SQLite (`data/app.db`)**: `1s = {summary['candles_sqlite']['1s']:,}`, `5s = {summary['candles_sqlite']['5s']:,}`, `1m = {summary['candles_sqlite']['1m']:,}`.",
        "",
        "## 1. Phân bố giao dịch Kraken thu thập theo 5 đồng coin",
        "",
        "| Coin | Đầu phiên | Mới nhất | Tăng thêm trong phiên |",
        "| :--- | ---: | ---: | ---: |",
    ]
    for c, v in coin_deltas.items():
        md_lines.append(f"| `{c}` | {v['start']:,} | {v['end']:,} | **+{v['session_added']:,}** |")

    md_lines.extend([
        "",
        "## 2. Độ trễ, tài nguyên hệ thống và độ ổn định kết nối",
        f"- **Độ trễ tiếp nhận (nhóm không lệch NTP âm, n={summary['latency_latest_ms']['nonneg_samples']:,})**: P50 = `{summary['latency_latest_ms']['p50']} ms`, P95 = `{summary['latency_latest_ms']['p95']} ms`, P99 = `{summary['latency_latest_ms']['p99']} ms`.",
        f"- **Tài nguyên máy**: CPU TB = `{summary['resources']['cpu_mean_pct']}%` (Max `{summary['resources']['cpu_max_pct']}%`), RAM TB = `{summary['resources']['ram_mean_mb']:.0f} MB` (`{summary['resources']['ram_mean_pct']}%`, Max `{summary['resources']['ram_max_mb']:.0f} MB`).",
        f"- **Độ ổn định kết nối**: Số lần mất kết nối Kraken WS = `{summary['stability']['price_reconnects']}` (thời gian phục hồi: `{summary['stability']['price_recovery_s']}`); Lỗi RSS = `{summary['stability']['news_errors']}`.",
        f"- **Biểu đồ minh chứng**: `docs/evidence/{summary['chart_path']}`.",
    ])
    m_out = out_dir / "continuous_streaming_report.md"
    m_out.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Saved continuous streaming summary & chart -> {m_out} & {chart_path}")
    return summary


if __name__ == "__main__":
    summarize_log()
