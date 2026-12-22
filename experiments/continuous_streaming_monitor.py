"""Section III: Continuous 12-24h Real Streaming Telemetry Orchestrator & Logger.

Runs non-blocking in the background to collect real Kraken WS trades + real 15-RSS news continuously,
tracking reconnects, recovery times, per-coin trades, 1s/5s/1m candles, per-source news, CPU/RAM,
P50/P95/P99 latency, and missing/duplicate counts every 60 seconds.

Outputs (updated live every snapshot):
- docs/evidence/continuous_streaming_log.jsonl
- docs/evidence/continuous_streaming_summary.json
- docs/evidence/continuous_streaming_summary.md

Run from repo root:
    .venv\\Scripts\\python experiments/continuous_streaming_monitor.py --target-hours 12 --interval-sec 60
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import statistics
import subprocess
import sys
import time

import psutil

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
EVIDENCE = ROOT / "docs" / "evidence"
DB_PATH = Path(os.getenv("SQLITE_DB_PATH", str(DATA / "app.db")))
PY_EXE = sys.executable
COINS = ["BTC", "ETH", "SOL", "XRP", "HYPE"]


def _dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def _pct(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((len(s) - 1) * q))))
    return round(float(s[idx]), 2)


def _find_running_script(script_fragment):
    frag = script_fragment.replace("\\", "/").lower()
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            cmd = " ".join(p.info.get("cmdline") or []).replace("\\", "/").lower()
            if "python" in (p.info.get("name") or "").lower() and frag in cmd:
                return p.info["pid"]
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return None


def _ensure_collector(script_rel, log_path):
    pid = _find_running_script(script_rel.replace("\\", "/"))
    if pid is not None:
        return None, pid, False
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fh = log_path.open("a", encoding="utf-8")
    proc = subprocess.Popen(
        [PY_EXE, "-u", str(ROOT / script_rel)],
        cwd=str(ROOT),
        stdout=fh,
        stderr=subprocess.STDOUT,
    )
    return (proc, fh), proc.pid, True


def _parse_reconnect_stats(log_path):
    if not log_path.exists():
        return 0, []
    reconnects = 0
    rec_times = []
    last_disc = None
    for line in log_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        low = line.lower()
        if "disconnect" in low or "reconnect" in low or "error" in low or "closed" in low:
            reconnects += 1
            if line.startswith("[") and "]" in line:
                try:
                    last_disc = _dt(line[1:line.index("]")])
                except Exception:
                    pass
        elif "connected, subscribing" in low and last_disc is not None:
            if line.startswith("[") and "]" in line:
                try:
                    t_ok = _dt(line[1:line.index("]")])
                    diff = (t_ok - last_disc).total_seconds()
                    if 0 <= diff <= 600:
                        rec_times.append(round(diff, 2))
                    last_disc = None
                except Exception:
                    pass
    return reconnects, rec_times


def take_snapshot(start_utc, target_hours, price_log, news_log):
    now_utc = datetime.now(timezone.utc)
    elapsed_min = round((now_utc - start_utc).total_seconds() / 60.0, 2)

    # 1. Inspect trades_raw.jsonl
    trades_by_coin = Counter()
    seen_trades = set()
    dup_trades = 0
    bad_trade_lines = 0
    lat_pos_ms = []
    lat_raw_ms = []
    neg_skew = 0
    trades_f = DATA / "trades_raw.jsonl"
    if trades_f.exists():
        for line in trades_f.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
                sym = r["symbol"]
                tid = str(r["trade_id"])
                trades_by_coin[sym] += 1
                k = (sym, tid)
                if k in seen_trades:
                    dup_trades += 1
                else:
                    seen_trades.add(k)
                diff = (_dt(r["received_at"]) - _dt(r["trade_time"])).total_seconds() * 1000.0
                if abs(diff) <= 30000:
                    lat_raw_ms.append(diff)
                    if diff < 0:
                        neg_skew += 1
                    else:
                        lat_pos_ms.append(diff)
            except Exception:
                bad_trade_lines += 1

    # 2. Inspect news_raw.jsonl
    news_by_source = Counter()
    seen_news = set()
    dup_news = 0
    news_f = DATA / "news_raw.jsonl"
    if news_f.exists():
        for line in news_f.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
                nk = r["news_key"]
                news_by_source[r.get("source", "unknown")] += 1
                if nk in seen_news:
                    dup_news += 1
                else:
                    seen_news.add(nk)
            except Exception:
                pass

    # 3. Inspect SQLite (read-only)
    c1s = c5s = c1m = db_news = 0
    if DB_PATH.exists():
        conn = sqlite3.connect(f"file:{DB_PATH.resolve().as_posix()}?mode=ro", uri=True)
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            c1s = int(conn.execute("SELECT COUNT(*) FROM candles_1s").fetchone()[0]) if "candles_1s" in tables else 0
            c5s = int(conn.execute("SELECT COUNT(*) FROM candles_5s").fetchone()[0]) if "candles_5s" in tables else 0
            c1m = int(conn.execute("SELECT COUNT(*) FROM candles").fetchone()[0]) if "candles" in tables else 0
            db_news = int(conn.execute("SELECT COUNT(*) FROM news").fetchone()[0]) if "news" in tables else 0
        finally:
            conn.close()

    # 4. System resources & reconnects
    cpu_pct = round(psutil.cpu_percent(interval=0.2), 1)
    vm = psutil.virtual_memory()
    ram_used_mb = round(vm.used / (1024 * 1024), 1)
    ram_pct = round(vm.percent, 1)
    p_reconn, p_rec_s = _parse_reconnect_stats(price_log)
    n_reconn, n_rec_s = _parse_reconnect_stats(news_log)

    return {
        "timestamp_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "session_start_utc": start_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "target_hours": target_hours,
        "elapsed_minutes": elapsed_min,
        "elapsed_hours": round(elapsed_min / 60.0, 3),
        "trades_total_unique": len(seen_trades),
        "trades_duplicate": dup_trades,
        "trades_malformed_lines": bad_trade_lines,
        "trades_by_coin": {c: int(trades_by_coin.get(c, 0)) for c in COINS},
        "candles_sqlite": {"1s": c1s, "5s": c5s, "1m": c1m},
        "news_jsonl_unique": len(seen_news),
        "news_jsonl_duplicate": dup_news,
        "news_sqlite_scored": db_news,
        "news_by_source": dict(sorted(news_by_source.items())),
        "latency_nonneg_samples": len(lat_pos_ms),
        "latency_neg_ntp_skew_samples": neg_skew,
        "latency_p50_ms": _pct(lat_pos_ms, 0.50),
        "latency_p95_ms": _pct(lat_pos_ms, 0.95),
        "latency_p99_ms": _pct(lat_pos_ms, 0.99),
        "latency_raw_signed_p50_ms": _pct(lat_raw_ms, 0.50),
        "host_cpu_pct": cpu_pct,
        "host_ram_used_mb": ram_used_mb,
        "host_ram_pct": ram_pct,
        "price_collector_reconnects": p_reconn,
        "price_collector_recovery_s": p_rec_s,
        "news_collector_errors": n_reconn,
        "price_collector_alive": _find_running_script("src/price_collector/collect.py") is not None,
        "news_collector_alive": _find_running_script("src/news_collector/collect.py") is not None,
    }


def write_summary(snap, log_path):
    sum_json = EVIDENCE / "continuous_streaming_summary.json"
    sum_md = EVIDENCE / "continuous_streaming_summary.md"
    sum_json.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# Giám sát Chạy Streaming Thực tế Liên tục (Mục III — Mục tiêu 12–24 giờ)",
        "",
        f"- **Thời điểm bắt đầu phiên giám sát**: `{snap['session_start_utc']}`",
        f"- **Thời điểm cập nhật mới nhất**: `{snap['timestamp_utc']}`",
        f"- **Tổng thời lượng hoạt động thực đo của phiên hiện tại**: **`{snap['elapsed_minutes']:.2f} phút` (`{snap['elapsed_hours']:.3f} giờ`)** / mục tiêu `{snap['target_hours']} giờ` *(đang tiếp tục chạy nền liên tục, tuyệt đối không ngoại suy)*.",
        f"- **Trạng thái tiến trình nền**: Price Collector = `{'RUNNING' if snap['price_collector_alive'] else 'STOPPED'}` | News Collector = `{'RUNNING' if snap['news_collector_alive'] else 'STOPPED'}`.",
        "",
        "## 1. Thống kê giao dịch, nến & tin tức thực đo",
        f"- **Giao dịch Kraken (`data/trades_raw.jsonl`)**: `{snap['trades_total_unique']:,}` duy nhất (trùng: `{snap['trades_duplicate']}`, dòng lỗi: `{snap['trades_malformed_lines']}`).",
        "- **Giao dịch theo 5 coin**: " + ", ".join(f"`{k}`={v:,}" for k, v in snap["trades_by_coin"].items()),
        f"- **Nến trong SQLite (`data/app.db`)**: `1s` = `{snap['candles_sqlite']['1s']:,}`, `5s` = `{snap['candles_sqlite']['5s']:,}`, `1m` = `{snap['candles_sqlite']['1m']:,}`.",
        f"- **Tin tức (`data/news_raw.jsonl` / SQLite)**: `{snap['news_jsonl_unique']:,}` tin duy nhất (trùng: `{snap['news_jsonl_duplicate']}`), đã chấm FinBERT trong SQLite: `{snap['news_sqlite_scored']:,}`.",
        "- **Tin tức theo nguồn RSS**: " + ", ".join(f"`{k}`={v}" for k, v in snap["news_by_source"].items()),
        "",
        "## 2. Độ trễ, tài nguyên & độ ổn định kết nối",
        f"- **Độ trễ tiếp nhận Kraken (nhóm không lệch NTP âm, n={snap['latency_nonneg_samples']:,})**: P50 = `{snap['latency_p50_ms']} ms`, P95 = `{snap['latency_p95_ms']} ms`, P99 = `{snap['latency_p99_ms']} ms` (nhóm lệch NTP âm: `{snap['latency_neg_ntp_skew_samples']:,}` mẫu, trung vị có dấu = `{snap['latency_raw_signed_p50_ms']} ms`).",
        f"- **Tài nguyên máy**: CPU = `{snap['host_cpu_pct']}%`, RAM = `{snap['host_ram_used_mb']:.0f} MB` (`{snap['host_ram_pct']}%`).",
        f"- **Mất kết nối / phục hồi**: Price Collector reconnects = `{snap['price_collector_reconnects']}` (thời gian phục hồi: `{snap['price_collector_recovery_s']}`); News Collector errors = `{snap['news_collector_errors']}`.",
        f"- **Tệp nhật ký theo phút**: `{log_path.name}`.",
    ]
    sum_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target-hours", type=float, default=12.0)
    ap.add_argument("--interval-sec", type=int, default=60)
    ap.add_argument("--once", action="store_true", help="Take 1 snapshot and exit")
    args = ap.parse_args()

    EVIDENCE.mkdir(parents=True, exist_ok=True)
    log_jsonl = EVIDENCE / "continuous_streaming_log.jsonl"
    price_log = DATA / "continuous_price_collector.log"
    news_log = DATA / "continuous_news_collector.log"

    start_utc = datetime.now(timezone.utc)
    spawned = []
    if not args.once:
        p_handle, p_pid, p_new = _ensure_collector("src/price_collector/collect.py", price_log)
        n_handle, n_pid, n_new = _ensure_collector("src/news_collector/collect.py", news_log)
        if p_handle:
            spawned.append(p_handle)
        if n_handle:
            spawned.append(n_handle)
        print(f"[monitor] Started continuous streaming session (target={args.target_hours}h): price_pid={p_pid} (new={p_new}), news_pid={n_pid} (new={n_new})", flush=True)

    end_ts = time.time() + args.target_hours * 3600.0
    try:
        while True:
            snap = take_snapshot(start_utc, args.target_hours, price_log, news_log)
            with log_jsonl.open("a", encoding="utf-8") as f:
                f.write(json.dumps(snap, ensure_ascii=False) + "\n")
            write_summary(snap, log_jsonl)
            print(
                f"[monitor] elapsed={snap['elapsed_minutes']:.1f}m | trades={snap['trades_total_unique']} | "
                f"news={snap['news_jsonl_unique']} | cpu={snap['host_cpu_pct']}% | ram={snap['host_ram_pct']}%",
                flush=True,
            )
            if args.once or time.time() >= end_ts:
                try:
                    import summarize_continuous_streaming
                    summarize_continuous_streaming.summarize_log(log_jsonl, EVIDENCE)
                except Exception as exc:
                    print(f"[monitor] Final summary error: {exc}", flush=True)
                break
            time.sleep(max(10, args.interval_sec))
    finally:
        for proc, fh in spawned:
            try:
                proc.terminate()
            except Exception:
                pass
            try:
                fh.close()
            except Exception:
                pass


if __name__ == "__main__":
    main()
