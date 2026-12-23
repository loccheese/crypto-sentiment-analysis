"""Extra checks for the HAR volatility model: significance, calibration, leftovers, unseen data and richer variants.

Uses the candles saved by har_volatility.py. Variants are ranked on training data only (expanding window), so neither the
test period nor the unseen period takes part in choosing them.

Run from repo root, after har_volatility.py:
    .venv\\Scripts\\python experiments/har_diagnostics.py
"""
from datetime import datetime, timezone
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression

sys.path.insert(0, str(Path(__file__).resolve().parent))
import har_volatility as h
from analytics.volatility import HOUR, add_hour_and_market, dummies
from price_impact import holm_adjust

LAG = 24  # candles of autocorrelation allowed for in every standard error
VARIANTS = {"HAR": h.HAR, "HAR + hour of day": h.HAR + HOUR, "HAR + market": h.HAR + ["market"],
            "HAR + hour + market": h.HAR + HOUR + ["market"], "GBDT, basic inputs": h.HAR + HOUR + ["market"]}


def long_run_cov(scores):
    """Newey-West sum of outer products; rows are time steps, so coins at the same time may be correlated."""
    s = scores.T @ scores
    for lag in range(1, min(LAG, len(scores) - 1) + 1):
        g = scores[lag:].T @ scores[:-lag]
        s += (1 - lag / (LAG + 1)) * (g + g.T)
    return s


def diebold_mariano(times, err_new, err_old):
    """Two-sided test that both forecasts have the same squared error; positive statistic favours `new`."""
    d = pd.Series(err_old - err_new).groupby(np.asarray(times)).mean().values
    n = len(d)
    stat = d.mean() / np.sqrt(long_run_cov((d - d.mean())[:, None])[0, 0]) * n
    return {"statistic": round(float(stat), 3), "p_value": float(2 * stats.t.sf(abs(stat), n - 1)), "time_steps": n}


def ols(times, x, y):
    beta = np.linalg.lstsq(x, y, rcond=None)[0]
    scores = pd.DataFrame(x * (y - x @ beta)[:, None]).groupby(np.asarray(times)).sum().values
    inv = np.linalg.inv(x.T @ x)
    return beta, inv @ long_run_cov(scores) @ inv


def wald(diff, cov):
    return float(stats.chi2.sf(diff @ np.linalg.solve(cov, diff), len(diff)))


def predict(name, train, new, coins):
    cols = VARIANTS[name]
    model = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=150, min_samples_leaf=40, random_state=0) \
        if name == "GBDT, basic inputs" else LinearRegression()
    x = lambda d: np.c_[d[cols], dummies(d, coins[1:])]
    return model.fit(x(train), train["target"]).predict(x(new))


def ljung_box(resid, lags=24):
    r = resid - resid.mean()
    n, rho = len(r), np.array([(r[k:] * r[:-k]).sum() for k in range(1, lags + 1)]) / (r ** 2).sum()
    return float(stats.chi2.sf(n * (n + 2) * (rho ** 2 / (n - np.arange(1, lags + 1))).sum(), lags))


def expanding_folds(train, step):
    folds, t = [], np.sort(train["time"].unique())
    for a, b in ((0.4, 0.55), (0.55, 0.7), (0.7, 0.85), (0.85, 1.0)):
        lo, hi = pd.Timestamp(t[int(len(t) * a)]), pd.Timestamp(t[min(int(len(t) * b), len(t) - 1)])
        folds.append((train[train["time"] <= lo - step], train[(train["time"] >= lo) & (train["time"] < hi)]))
    return folds


def diagnose(data, news_end, interval):
    step = pd.Timedelta(minutes=interval)
    data = add_hour_and_market(data)
    known, unseen = data[data["time"] + step <= news_end], data[data["time"] + step > news_end]
    times = np.sort(known["time"].unique())
    cut = pd.Timestamp(times[int(len(times) * h.TRAIN_SHARE)])  # same split as har_volatility.evaluate
    train, test = known[known["time"] <= cut - step], known[known["time"] >= cut]
    coins = sorted(data["symbol"].unique())
    mean = train.groupby("symbol")["target"].mean()

    def errors(d):
        y = d["target"].values
        x = lambda z: np.c_[z[h.HAR + h.NEWS], dummies(z, coins[1:])]
        news_pred = LinearRegression().fit(x(train), train["target"]).predict(x(d))
        har = predict("HAR", train, d, coins)
        return {"Coin average": (y - d["symbol"].map(mean).values) ** 2, "Same as last candle": (y - d["vol_1"].values) ** 2,
                "HAR": (y - har) ** 2, "HAR + news": (y - news_pred) ** 2}, har

    err, har = errors(test)
    pairs = [("HAR", "Coin average"), ("HAR", "Same as last candle"), ("HAR + news", "HAR")]
    dm = [{"new": a, "old": b, **diebold_mariano(test["time"], err[a], err[b])} for a, b in pairs]
    err_u, _ = errors(unseen)

    beta, cov = ols(train["time"], np.c_[train[h.HAR + h.NEWS], dummies(train, coins)], train["target"].values)
    k = len(h.HAR)
    names = h.HAR + h.NEWS
    coefs = {n: {"coef": round(float(beta[i]), 4), "p_value": round(float(2 * stats.norm.sf(abs(beta[i]) / np.sqrt(cov[i, i]))), 4)} for i, n in enumerate(names)}

    mz, mz_cov = ols(test["time"], np.c_[np.ones(len(test)), har], test["target"].values)
    resid = test["target"].values - har

    folds = expanding_folds(train, step)
    r2 = lambda name, d: round(float(1 - ((d["target"].values - predict(name, train, d, coins)) ** 2).sum()
                                     / ((d["target"].values - d["symbol"].map(mean).values) ** 2).sum()), 4)
    variants = [{"variant": n, "train_cv_mse": round(float(np.mean([((v["target"].values - predict(n, f, v, coins)) ** 2).mean() for f, v in folds])), 4),
                 "test_r2": r2(n, test), "unseen_r2": r2(n, unseen)} for n in VARIANTS]
    return {
        "diebold_mariano": dm,
        "unseen_period": {"start": str(unseen["time"].min()), "end": str(unseen["time"].max()), "rows": len(unseen),
                          "mse_reduction_vs_coin_average": round(float(1 - err_u["HAR"].sum() / err_u["Coin average"].sum()), 4),
                          "mse_reduction_vs_last_candle": round(float(1 - err_u["HAR"].sum() / err_u["Same as last candle"].sum()), 4)},
        "coefficients": coefs, "news_joint_p_value": round(wald(beta[k:k + len(h.NEWS)], cov[k:k + len(h.NEWS), k:k + len(h.NEWS)]), 4),
        "calibration": {"intercept": round(float(mz[0]), 3), "slope": round(float(mz[1]), 3), "p_value_perfect": round(wald(mz - [0, 1], mz_cov), 4)},
        "residual_autocorrelation_p": {c: round(ljung_box(resid[test["symbol"].values == c]), 4) for c in coins},
        "variants": variants, "best_on_training_data": min(variants, key=lambda v: v["train_cv_mse"])["variant"],
    }


def main(db_path=h.q.DEFAULT_DB, evidence=h.EVIDENCE):
    conn = h.q.open_readonly_db(db_path)
    if conn is None:
        raise SystemExit(f"Missing {db_path}")
    try:
        news, news_end = h.load_news(conn)
    finally:
        conn.close()
    results = {}
    for interval in (60, 15):
        path = evidence / f"har_candles_{interval}m.csv"
        if not path.exists():
            raise SystemExit(f"Missing {path}. Run har_volatility.py first.")
        results[f"{interval}m"] = diagnose(h.build_dataset(h.load_candles(path, interval), news, interval), news_end, interval)
    tests = [d for r in results.values() for d in r["diebold_mariano"]]
    adjusted = holm_adjust([(i, d["p_value"]) for i, d in enumerate(tests)])
    for i, d in enumerate(tests):
        d["p_value"], d["p_holm"] = round(d["p_value"], 5), adjusted[i]
    for name, r in results.items():
        print(f"\nRESULT {name}")
        for d in r["diebold_mariano"]:
            print(f"  Diebold-Mariano {d['new']} vs {d['old']}: stat={d['statistic']:+.2f} p={d['p_value']:.4f} p_holm={d['p_holm']:.4f}")
        print(f"  Unseen {r['unseen_period']}")
        print(f"  Coefficients {r['coefficients']} | news jointly p={r['news_joint_p_value']}")
        print(f"  Calibration {r['calibration']} | residual autocorrelation p {r['residual_autocorrelation_p']}")
        print(pd.DataFrame(r["variants"]).to_string(index=False))
    out = evidence / "har_diagnostics.json"
    out.write_text(json.dumps({"generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"), "newey_west_lags": LAG,
                               "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved -> {out}")
    return results


if __name__ == "__main__":
    main()
