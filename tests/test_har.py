"""HAR experiment: inputs never see the future, gaps are dropped, and the fit finds volatility clustering when it exists."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments"))
import har_volatility as h


def fake(clustered, n=700, seed=0):
    rng, frames = np.random.default_rng(seed), []
    for coin in ("BTC", "ETH"):
        s = np.zeros(n)
        for i in range(1, n):
            s[i] = (0.9 * s[i - 1] if clustered else 0) + 0.3 * rng.normal()
        spread = 0.004 * np.exp(s)
        frames.append(pd.DataFrame({"symbol": coin, "start": pd.date_range("2026-11-01", periods=n, freq="h", tz="UTC"),
                                    "high": 100 * np.exp(spread / 2), "low": 100 * np.exp(-spread / 2)}))
    return pd.concat(frames, ignore_index=True)


news = pd.DataFrame({"symbol": ["BTC", "BTC"], "time": pd.to_datetime(["2026-11-05T10:00:00Z", "2026-11-05T10:00:01Z"]), "net": [0.8, -0.8]})
candles = fake(True)
data = h.build_dataset(candles, news, 60)
at10 = data[(data.symbol == "BTC") & (data.time == "2026-11-05T10:00:00Z")].iloc[0]
assert abs(at10.news_count - np.log1p(1)) < 1e-12 and at10.news_sentiment == 0.8  # the article one second later is not visible

changed = candles.copy()
changed.loc[changed.start >= "2026-11-05T10:00:00Z", "high"] *= 1.05
after = h.build_dataset(changed, news, 60)
cols = h.HAR + h.NEWS
past = data.time <= "2026-11-05T10:00:00Z"
assert np.allclose(data.loc[past, cols], after.loc[after.time <= "2026-11-05T10:00:00Z", cols])
print("PASS HAR inputs do not use later candles or news")

gap = h.build_dataset(candles.drop(index=100), news, 60)
assert len(data) - len(gap) == 25  # 24 windows containing the missing candle and the row that had it as target
print("PASS HAR drops rows touching a missing candle")

good, _ = h.evaluate(data, 60)
noise, _ = h.evaluate(h.build_dataset(fake(False), news, 60), 60)
assert good["comparisons"][0]["clear_improvement"] and good["comparisons"][0]["mse_reduction"] > 0.4
assert not noise["comparisons"][0]["clear_improvement"]
print("PASS HAR beats the average only when volatility clusters")

import har_diagnostics as hd
rng = np.random.default_rng(0)
t = pd.date_range("2026-01-01", periods=300, freq="h").repeat(2)
rejected = [hd.diebold_mariano(t, rng.normal(size=600) ** 2, rng.normal(size=600) ** 2)["p_value"] < 0.05 for _ in range(300)]
assert np.mean(rejected) < 0.12, np.mean(rejected)  # equal forecasts are rarely called different
better = hd.diebold_mariano(t, 0.5 * rng.normal(size=600) ** 2, rng.normal(size=600) ** 2)
assert better["statistic"] > 0 and better["p_value"] < 0.01
walk = np.zeros(300)
for i in range(1, 300):
    walk[i] = 0.6 * walk[i - 1] + rng.normal()
assert hd.ljung_box(walk) < 0.001 and hd.ljung_box(rng.normal(size=300)) > 0.01
print("PASS HAR diagnostics: Diebold-Mariano size and direction, Ljung-Box")

from analytics import volatility as vol
hourly = lambda c: vol.build_inputs(c, 60)
candles["close"] = candles["low"] + (candles["high"] - candles["low"]) * np.random.default_rng(1).random(len(candles))
full, at = hourly(candles), pd.Timestamp("2026-11-10T10:00:00Z")
changed = candles.copy()
changed.loc[changed.start >= at, ["high", "close"]] *= 1.05
later = hourly(changed)
assert not full[vol.FULL].isna().any().any()
assert np.allclose(full.loc[full.time <= at, vol.FULL], later.loc[later.time <= at, vol.FULL])
row = lambda t: full[(full.symbol == "BTC") & (full.time == t)].iloc[0]
assert row(at).same_time_1d == row(at - pd.Timedelta(hours=23)).vol_1  # the candle that starts at 10:00 on the day before
newest = vol.forecast_recent(candles, candles[candles.start < at]).groupby("symbol").tail(1)
assert (newest.start == at).all() and newest.actual.isna().all() and newest.forecast.between(0.01, 10).all()
assert abs(vol.range_pct(vol.log_volatility(102.0, 100.0)) - 2) < 1e-9
print("PASS HAR-GBDT inputs do not use later candles")
