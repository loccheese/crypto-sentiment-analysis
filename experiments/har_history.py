"""HAR on nine months of Kraken candles: train January-June 2026, test July-September, then forecast December.

Kraken publishes quarterly ZIPs with every pair. This script reads only the 5 coins' files out of them over HTTP range
requests, and keeps them in data/.

Main model, HAR-GBDT: gradient-boosted decision trees on the HAR inputs, hour of day, market volatility, longer memory,
the same time on earlier days, recent returns and weekday. How it was chosen:
  1. inputs and tree settings were picked on January-June only (expanding-window CV error). Trading volume, extra short lags
     and other coins' volatility were tried too and dropped because they added almost nothing.
  2. July-September was scored after that choice, but an earlier version with fewer inputs had already been scored on it.
  3. December is a second check: train on January-September and compare with HAR trained on the few recent days.

Run from repo root, after har_volatility.py:
    .venv\\Scripts\\python experiments/har_history.py
"""
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import sys
import urllib.request
import zipfile

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

sys.path.insert(0, str(Path(__file__).resolve().parent))
import har_diagnostics as hd
import har_volatility as h
from analytics.volatility import FULL, GROUPS, build_inputs, fit_predict
from price_impact import holm_adjust

ZIP_URL = "https://assets.kraken.com/marketing/institutions/Kraken_OHLCVT_2026{}.zip"
QUARTERS = ("Q1", "Q2", "Q3")
FILE_PREFIX = {"BTC": ("XBTUSD", "BTCUSD"), "ETH": ("ETHUSD",), "SOL": ("SOLUSD",), "XRP": ("XRPUSD",), "HYPE": ("HYPEUSD",)}
TEST_START = pd.Timestamp("2026-07-01", tz="UTC")
HISTORY_END = pd.Timestamp("2026-10-01", tz="UTC")
MAIN, LINEAR, REFIT = "HAR-GBDT", "Linear, same inputs as HAR-GBDT", "HAR, refitted every week"


class RemoteFile(io.RawIOBase):
    """Read-only seekable view of a URL, so zipfile can pick single members without downloading the archive."""

    def __init__(self, url):
        self.url, self.pos, self.fetched = url, 0, 0
        with self._get("bytes=0-0") as r:
            self.size = int(r.headers["Content-Range"].split("/")[1])

    def _get(self, byte_range):
        req = urllib.request.Request(self.url, headers={"Range": byte_range, "User-Agent": "crypto-sentiment-analysis/1.0"})
        r = urllib.request.urlopen(req, timeout=60)
        if r.status != 206:
            r.close()
            raise SystemExit(f"{self.url} does not support partial downloads")
        return r

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=io.SEEK_SET):
        self.pos = offset + {io.SEEK_SET: 0, io.SEEK_CUR: self.pos, io.SEEK_END: self.size}[whence]
        return self.pos

    def readinto(self, buf):
        n = min(len(buf), self.size - self.pos)
        if n <= 0:
            return 0
        with self._get(f"bytes={self.pos}-{self.pos + n - 1}") as r:
            data = r.read()
        buf[:len(data)] = data
        self.pos += len(data)
        self.fetched += len(data)
        return len(data)


def load_history(path, interval):
    if not path.exists():
        frames = []
        for quarter in QUARTERS:
            remote = RemoteFile(ZIP_URL.format(quarter))
            with zipfile.ZipFile(io.BufferedReader(remote, 1 << 20)) as z:
                members = {Path(n).name.upper(): n for n in z.namelist()}
                for coin, prefixes in FILE_PREFIX.items():
                    name = next((members[f"{p}_{interval}.CSV"] for p in prefixes if f"{p}_{interval}.CSV" in members), None)
                    if name is None:
                        print(f"  {quarter}: no {interval}m file for {coin}")
                        continue
                    with z.open(name) as f:
                        frames.append(pd.read_csv(f, header=None, names=["ts", "open", "high", "low", "close", "volume", "trades"]).assign(symbol=coin))
            print(f"  {quarter} {interval}m: read {remote.fetched / 1e6:.0f} MB of a {remote.size / 1e6:,.0f} MB archive", flush=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.concat(frames).drop_duplicates(["symbol", "ts"]).to_csv(path, index=False)
    df = pd.read_csv(path)
    df["start"] = pd.to_datetime(df["ts"], unit="s", utc=True)
    return df[df["high"] > 0]


def refit_weekly(past, test, coins, step):
    week, pred = ((test["time"] - TEST_START) // pd.Timedelta(days=7)).values, np.empty(len(test))
    for k in np.unique(week):
        known = past[past["time"] + step <= TEST_START + pd.Timedelta(days=7 * int(k))]
        pred[week == k] = hd.predict("HAR", known, test[week == k], coins)
    return pred


def score(d, preds, average):
    y = d["target"].values
    err = {k: (y - p) ** 2 for k, p in preds.items()}
    return err, [{"model": k, "mae": round(float(np.abs(y - p).mean()), 4), "mse_reduction_vs_average": round(float(1 - err[k].sum() / err[average].sum()), 4)}
                 for k, p in preds.items()]


def compare(d, err, new, old):
    return {"new": new, "old": old, "mse_reduction": round(float(1 - err[new].sum() / err[old].sum()), 4), **hd.diebold_mariano(d["time"], err[new], err[old])}


def news_check(past, now, recent, news, news_end, cut, interval, coins):
    """Does news improve HAR-GBDT? Both ways train on the first 70% of the news period and are scored on the rest.

    correct errors: a linear correction of HAR-GBDT's own errors, with and without the news inputs.
    retrain trees: HAR-GBDT trained again with the recent rows, with and without the news inputs (missing before October).
    """
    step = pd.Timedelta(minutes=interval)
    data = now.merge(h.build_dataset(recent, news, interval)[["time", "symbol"] + h.NEWS], on=["time", "symbol"], how="left", validate="one_to_one")
    data = data[data["time"] + step <= news_end].reset_index(drop=True)
    data["error"] = data["target"] - fit_predict(past, data, coins)
    train, test = data[data["time"] <= cut - step], data[data["time"] >= cut]
    correction = LinearRegression().fit(train[h.NEWS], train["error"]).predict(test[h.NEWS])
    more = pd.concat([past, train])
    err = {"correct errors, no news": (test["error"] - train["error"].mean()) ** 2, "correct errors, news": (test["error"] - correction) ** 2,
           "retrain trees, no news": (test["target"] - fit_predict(more, test, coins)) ** 2,
           "retrain trees, news": (test["target"] - fit_predict(more, test, coins, FULL + h.NEWS)) ** 2}
    err = {k: e.values for k, e in err.items()}
    beta, cov = hd.ols(data["time"], np.c_[np.ones(len(data)), data[h.NEWS]], data["error"].values)
    return {"rows": {"train": len(train), "test": len(test), "test_rows_with_news": int((test["news_count"] > 0).sum())},
            "comparisons": [compare(test, err, f"{way}, news", f"{way}, no news") for way in ("correct errors", "retrain trees")],
            "all_rows_news_joint_p_value": round(hd.wald(beta[1:], cov[1:, 1:]), 4)}


def analyse(history, recent, news, news_end, interval):
    step = pd.Timedelta(minutes=interval)
    past, now = (build_inputs(c, interval).dropna(subset=["target"]) for c in (history, recent))
    past = past[past["time"] + step <= HISTORY_END]
    train, test = past[past["time"] + step <= TEST_START], past[past["time"] >= TEST_START]
    coins = sorted(past["symbol"].unique())
    average = lambda tr, d: d["symbol"].map(tr.groupby("symbol")["target"].mean()).values

    folds = hd.expanding_folds(train, step)
    cv_error = lambda predict: round(float(np.mean([((v["target"].values - predict(f, v)) ** 2).mean() for f, v in folds])), 5)
    cv = {n: cv_error(lambda f, v: hd.predict(n, f, v, coins)) for n in hd.VARIANTS}
    cv[LINEAR], cv[MAIN] = cv_error(lambda f, v: fit_predict(f, v, coins, trees=False)), cv_error(lambda f, v: fit_predict(f, v, coins))
    without = {g: round(cv_error(lambda f, v: fit_predict(f, v, coins, [c for c in FULL if c not in cols])) / cv[MAIN] - 1, 4) for g, cols in GROUPS.items()}

    preds = {"Coin average": average(train, test), "Same as last candle": test["vol_1"].values, "Average of last 6 candles": test["vol_6"].values,
             "HAR": hd.predict("HAR", train, test, coins), REFIT: refit_weekly(past, test, coins, step), LINEAR: fit_predict(train, test, coins, trees=False),
             "GBDT, basic inputs": hd.predict("GBDT, basic inputs", train, test, coins), MAIN: fit_predict(train, test, coins)}
    err, models = score(test, preds, "Coin average")
    simple = ["Coin average", "Same as last candle", "Average of last 6 candles"]
    pairs = [(MAIN, old) for old in preds if old != MAIN] + [("HAR", old) for old in simple]
    per_coin = {c: {old: round(float(1 - err[MAIN][of_coin].sum() / err[old][of_coin].sum()), 4) for old in ("Average of last 6 candles", "HAR")}
                for c in coins for of_coin in [test["symbol"].values == c]}
    fit = {"HAR": hd.predict("HAR", train, train, coins), MAIN: fit_predict(train, train, coins)}
    fit = {n: {"train_mse": round(float(((train["target"].values - p) ** 2).mean()), 4), "test_mse": round(float(err[n].mean()), 4)} for n, p in fit.items()}

    # December: same test period as har_volatility.py, plus everything after the news cut-off
    known = np.sort(now.loc[now["time"] + step <= news_end, "time"].unique())
    cut = pd.Timestamp(known[int(len(known) * h.TRAIN_SHARE)])
    short, dec = now[now["time"] <= cut - step], now[now["time"] >= cut]
    dec_preds = {"Average of recent days": average(short, dec), "Same as last candle": dec["vol_1"].values,
                 "HAR, recent days": hd.predict("HAR", short, dec, coins), "HAR, nine months": hd.predict("HAR", past, dec, coins),
                 f"{MAIN}, nine months": fit_predict(past, dec, coins)}
    dec_err, dec_models = score(dec, dec_preds, "Average of recent days")
    dec_pairs = [("HAR, nine months", "Average of recent days"), ("HAR, nine months", "HAR, recent days")]
    dec_pairs += [(f"{MAIN}, nine months", old) for old in ("Average of recent days", "HAR, recent days", "HAR, nine months")]
    return {
        "news_check": news_check(past, now, recent, news, news_end, cut, interval, coins),
        "rows": {"train": len(train), "test": len(test), "december": len(dec)},
        "periods": {"train": [str(train["time"].min()), str(train["time"].max())], "test": [str(test["time"].min()), str(test["time"].max())],
                    "december": [str(dec["time"].min()), str(dec["time"].max())]},
        "train_cv_mse": cv, "cv_error_increase_without_group": without, "main_model": MAIN, "train_and_test_error": fit,
        "test_models": models, "test_comparisons": [compare(test, err, *p) for p in pairs], "test_mse_reduction_per_coin": per_coin,
        "december_models": dec_models, "december_comparisons": [compare(dec, dec_err, *p) for p in dec_pairs],
    }


def main(db_path=h.q.DEFAULT_DB, evidence=h.EVIDENCE, data_dir=h.ROOT / "data"):
    conn = h.q.open_readonly_db(db_path)
    if conn is None:
        raise SystemExit(f"Missing {db_path}")
    news, news_end = h.load_news(conn)
    conn.close()
    results = {}
    for interval in (15, 60):
        history = load_history(data_dir / f"har_history_{interval}m.csv", interval)
        if interval == 60:  # training data for the dashboard forecast
            history[["symbol", "ts", "high", "low", "close"]].to_csv(evidence / "har_training_60m.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
        results[f"{interval}m"] = analyse(history, h.load_candles(evidence / f"har_candles_{interval}m.csv", interval), news, news_end, interval)
    tests = [c for r in results.values() for c in r["test_comparisons"] + r["december_comparisons"] + r["news_check"]["comparisons"]]
    adjusted = holm_adjust([(i, c["p_value"]) for i, c in enumerate(tests)])
    for i, c in enumerate(tests):
        c["p_value"], c["p_holm"] = round(c["p_value"], 5), adjusted[i]
    for name, r in results.items():
        print(f"\nRESULT {name}: {r['rows']}\n  training CV error {r['train_cv_mse']} \n  training CV error increase without each input group {r['cv_error_increase_without_group']}\n  train and test error {r['train_and_test_error']}")
        for title, part in (("July-September", "test"), ("December", "december")):
            print(f"  {title}: {' -> '.join(r['periods'][part])}")
            print(pd.DataFrame(r[f"{part}_models"]).to_string(index=False))
            for c in r[f"{part}_comparisons"]:
                print(f"    {c['new']} vs {c['old']}: {c['mse_reduction']:+.1%}, Diebold-Mariano p_holm={c['p_holm']:.4f}")
        print(f"  News on top of HAR-GBDT {r['news_check']['rows']}, joint p on all rows {r['news_check']['all_rows_news_joint_p_value']}")
        for c in r["news_check"]["comparisons"]:
            print(f"    {c['new']} vs without: {c['mse_reduction']:+.1%}, Diebold-Mariano p_holm={c['p_holm']:.4f}")
        print(f"  July-September, {r['main_model']} per coin {r['test_mse_reduction_per_coin']}")
    out = evidence / "har_history.json"
    out.write_text(json.dumps({"generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                               "source": [ZIP_URL.format(quarter) for quarter in QUARTERS], "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved -> {out}")
    return results


if __name__ == "__main__":
    main()
