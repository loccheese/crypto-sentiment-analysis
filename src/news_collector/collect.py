"""Poll crypto news RSS feeds and append new items to data/news_raw.jsonl (contract: news_raw).

Run from the repo root:  python src/news_collector/collect.py         (loop every 3 min)
                         python src/news_collector/collect.py --once  (one pass, for testing)
"""
import html, json, re, sys, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "news_raw.jsonl"
POLL_SECONDS = 180
FEEDS = {
    "coindesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "cointelegraph": "https://cointelegraph.com/rss",
    "decrypt": "https://decrypt.co/feed",
    "theblock": "https://www.theblock.co/rss.xml",
}
COINS = {  # whole-word, case-insensitive
    "BTC": r"bitcoin|btc",
    "ETH": r"ethereum|ether|eth",
    "SOL": r"solana|sol",
    "XRP": r"xrp|ripple",
    "DOGE": r"dogecoin|doge",
}
COIN_RE = {coin: re.compile(rf"\b(?:{words})\b", re.I) for coin, words in COINS.items()}
VALIDATOR = Draft202012Validator(json.loads((ROOT / "contracts" / "news_raw.schema.json").read_text(encoding="utf-8")),
                                 format_checker=FormatChecker())


def utc(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def tag_coins(text):
    return [coin for coin, rx in COIN_RE.items() if rx.search(text)]


def clean(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()


def parse_feed(source, xml_bytes, received_at):
    """RSS 2.0 <item>s -> news_raw records; items naming none of the 5 coins are dropped."""
    # shortcut: RSS 2.0 only, add Atom <entry> parsing if a feed ever switches format
    records = []
    for item in ET.fromstring(xml_bytes).iter("item"):
        headline = clean(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        pub = item.findtext("pubDate")
        if not headline or not link or not pub:
            continue
        summary = clean(item.findtext("description")) or None
        symbols = tag_coins(f"{headline} {summary or ''}")
        if not symbols:
            continue
        published = utc(parsedate_to_datetime(pub))
        records.append({
            "schema_version": 1, "source": source,
            "news_key": f"{source}:{(item.findtext('guid') or link).strip()}",
            "symbols": symbols, "headline": headline, "summary": summary, "url": link,
            "published_at": published, "updated_at": published,  # RSS has no separate update time
            "received_at": received_at,
        })
    return records


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "crypto-sentiment-analysis/1.0 (student project)"})
    with urllib.request.urlopen(req, timeout=20) as res:
        return res.read()


def load_seen():
    seen = set()
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            try:
                seen.add(json.loads(line)["news_key"])
            except (ValueError, KeyError):  # half-written last line after a crash
                pass
    return seen


def poll_once(seen):
    received_at = utc(datetime.now(timezone.utc))
    new = 0
    OUT.parent.mkdir(exist_ok=True)
    with OUT.open("a", encoding="utf-8") as out:
        for source, url in FEEDS.items():
            try:
                records = parse_feed(source, fetch(url), received_at)
            except Exception as exc:  # one bad feed must not stop the others
                print(f"[{received_at}] {source}: {type(exc).__name__}: {exc}", file=sys.stderr)
                continue
            for rec in records:
                if rec["news_key"] in seen:
                    continue
                errors = list(VALIDATOR.iter_errors(rec))
                if errors:
                    print(f"[{received_at}] {source}: invalid record skipped: {errors[0].message}", file=sys.stderr)
                    continue
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                out.flush()
                seen.add(rec["news_key"])
                new += 1
    print(f"[{received_at}] +{new} new, {len(seen)} total -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    seen = load_seen()
    while True:
        poll_once(seen)
        if "--once" in sys.argv:
            break
        time.sleep(POLL_SECONDS)
