"""HAR-GBDT: forecast of how much a coin will move in the next candle. Shared by experiments/har_*.py and the dashboard.

Volatility is log Parkinson volatility (from the candle's high and low). Every input is known when the candle closes at `time`.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression

PARKINSON = np.sqrt(4 * np.log(2))
HAR = ["vol_1", "vol_6", "vol_24"]
HOUR = ["sin_1", "cos_1", "sin_2", "cos_2"]
GROUPS = {"longer memory": ["vol_168", "vol_4d"], "same time on earlier days": ["same_time_1d", "same_time_3d"],
          "recent returns": ["ret_1", "ret_6", "abs_ret", "drop"], "weekday": ["week_sin", "week_cos", "weekend"]}
FULL = HAR + HOUR + ["market"] + sum(GROUPS.values(), [])


def log_volatility(high, low):
    return np.log(np.log(high / low) / PARKINSON * 1e4 + 1)  # basis points


def range_pct(log_vol):
    """The high-low range, in percent, that corresponds to a log volatility."""
    return (np.exp((np.exp(log_vol) - 1) / 1e4 * PARKINSON) - 1) * 100


def har_inputs(coin_candles, step):
    """Inputs of one coin indexed by candle close; `target` is the next candle, still unknown on the newest row."""
    g = coin_candles.set_index("start").sort_index().asfreq(step)  # missing candles stay NaN
    v = log_volatility(g["high"], g["low"])
    x = pd.DataFrame({"vol_1": v, "vol_6": v.rolling(6).mean(), "vol_24": v.rolling(24).mean(), "target": v.shift(-1)})
    x.index = x.index + step
    return x


def add_hour_and_market(data):
    data = data.copy()
    hour = data["time"].dt.hour + data["time"].dt.minute / 60
    for k in (1, 2):
        data[f"sin_{k}"], data[f"cos_{k}"] = np.sin(2 * np.pi * k * hour / 24), np.cos(2 * np.pi * k * hour / 24)
    data["market"] = data.groupby("time")["vol_1"].transform("mean")
    return data


def build_inputs(candles, interval):
    """All HAR-GBDT inputs, one row per coin and candle close. Rows without 24 complete candles are dropped."""
    step, day, out = pd.Timedelta(minutes=interval), 1440 // interval, []
    for coin, g in candles.groupby("symbol"):
        x = har_inputs(g, step)
        v, close = x["vol_1"], g.set_index("start").sort_index().asfreq(step)["close"]
        ret = pd.Series((np.log(close / close.shift(1)) * 1e4).values, index=x.index)
        same = [v.shift(k * day - 1) for k in (1, 2, 3)]  # the target candle's time of day, 1-3 days earlier
        x["vol_168"], x["vol_4d"] = v.rolling(168, min_periods=1).mean(), v.rolling(4 * day, min_periods=1).mean()
        x["same_time_1d"], x["same_time_3d"] = same[0].fillna(x["vol_24"]), pd.concat(same, axis=1).mean(axis=1).fillna(x["vol_24"])
        x["ret_1"], x["ret_6"], x["abs_ret"], x["drop"] = ret, ret.rolling(6).sum(), np.log(ret.abs() + 1), np.minimum(ret, 0)
        out.append(x.assign(symbol=coin))
    data = pd.concat(out).dropna(subset=HAR).rename_axis("time").reset_index().sort_values(["time", "symbol"], ignore_index=True)
    data = add_hour_and_market(data)
    weekday = data["time"].dt.dayofweek
    data["week_sin"], data["week_cos"], data["weekend"] = np.sin(2 * np.pi * weekday / 7), np.cos(2 * np.pi * weekday / 7), (weekday >= 5).astype(float)
    return data


def dummies(d, coins):
    return np.column_stack([(d["symbol"] == c).astype(float) for c in coins])


def fit_predict(train, new, coins, cols=FULL, trees=True):
    """HAR-GBDT, or a linear model on the same inputs when `trees` is off."""
    model = HistGradientBoostingRegressor(max_leaf_nodes=8, learning_rate=0.04, max_iter=400, min_samples_leaf=40, l2_regularization=5,
                                          early_stopping=False, random_state=0) if trees else LinearRegression()
    x = lambda d: np.c_[d[cols], dummies(d, coins[1:])]
    return model.fit(x(train), train["target"]).predict(x(new))


def forecast_recent(history, recent, interval=60):
    """Train on `history` and forecast the candle after every row of `recent`.

    Returns symbol, start of the forecast candle, forecast and actual range in percent (actual is NaN for the newest candle),
    the last candle and the last 24, and `level`: low / normal / high against the thirds of that coin's own history.
    """
    past, now = build_inputs(history, interval).dropna(subset=["target"]), build_inputs(recent, interval)
    pred = fit_predict(past, now, sorted(past["symbol"].unique()))
    low, high = (now["symbol"].map(past.groupby("symbol")["target"].quantile(p)).values for p in (1 / 3, 2 / 3))
    return pd.DataFrame({"symbol": now["symbol"], "start": now["time"], "forecast": range_pct(pred), "actual": range_pct(now["target"]),
                         "last": range_pct(now["vol_1"]), "last_24": range_pct(now["vol_24"]),
                         "level": np.where(pred < low, "low", np.where(pred > high, "high", "normal"))})
