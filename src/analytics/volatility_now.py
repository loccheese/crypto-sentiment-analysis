"""HAR-GBDT forecasts that start at any moment, for horizons from 1 minute to 1 day.

"Volatility" over a horizon is the high-low range of the price from now until then, starting from the current price.
Horizons up to 1 hour are built from 1-minute candles, the longer ones from 15-minute candles. A minute without trades is a
real observation (the price did not move), so bars are filled forward.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from analytics.volatility import dummies, log_volatility, range_pct

GROUPS = {
    "minutes": {"bar": 60, "horizons": (60, 300, 900, 1800, 3600), "windows": (60, 300, 900, 1800, 3600, 14400, 86400)},
    "hours": {"bar": 900, "horizons": (14400, 86400), "windows": (900, 3600, 14400, 86400, 259200)},
}
TREES = {86400: 100}  # nine months hold few independent days, so fewer trees; every other horizon uses 400
CALENDAR = ["hour_sin", "hour_cos", "hour2_sin", "hour2_cos", "week_sin", "week_cos", "weekend"]


def full_bars(coin_candles, bar, until):
    """Candles of one coin on an unbroken time grid."""
    g = coin_candles.set_index("start")[["high", "low", "close"]].sort_index()
    g = g.reindex(pd.date_range(g.index[0], until, freq=pd.Timedelta(seconds=bar)))
    close = g["close"].ffill()
    return pd.DataFrame({"high": g["high"].fillna(close), "low": g["low"].fillna(close), "close": close})


def build(candles, group):
    """One row per coin and bar close `time`. `past_<w>` looks back w seconds; `next_<h>` is the range of the h seconds after `time`."""
    bar, until, out = GROUPS[group]["bar"], candles["start"].max(), []
    for coin, g in candles.groupby("symbol"):
        b = full_bars(g, bar, until)
        x = {}
        for w in GROUPS[group]["windows"]:
            n, first = w // bar, b["close"].shift(w // bar)
            x[f"past_{w}"] = log_volatility(np.maximum(b["high"].rolling(n).max(), first), np.minimum(b["low"].rolling(n).min(), first))
            x[f"move_{w}"] = np.log(b["close"] / first) * 1e4
        for h in GROUPS[group]["horizons"]:
            n = h // bar
            x[f"next_{h}"] = log_volatility(np.maximum(b["high"].rolling(n).max().shift(-n), b["close"]), np.minimum(b["low"].rolling(n).min().shift(-n), b["close"]))
        x = pd.DataFrame(x).astype("float32")
        x.index = x.index + pd.Timedelta(seconds=bar)
        out.append(x.assign(symbol=coin).rename_axis("time").reset_index())
    data = pd.concat(out, ignore_index=True)
    for w in GROUPS[group]["windows"]:
        data[f"market_{w}"] = data.groupby("time")[f"past_{w}"].transform("mean")
    data = data.dropna(subset=[f"past_{GROUPS[group]['windows'][-1]}"]).reset_index(drop=True)
    hour, day = data["time"].dt.hour + data["time"].dt.minute / 60, data["time"].dt.dayofweek
    for name, angle in (("hour", hour / 24), ("hour2", hour / 12), ("week", day / 7)):
        data[f"{name}_sin"], data[f"{name}_cos"] = np.sin(2 * np.pi * angle), np.cos(2 * np.pi * angle)
    data["weekend"] = (day >= 5).astype(float)
    return data


def inputs(group):
    return [f"{kind}_{w}" for kind in ("past", "move", "market") for w in GROUPS[group]["windows"]] + CALENDAR


def matrix(data, group, coins):
    return np.c_[data[inputs(group)], dummies(data, coins[1:])]


def fit(train, group, horizon, coins):
    """One model per horizon, plus the thirds of each coin's own history that define low / medium / high."""
    target = train[f"next_{horizon}"]
    model = HistGradientBoostingRegressor(max_leaf_nodes=8, learning_rate=0.04, max_iter=TREES.get(horizon, 400), min_samples_leaf=40, l2_regularization=5,
                                          early_stopping=False, random_state=0).fit(matrix(train, group, coins), target)
    return {"model": model, "thirds": target.groupby(train["symbol"]).quantile([1 / 3, 2 / 3]).unstack().T.to_dict("list")}


def forecast(bundle, candles, group):
    """Forecast from every bar close in `candles`. `forecast` and `actual` are ranges in percent; `actual` is NaN while it is still unknown."""
    data, out = build(candles, group), []
    for h in GROUPS[group]["horizons"]:
        if h not in bundle["horizons"] or data.empty:
            continue
        part = bundle["horizons"][h]
        pred = part["model"].predict(matrix(data, group, bundle["coins"]))
        low, high = (data["symbol"].map({c: t[i] for c, t in part["thirds"].items()}).values for i in (0, 1))
        out.append(pd.DataFrame({"time": data["time"], "symbol": data["symbol"], "horizon": h, "forecast": range_pct(pred), "actual": range_pct(data[f"next_{h}"]),
                                 "level": np.where(pred < low, "low", np.where(pred > high, "high", "medium"))}))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()
