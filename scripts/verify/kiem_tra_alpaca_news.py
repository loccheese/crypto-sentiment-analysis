"""Read-only check of Alpaca News access and seven-day coverage. Python stdlib only."""
import os, getpass, json, urllib.parse, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Read KEY=VALUE lines from the repo's .env; real environment variables win.
env_file = Path(__file__).resolve().parents[2] / ".env"
if env_file.exists():
    for line in env_file.read_text(encoding="utf-8-sig").splitlines():
        name, sep, value = line.strip().partition("=")
        if sep and name and not name.startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))

key =os.getenv("APCA_API_KEY_ID") or getpass.getpass("Alpaca API key ID: ")
secret = os.getenv("APCA_API_SECRET_KEY") or getpass.getpass("Alpaca secret key: ")
if not key or not secret:
    raise SystemExit("API key and secret are required.")
end = datetime.now(timezone.utc) - timedelta(minutes=15)
start = end - timedelta(days=7)
report = []
for coin in ("BTC", "ETH", "SOL", "XRP", "DOGE"):
    seen = {}
    token = None
    status = None
    truncated = False
    error = None
    for _ in range(5):
        params = {"symbols": coin + "USD", "start": start.isoformat(), "end": end.isoformat(), "limit": 50}
        if token:
            params["page_token"] = token
        req = urllib.request.Request("https://data.alpaca.markets/v1beta1/news?" + urllib.parse.urlencode(params), headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
        try:
            with urllib.request.urlopen(req, timeout=25) as res:
                status = res.status
                data = json.load(res)
            for article in data.get("news", []):
                if article.get("id") is not None:
                    seen[article["id"]] = article
            token = data.get("next_page_token")
            if not token:
                break
        except urllib.error.HTTPError as exc:
            status = exc.code
            error = "HTTP " + str(status)
            break
        except Exception as exc:
            error = type(exc).__name__
            break
    else:
        truncated = bool(token)
    valid = sum(bool(a.get("headline") and a.get("created_at") and a.get("url")) for a in seen.values())
    result = {"coin": coin, "http_status": status, "unique_articles": len(seen), "valid_metadata": valid, "more_pages": truncated, "error": error}
    report.append(result)
    print(result)
Path("alpaca_news_coverage.json").write_text(json.dumps({"start_utc": start.isoformat(), "end_utc": end.isoformat(), "results": report}, indent=2), encoding="utf-8")
print("Saved alpaca_news_coverage.json; no API credentials are saved.")
