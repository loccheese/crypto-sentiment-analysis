"""Train and test the "any moment" volatility forecasts of the dashboard: 1, 5, 15, 30 minutes, 1 hour, 4 hours and 1 day ahead.

Data: Kraken 1-minute candles (up to 1 hour ahead) and 15-minute candles (longer), January-September 2026, downloaded once
from the public archives and kept in data/. Trained on January-June, tested on July-September; test windows of one coin never overlap.
Settings are those of HAR-GBDT in har_history.py. For 4 hours and 1 day, the 3-day memory and the smaller 1-day model were chosen
inside the training period (trained on January-April, scored on May-June).

Run from repo root (about 5 minutes, needs internet the first time):
    .venv\\Scripts\\python experiments/train_volatility_now.py
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.linear_model import LinearRegression

sys.path.insert(0, str(Path(__file__).resolve().parent))
import har_diagnostics as hd
import har_history as hh
from analytics import volatility_now as vn
from analytics.volatility import dummies
from price_impact import holm_adjust

MODEL_PATH = hh.h.ROOT / "src" / "analytics" / "volatility_now.joblib"
TRAIN_ROWS, TEST_STEPS = 300_000, 20_000


def train_group(candles, group, test_start):
    data, bar = vn.build(candles, group), vn.GROUPS[group]["bar"]
    coins, past = sorted(data["symbol"].unique()), [f"past_{w}" for w in vn.GROUPS[group]["windows"]]
    models, results = {}, {}
    for h in vn.GROUPS[group]["horizons"]:
        target = f"next_{h}"
        train = data[data["time"] + pd.Timedelta(seconds=h) <= test_start].dropna(subset=[target])
        train = train.sample(min(TRAIN_ROWS, len(train)), random_state=0)
        test = data[data["time"] >= test_start]
        number = (test["time"] - test_start) // pd.Timedelta(seconds=bar)
        step = max(h // bar + 1, int(np.ceil(number.max() / TEST_STEPS)))  # +1 so tests start at every minute of the hour
        test = test[number % step == 0].dropna(subset=[target])
        models[h] = vn.fit(train, group, h, coins)
        linear = lambda d: np.c_[d[past], dummies(d, coins[1:])]
        preds = {"HAR-GBDT": models[h]["model"].predict(vn.matrix(test, group, coins)),
                 "HAR (linear)": LinearRegression().fit(linear(train), train[target]).predict(linear(test)),
                 "Repeat the last window": test[f"past_{h}"].values, "Coin average": test["symbol"].map(train.groupby("symbol")[target].mean()).values}
        err = {n: (test[target].values - p) ** 2 for n, p in preds.items()}
        results[h] = {"train_rows": len(train), "test_rows": len(test), "test_start": str(test["time"].min()), "test_end": str(test["time"].max()),
                      "share_without_price_change": round(float((test[target] == 0).mean()), 4),
                      "comparisons": [{"new": "HAR-GBDT", "old": n, "mse_reduction": round(float(1 - err["HAR-GBDT"].sum() / err[n].sum()), 4),
                                       "p_value": hd.diebold_mariano(test["time"], err["HAR-GBDT"], err[n])["p_value"]} for n in list(err)[1:]]}
        print(f"  {h // 60:>4} min ahead: " + ", ".join(f"{c['mse_reduction']:+.1%} vs {c['old']}" for c in results[h]["comparisons"]), flush=True)
    return coins, models, results


def main(data_dir=hh.h.ROOT / "data", evidence=hh.h.EVIDENCE, model_path=MODEL_PATH):
    bundle, results = {"sklearn": sklearn.__version__, "horizons": {}}, {}
    for group, interval in (("minutes", 1), ("hours", 15)):
        print(f"{group}: loading data", flush=True)
        bundle["coins"], models, part = train_group(hh.load_history(data_dir / f"har_history_{interval}m.csv", interval), group, hh.TEST_START)
        bundle["horizons"].update(models)
        results.update(part)
    tests = [c for r in results.values() for c in r["comparisons"]]
    adjusted = holm_adjust([(i, c["p_value"]) for i, c in enumerate(tests)])
    for i, c in enumerate(tests):
        c["p_holm"] = adjusted[i]
    joblib.dump(bundle, model_path, compress=3)
    payload = {"generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"), "results": results}
    (evidence / "volatility_now.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"RESULT saved -> {model_path} and {evidence / 'volatility_now.json'}")


if __name__ == "__main__":
    main()
