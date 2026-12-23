"""HAR volatility forecast for 5 coins, with and without FinBERT news features.

Target: log Parkinson volatility (from high/low) of the next candle. HAR inputs: the same measure for the last candle
and averaged over the last 6 and 24 candles. News inputs: number of articles and mean net sentiment, last 6 hours.
Two candle sizes, chosen before seeing any result:
  60 min (about 30 days)  - main check of HAR itself
  15 min (about 7.5 days) - main check of the news features, because RSS coverage is only dense from mid December

Run from repo root (needs data/app.db; downloads the candles once and keeps them in docs/evidence):
    .venv\\Scripts\\python experiments/har_volatility.py
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src" / "price_collector"), str(ROOT / "src" / "dashboard")]
import backfill_ohlc
import queries as q
from analytics.volatility import HAR, har_inputs

EVIDENCE = ROOT / "docs" / "evidence"
NEWS = ["news_count", "news_sentiment"]
TRAIN_SHARE = 0.7


def load_candles(path, interval):
    if not path.exists():  # Kraken only serves the latest 720 candles, so the first download is kept
        rows = [r for coin, pair in backfill_ohlc.PAIRS for r in backfill_ohlc.fetch_pair_ohlc(coin, pair, interval=interval)]
        pd.DataFrame(rows)[["symbol", "minute_start_utc", "open", "high", "low", "close", "volume"]].to_csv(path, index=False)
        print(f"downloaded {len(rows)} candles -> {path}")
    df = pd.read_csv(path)
    df["start"] = pd.to_datetime(df["minute_start_utc"], utc=True)
    return df


def load_news(conn):
    """Text-verified (coin, time, net sentiment) rows and the moment news collection ended."""
    frames = [q.fetch_news(conn, coin, lookback_minutes=60 * 24 * 60, now_utc=END_OF_DATA, limit=5000).assign(symbol=coin) for coin in q.COINS]
    news = pd.concat([f for f in frames if not f.empty])
    news = news[news["coin_in_text"].astype(bool)]
    end = pd.to_datetime(conn.execute("SELECT MAX(received_at) FROM news").fetchone()[0], utc=True)
    return pd.DataFrame({"symbol": news["symbol"], "time": pd.to_datetime(news["published_at"], utc=True), "net": news["net_sentiment"]}), end


def build_dataset(candles, news, interval):
    """One row per coin and candle close `t`: inputs use only candles closed and news published by `t`."""
    step = pd.Timedelta(minutes=interval)
    out = []
    for coin, g in candles.groupby("symbol"):
        x = har_inputs(g, step)
        mine = news[news["symbol"] == coin]
        window = [mine[(mine["time"] <= t) & (mine["time"] > t - pd.Timedelta(hours=6))]["net"] for t in x.index] if len(mine) else [[]] * len(x)
        x["news_count"] = [np.log1p(len(w)) for w in window]
        x["news_sentiment"] = [w.mean() if len(w) else 0.0 for w in window]
        out.append(x.assign(symbol=coin))
    return pd.concat(out).dropna().rename_axis("time").reset_index().sort_values(["time", "symbol"], ignore_index=True)


def evaluate(data, interval):
    times = np.sort(data["time"].unique())
    cut = pd.Timestamp(times[int(len(times) * TRAIN_SHARE)])
    train = data[data["time"] <= cut - pd.Timedelta(minutes=interval)]  # training targets end before the test starts
    test = data[data["time"] >= cut].copy()
    coins = sorted(data["symbol"].unique())

    def fit(cols):
        design = lambda d: np.c_[d[cols], np.array([d["symbol"] == c for c in coins[1:]], dtype=float).T]
        model = LinearRegression().fit(design(train), train["target"])
        resid = train["target"] - model.predict(design(train))
        r2_train = 1 - (resid ** 2).sum() / ((train["target"] - train.groupby("symbol")["target"].transform("mean")) ** 2).sum()
        return model.predict(design(test)), dict(zip(cols, model.coef_[:len(cols)].round(4).tolist())), round(float(r2_train), 4)

    har, har_coef, har_r2_train = fit(HAR)
    har_news, news_coef, news_r2_train = fit(HAR + NEWS)
    preds = {"Coin average": test["symbol"].map(train.groupby("symbol")["target"].mean()).values,
             "Same as last candle": test["vol_1"].values, "HAR": har, "HAR + news": har_news}
    y = test["target"].values
    err = {k: (y - p) ** 2 for k, p in preds.items()}
    models = [{"model": k, "mae": round(float(np.abs(y - p).mean()), 4), "rmse": round(float(np.sqrt(err[k].mean())), 4),
               "r2_vs_coin_average": round(float(1 - err[k].sum() / err["Coin average"].sum()), 4)} for k, p in preds.items()]

    def compare(new, old):  # bootstrap whole 6-hour blocks of all coins together: coins move together and errors cluster
        blocks = pd.DataFrame({"b": test["time"].dt.floor("6h"), "new": err[new], "old": err[old]}).groupby("b").sum().values
        idx = np.random.default_rng(2026).integers(0, len(blocks), (10000, len(blocks)))
        s = blocks[idx].sum(axis=1)
        lo, hi = np.percentile(1 - s[:, 0] / s[:, 1], [2.5, 97.5])
        return {"new": new, "old": old, "mse_reduction": round(float(1 - err[new].sum() / err[old].sum()), 4),
                "ci95": [round(float(lo), 4), round(float(hi), 4)], "blocks": len(blocks), "clear_improvement": bool(lo > 0)}

    return {
        "interval_minutes": interval, "rows": len(data), "train": len(train), "test": len(test),
        "train_start": str(train["time"].min()), "test_start": str(cut), "test_end": str(test["time"].max()),
        "test_rows_with_news": int((test["news_count"] > 0).sum()), "models": models,
        "comparisons": [compare("HAR", "Coin average"), compare("HAR", "Same as last candle"), compare("HAR + news", "HAR")],
        "r2_on_training_data": {"HAR": har_r2_train, "HAR + news": news_r2_train},  # far above the test score = overfitting
        "har_coefficients": har_coef, "har_news_coefficients": news_coef,
    }, test.assign(har=har)


def plot(test, path):
    fig, axes = plt.subplots(2, 1, figsize=(10, 6), dpi=150, sharex=True)
    for ax, coin in zip(axes, ("BTC", "ETH")):
        t = test[test["symbol"] == coin]
        ax.plot(t["time"], np.exp(t["target"]) - 1, color="#94a3b8", lw=1, label="Thực tế")
        ax.plot(t["time"], np.exp(t["har"]) - 1, color="#dc2626", lw=1.6, label="HAR dự báo")
        ax.set_title(coin, loc="left", fontsize=11)
        ax.set_ylabel("Biến động (điểm cơ bản)")
        ax.grid(alpha=0.25)
    axes[0].legend(frameon=False, ncol=2, loc="upper right")
    fig.suptitle("Biến động của giờ kế tiếp: thực tế và dự báo HAR (giai đoạn kiểm tra)")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


END_OF_DATA = datetime(2026, 12, 23, tzinfo=timezone.utc)


def main(db_path=q.DEFAULT_DB, evidence=EVIDENCE):
    conn = q.open_readonly_db(db_path)
    if conn is None:
        raise SystemExit(f"Missing {db_path}")
    try:
        news, news_end = load_news(conn)
    finally:
        conn.close()
    results = {}
    for interval in (60, 15):
        candles = load_candles(evidence / f"har_candles_{interval}m.csv", interval)
        data = build_dataset(candles, news, interval)
        data = data[data["time"] + pd.Timedelta(minutes=interval) <= news_end]  # later candles would wrongly look news-free
        results[f"{interval}m"], test = evaluate(data, interval)
        if interval == 60:
            plot(test, evidence / "har_volatility.png")
        r = results[f"{interval}m"]
        print(f"\nRESULT {interval}m: train={r['train']} test={r['test']} ({r['test_start']} -> {r['test_end']}), test rows with news={r['test_rows_with_news']}")
        print(pd.DataFrame(r["models"]).to_string(index=False))
        print(f"  R2 on training data: {r['r2_on_training_data']}")
        for c in r["comparisons"]:
            print(f"  {c['new']} vs {c['old']}: {c['mse_reduction']:+.1%} squared error reduction, 95% CI [{c['ci95'][0]:+.1%}, {c['ci95'][1]:+.1%}]")
    out = evidence / "har_volatility.json"
    out.write_text(json.dumps({"generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"), "news_end_utc": str(news_end),
                               "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved -> {out}")
    return results


if __name__ == "__main__":
    main()
