"""Comprehensive regression tests for zero-look-ahead alignment (Antigravity_Phan_III.md Section 6).

Tests:
1. Exact start-of-minute news (10:00:00) -> selects candle closing at 10:00:00 (lag 0s), NOT 10:00..10:01.
2. Mid-minute news (10:00:45) -> selects candle closing at 10:00:00 (lag 45s), excludes open 10:00..10:01 candle.
3. Stale candle (> max_lag_seconds) -> drop_reason='stale_candle'.
4. Missing candle -> drop_reason='missing_candle'.
5. Volume Ratio excludes straddling candle from BOTH pre and post windows.
6. Volume Ratio with zero pre-event volume -> vol_ratio=None, drop_reason='zero_pre_volume'.
7. Volume Ratio with missing minutes -> never fills 0, returns 'insufficient_pre_bars' / 'insufficient_post_bars'.
8. Altcoin BTC-adjusted AR_i = R_coin - R_BTC and graceful handling when BTC candle is missing.
9. Event trajectory [-30m, +60m] normalized at t0 with CAR(0) == 0 and no double counting.

Run: .venv\\Scripts\\python tests/test_alignment_regression.py
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from analytics.alignment import (
    align_event_metrics,
    build_candle_index,
    build_event_trajectory,
    compute_volume_ratio,
    match_closed_candle,
    parse_utc,
)


def make_rows(symbol, start_dt, count, base_price=100.0, step=1.0, vol=10.0, skip_mins=()):
    rows = []
    for i in range(count):
        if i in skip_mins:
            continue
        ts = (start_dt + timedelta(minutes=i)).strftime("%Y-%m-%dT%H:%M:00.000000Z")
        p = base_price + i * step
        v = vol(i) if callable(vol) else vol
        rows.append((symbol, ts, str(p), str(v)))
    return rows


base = datetime(2026, 12, 20, 9, 30, tzinfo=timezone.utc)
# BTC candles from 09:30 (closes 09:31) to 11:10 (closes 11:11), close = 100 + i
# ETH candles from 09:30 to 11:10, close = 200 + 2*i (double slope)
btc_rows = make_rows("BTC", base, 100, base_price=100.0, step=1.0, vol=5.0)
eth_rows = make_rows("ETH", base, 100, base_price=200.0, step=2.0, vol=10.0)
idx = build_candle_index(btc_rows + eth_rows)

# 1. Exact start-of-minute news: 10:00:00 -> candle 09:59:00 (ends 10:00:00, i=29 -> close=129.0)
m_exact = match_closed_candle(idx["BTC"], parse_utc("2026-12-20T10:00:00.000000Z"), max_lag_seconds=300)
assert m_exact.close == 129.0
assert m_exact.candle_start == datetime(2026, 12, 20, 9, 59, tzinfo=timezone.utc)
assert m_exact.candle_end == datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
assert m_exact.lag_seconds == 0.0 and m_exact.drop_reason is None
print("PASS 1: exact start-of-minute news selects candle closing at t0 (lag=0s)")

# 2. Mid-minute news: 10:00:45 -> MUST still select 09:59:00 (ends 10:00:00, lag=45s), NOT 10:00:00 (ends 10:01:00)!
m_mid = match_closed_candle(idx["BTC"], parse_utc("2026-12-20T10:00:45.000000Z"), max_lag_seconds=300)
assert m_mid.close == 129.0
assert m_mid.candle_end == datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
assert m_mid.lag_seconds == 45.0 and m_mid.drop_reason is None
print("PASS 2: mid-minute news (10:00:45) strictly excludes open 10:00..10:01 candle (zero look-ahead)")

# 3. Stale candle (> max_lag_seconds)
sparse_idx = build_candle_index([("SOL", "2026-12-20T09:50:00.000000Z", "50", "1")])
m_stale = match_closed_candle(sparse_idx["SOL"], parse_utc("2026-12-20T10:00:00.000000Z"), max_lag_seconds=300)
assert m_stale.close is None and m_stale.drop_reason == "stale_candle" and m_stale.lag_seconds == 540.0
print("PASS 3: stale candle beyond max_lag_seconds is rejected with reason='stale_candle'")

# 4. Missing candle (target before first candle)
m_miss = match_closed_candle(sparse_idx["SOL"], parse_utc("2026-12-20T09:45:00.000000Z"), max_lag_seconds=300)
assert m_miss.close is None and m_miss.drop_reason == "missing_candle"
print("PASS 4: missing candle returns reason='missing_candle'")

# 5. Volume Ratio excludes straddling candle from BOTH pre and post
# News at 10:00:45: straddling candle is 10:00:00..10:01:00 (i=30). Give i=30 huge volume=99999!
# Pre candles strictly inside [09:45:45, 10:00:45] with cs>=09:45:45 & ce<=10:00:45: 09:46..09:59 (14 bars, vol=10 each -> 140)
# Post candles strictly inside [10:00:45, 10:15:45] with cs>=10:00:45 & ce<=10:15:45: 10:01..10:14 (14 bars, vol=20 each -> 280)
vol_rows = make_rows(
    "XRP", base, 60, base_price=1.0, step=0.0,
    vol=lambda i: 99999.0 if i == 30 else (10.0 if i < 30 else 20.0),
)
v_idx = build_candle_index(vol_rows)
vr = compute_volume_ratio(v_idx["XRP"], parse_utc("2026-12-20T10:00:45.000000Z"), window_minutes=15, min_bars=5)
assert vr["straddling_excluded"] == 1
assert vr["pre_bars"] == 14 and vr["post_bars"] == 14
assert abs(vr["pre_vol"] - 140.0) < 1e-6 and abs(vr["post_vol"] - 280.0) < 1e-6
assert abs(vr["vol_ratio"] - 2.0) < 1e-6 and vr["vol_drop_reason"] is None
print("PASS 5: Volume Ratio excludes straddling candle from both pre and post windows")

# 6. Zero pre-event volume -> vol_ratio=None, vol_drop_reason='zero_pre_volume'
zero_rows = make_rows("XRP", base, 60, base_price=1.0, step=0.0, vol=lambda i: 0.0 if i < 30 else 10.0)
z_idx = build_candle_index(zero_rows)
vr_zero = compute_volume_ratio(z_idx["XRP"], parse_utc("2026-12-20T10:00:45.000000Z"), window_minutes=15, min_bars=5)
assert vr_zero["vol_ratio"] is None and vr_zero["vol_drop_reason"] == "zero_pre_volume"
print("PASS 6: zero pre-event volume safely returns None with reason='zero_pre_volume'")

# 7. Insufficient pre bars (missing minutes NEVER filled with 0)
gap_rows = make_rows("HYPE", base, 60, base_price=20.0, step=0.0, vol=5.0, skip_mins=set(range(15, 28)))
g_idx = build_candle_index(gap_rows)
vr_gap = compute_volume_ratio(g_idx["HYPE"], parse_utc("2026-12-20T10:00:45.000000Z"), window_minutes=15, min_bars=5)
assert vr_gap["vol_ratio"] is None and vr_gap["vol_drop_reason"] == "insufficient_pre_bars"
print("PASS 7: sparse pre-event window rejected instead of filling missing minutes with 0")

# 8. Altcoin BTC-adjusted AR_i = R_eth - R_btc AND missing BTC graceful handling
ev_eth = align_event_metrics(idx, "ETH", "2026-12-20T10:00:45.000000Z", horizons=(5, 15))
# At 10:00:45, p0 uses 09:59 (i=29): ETH=258, BTC=129. At 10:15:45, p15 uses 10:14 (i=44): ETH=288, BTC=144.
expected_eth = (288.0 / 258.0 - 1.0) * 100.0
expected_btc = (144.0 / 129.0 - 1.0) * 100.0
assert abs(ev_eth["ret_15m_pct"] - expected_eth) < 1e-6
assert abs(ev_eth["btc_ret_15m_pct"] - expected_btc) < 1e-6
assert abs(ev_eth["ar_15m_pct"] - (expected_eth - expected_btc)) < 1e-6

eth_only_idx = build_candle_index(eth_rows)  # No BTC candles
ev_no_btc = align_event_metrics(eth_only_idx, "ETH", "2026-12-20T10:00:45.000000Z", horizons=(15,))
assert ev_no_btc["ret_15m_pct"] is not None
assert ev_no_btc["btc_ret_15m_pct"] is None and ev_no_btc["ar_15m_pct"] is None
print("PASS 8: BTC-adjusted AR_i exact calculation and graceful missing-BTC handling")

# 9. Event trajectory [-30m, +60m] anchored cleanly at t0 without double counting
traj = build_event_trajectory(idx, "ETH", "2026-12-20T10:00:45.000000Z", pre_minutes=30, post_minutes=60)
assert len(traj) == 91
p_zero = [p for p in traj if p["rel_min"] == 0][0]
assert p_zero["raw_cum_ret_pct"] == 0.0 and p_zero["car_btc_adj_pct"] == 0.0
p_15 = [p for p in traj if p["rel_min"] == 15][0]
assert abs(p_15["raw_cum_ret_pct"] - expected_eth) < 1e-6
assert p_15["car_btc_adj_pct"] is not None
print("PASS 9: [-30m, +60m] event trajectory anchored at t0=0 with non-double-counted CAR")
