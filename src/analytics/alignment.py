"""Strict zero-look-ahead candle alignment, Volume Ratio, BTC-adjusted AR, and Event Study trajectories.

Shared by BOTH experiments/price_impact.py and src/dashboard/queries.py so every event metric
is 100% identical across scripts, Dashboard, and Word reports.

Convention (verified against src/flink_job/candles.sql and src/price_collector/backfill_ohlc.py):
- Every 1-minute candle in SQLite `candles` stores `minute_start_utc`, covering [start, start + 60s).
- Therefore `candle_end = minute_start_utc + 60 seconds`.
- For ANY target timestamp T = published_at + h:
    Only closed candles with `candle_end <= T` are eligible (strictly zero look-ahead).
    The most recent eligible candle is selected provided `(T - candle_end) <= max_lag_seconds`.
- For Volume Ratio over [-W, 0) vs (0, +W]:
    Any candle straddling published_at (`candle_start < published_at < candle_end`) is EXCLUDED
    from BOTH pre-event and post-event windows. Missing minutes are NEVER filled with 0.
"""
from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Sequence, Tuple

COINS = ("BTC", "ETH", "SOL", "XRP", "HYPE")
CANDLE_SECONDS = 60


@dataclass(frozen=True)
class CandleMatch:
    candle_start: Optional[datetime]
    candle_end: Optional[datetime]
    close: Optional[float]
    lag_seconds: Optional[float]
    drop_reason: Optional[str]


def parse_utc(iso_str: str) -> datetime:
    return datetime.fromisoformat(str(iso_str).replace("Z", "+00:00")).astimezone(timezone.utc)


def fmt_utc(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def build_candle_index(candle_rows: Sequence[Tuple[str, str, str, str]]) -> Dict[str, dict]:
    """Build per-coin sorted index keyed by candle_end for O(log N) zero-look-ahead lookup.

    candle_rows: iterable of (symbol, minute_start_utc, close, volume) sorted ascending by time.
    """
    idx = {
        c: {"starts": [], "ends": [], "closes": [], "volumes": []}
        for c in COINS
    }
    for sym, ts_str, close_str, vol_str in candle_rows:
        if sym not in idx:
            continue
        start_dt = parse_utc(ts_str)
        end_dt = start_dt + timedelta(seconds=CANDLE_SECONDS)
        bucket = idx[sym]
        # Guard against duplicate timestamps if unsorted/replayed input
        if bucket["starts"] and start_dt <= bucket["starts"][-1]:
            if start_dt == bucket["starts"][-1]:
                bucket["closes"][-1] = float(close_str)
                bucket["volumes"][-1] = float(vol_str)
            continue
        bucket["starts"].append(start_dt)
        bucket["ends"].append(end_dt)
        bucket["closes"].append(float(close_str))
        bucket["volumes"].append(float(vol_str))
    return idx


def load_candle_index_from_conn(conn) -> Dict[str, dict]:
    rows = conn.execute(
        "SELECT symbol, minute_start_utc, close, volume FROM candles ORDER BY symbol, minute_start_utc ASC"
    ).fetchall()
    return build_candle_index(rows)


def match_closed_candle(coin_series: dict, target_dt: datetime, max_lag_seconds: int = 300) -> CandleMatch:
    """Select the latest closed 1m candle with candle_end <= target_dt within max_lag_seconds."""
    ends = coin_series.get("ends") or []
    if not ends:
        return CandleMatch(None, None, None, None, "missing_candle")

    # bisect_right finds first index where ends[pos] > target_dt, so pos - 1 is largest ends[i] <= target_dt
    pos = bisect_right(ends, target_dt) - 1
    if pos < 0:
        return CandleMatch(None, None, None, None, "missing_candle")

    c_start = coin_series["starts"][pos]
    c_end = ends[pos]
    lag = (target_dt - c_end).total_seconds()
    if lag > max_lag_seconds:
        return CandleMatch(c_start, c_end, None, lag, "stale_candle")

    return CandleMatch(c_start, c_end, coin_series["closes"][pos], lag, None)


def compute_volume_ratio(
    coin_series: dict,
    published_dt: datetime,
    window_minutes: int = 15,
    min_bars: int = 5,
) -> dict:
    """Compute paired Volume Ratio V_post / V_pre excluding any candle straddling published_dt."""
    starts = coin_series.get("starts") or []
    ends = coin_series.get("ends") or []
    vols = coin_series.get("volumes") or []
    if not starts:
        return {
            "pre_bars": 0, "post_bars": 0, "pre_vol": None, "post_vol": None,
            "vol_ratio": None, "vol_drop_reason": "missing_candle", "straddling_excluded": 0,
        }

    pre_start_bound = published_dt - timedelta(minutes=window_minutes)
    post_end_bound = published_dt + timedelta(minutes=window_minutes)

    pre_vols, post_vols = [], []
    straddling = 0

    # Restrict scan via bisect on ends for speed
    lo = max(0, bisect_right(ends, pre_start_bound) - 2)
    hi = min(len(starts), bisect_right(starts, post_end_bound) + 2)
    for i in range(lo, hi):
        cs, ce, v = starts[i], ends[i], vols[i]
        if cs < published_dt < ce:
            straddling += 1
            continue  # explicitly exclude straddling candle from BOTH pre and post
        if cs >= pre_start_bound and ce <= published_dt:
            pre_vols.append(v)
        elif cs >= published_dt and ce <= post_end_bound:
            post_vols.append(v)

    pre_bars, post_bars = len(pre_vols), len(post_vols)
    if pre_bars < min_bars or post_bars < min_bars:
        return {
            "pre_bars": pre_bars, "post_bars": post_bars,
            "pre_vol": sum(pre_vols) if pre_bars else None,
            "post_vol": sum(post_vols) if post_bars else None,
            "vol_ratio": None,
            "vol_drop_reason": "insufficient_pre_bars" if pre_bars < min_bars else "insufficient_post_bars",
            "straddling_excluded": straddling,
        }

    pre_sum = sum(pre_vols)
    post_sum = sum(post_vols)
    if pre_sum <= 0:
        return {
            "pre_bars": pre_bars, "post_bars": post_bars,
            "pre_vol": pre_sum, "post_vol": post_sum,
            "vol_ratio": None, "vol_drop_reason": "zero_pre_volume",
            "straddling_excluded": straddling,
        }

    return {
        "pre_bars": pre_bars, "post_bars": post_bars,
        "pre_vol": pre_sum, "post_vol": post_sum,
        "vol_ratio": post_sum / pre_sum,
        "vol_drop_reason": None,
        "straddling_excluded": straddling,
    }


def align_event_metrics(
    candle_index: Dict[str, dict],
    symbol: str,
    published_at_iso: str,
    horizons: Sequence[int] = (5, 15, 30, 60),
    max_lag_seconds: int = 300,
    vol_window_min: int = 15,
    min_vol_bars: int = 5,
) -> dict:
    """Align one (article, coin) event strictly without look-ahead bias, including BTC-adjusted AR."""
    t0 = parse_utc(published_at_iso)
    coin_s = candle_index.get(symbol, {})
    btc_s = candle_index.get("BTC", {})

    m0 = match_closed_candle(coin_s, t0, max_lag_seconds=max_lag_seconds)
    btc_m0 = match_closed_candle(btc_s, t0, max_lag_seconds=max_lag_seconds) if symbol != "BTC" else m0

    out = {
        "t0_utc": fmt_utc(t0),
        "p0": m0.close,
        "p0_candle_start": fmt_utc(m0.candle_start),
        "p0_candle_end": fmt_utc(m0.candle_end),
        "p0_lag_sec": round(m0.lag_seconds, 1) if m0.lag_seconds is not None else None,
        "p0_drop_reason": m0.drop_reason,
    }

    for h in horizons:
        target_h = t0 + timedelta(minutes=h)
        mh = match_closed_candle(coin_s, target_h, max_lag_seconds=max_lag_seconds)
        ret = ((mh.close / m0.close) - 1.0) * 100.0 if (m0.close and mh.close) else None
        drop_reason = m0.drop_reason or mh.drop_reason

        out[f"target_{h}m_utc"] = fmt_utc(target_h)
        out[f"p_{h}m"] = mh.close
        out[f"p_{h}m_candle_start"] = fmt_utc(mh.candle_start)
        out[f"p_{h}m_candle_end"] = fmt_utc(mh.candle_end)
        out[f"p_{h}m_lag_sec"] = round(mh.lag_seconds, 1) if mh.lag_seconds is not None else None
        out[f"ret_{h}m_pct"] = ret
        out[f"abs_ret_{h}m_pct"] = abs(ret) if ret is not None else None
        out[f"drop_{h}m_reason"] = drop_reason

        # RQ5: BTC-adjusted Abnormal Return AR_i(h) = R_coin(h) - R_BTC(h) on exact same interval
        if symbol != "BTC":
            btc_mh = match_closed_candle(btc_s, target_h, max_lag_seconds=max_lag_seconds)
            btc_ret = ((btc_mh.close / btc_m0.close) - 1.0) * 100.0 if (btc_m0.close and btc_mh.close) else None
            out[f"btc_ret_{h}m_pct"] = btc_ret
            out[f"ar_{h}m_pct"] = (ret - btc_ret) if (ret is not None and btc_ret is not None) else None
        else:
            out[f"btc_ret_{h}m_pct"] = ret
            out[f"ar_{h}m_pct"] = None  # BTC cannot be benchmarked against itself

    vol_info = compute_volume_ratio(coin_s, t0, window_minutes=vol_window_min, min_bars=min_vol_bars)
    out.update({
        "vol_pre_bars": vol_info["pre_bars"],
        "vol_post_bars": vol_info["post_bars"],
        "vol_pre_15m": vol_info["pre_vol"],
        "vol_post_15m": vol_info["post_vol"],
        "vol_ratio_15m": vol_info["vol_ratio"],
        "vol_drop_reason": vol_info["vol_drop_reason"],
        "vol_straddling_excluded": vol_info["straddling_excluded"],
    })
    return out


def build_event_trajectory(
    candle_index: Dict[str, dict],
    symbol: str,
    published_at_iso: str,
    pre_minutes: int = 30,
    post_minutes: int = 60,
    max_lag_seconds: int = 300,
) -> List[dict]:
    """Compute minute-by-minute normalized raw cumulative return & BTC-adjusted CAR over [-pre, +post].

    - Normalization baseline is strictly P(t0) = latest closed candle with candle_end <= published_at.
    - Raw cumulative return at minute m: R(m) = 100 * (P(t0 + m) / P(t0) - 1).
    - BTC-adjusted CAR at minute m (for altcoins): sum of per-minute abnormal returns
      ar(k) = r_coin(k) - r_BTC(k) anchored at m = 0 (strictly avoiding double-counting).
    """
    t0 = parse_utc(published_at_iso)
    coin_s = candle_index.get(symbol, {})
    btc_s = candle_index.get("BTC", {})

    m0 = match_closed_candle(coin_s, t0, max_lag_seconds=max_lag_seconds)
    if m0.close is None:
        return []

    raw_prices = {}
    btc_prices = {}
    for m in range(-pre_minutes, post_minutes + 1):
        tm = t0 + timedelta(minutes=m)
        cm = match_closed_candle(coin_s, tm, max_lag_seconds=max_lag_seconds)
        raw_prices[m] = cm.close
        if symbol != "BTC":
            bm = match_closed_candle(btc_s, tm, max_lag_seconds=max_lag_seconds)
            btc_prices[m] = bm.close

    # Compute interval abnormal returns for altcoins and accumulate cleanly from m=0 outward
    car_map = {0: 0.0} if (symbol != "BTC" and btc_prices.get(0) is not None) else {}
    if symbol != "BTC" and btc_prices.get(0) is not None:
        # Forward accumulation m = 1..post_minutes
        acc = 0.0
        for m in range(1, post_minutes + 1):
            p_prev, p_cur = raw_prices.get(m - 1), raw_prices.get(m)
            b_prev, b_cur = btc_prices.get(m - 1), btc_prices.get(m)
            if p_prev and p_cur and b_prev and b_cur:
                ar_step = ((p_cur / p_prev) - 1.0) * 100.0 - ((b_cur / b_prev) - 1.0) * 100.0
                acc += ar_step
                car_map[m] = acc
            else:
                car_map[m] = None
        # Backward accumulation m = -1..-pre_minutes (so CAR(0) = 0 and CAR(m) reflects pre-event drift)
        acc_back = 0.0
        for m in range(-1, -pre_minutes - 1, -1):
            p_next, p_cur = raw_prices.get(m + 1), raw_prices.get(m)
            b_next, b_cur = btc_prices.get(m + 1), btc_prices.get(m)
            if p_next and p_cur and b_next and b_cur:
                ar_step = ((p_next / p_cur) - 1.0) * 100.0 - ((b_next / b_cur) - 1.0) * 100.0
                acc_back -= ar_step
                car_map[m] = acc_back
            else:
                car_map[m] = None

    points = []
    for m in range(-pre_minutes, post_minutes + 1):
        pm = raw_prices.get(m)
        raw_cum = ((pm / m0.close) - 1.0) * 100.0 if pm is not None else None
        points.append({
            "rel_min": m,
            "raw_cum_ret_pct": raw_cum,
            "car_btc_adj_pct": car_map.get(m),
        })
    return points
