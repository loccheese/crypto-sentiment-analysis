"""Offline check of news_collector parsing and coin tagging. Run: python tests/test_news_collector.py"""
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src" / "news_collector"))
from collect import VALIDATOR, parse_feed, tag_coins

assert tag_coins("Bitcoin ETF approved") == ["BTC"]
assert tag_coins("Ethereum and Ether staking") == ["ETH"]
assert tag_coins("solar panels, Solana") == ["SOL"]          # 'solar' must not match SOL
assert tag_coins("either way, the ethos holds") == []        # 'either'/'ethos' must not match ETH
assert tag_coins("Ripple wins; DOGE up") == ["XRP", "DOGE"]
print("PASS coin tagging")

recs = parse_feed("fixture", (root / "fixtures" / "rss_sample.xml").read_bytes(), "2026-12-15T11:00:00.000000Z")
assert [r["news_key"] for r in recs] == ["fixture:abc-1", "fixture:https://example.org/doge-xrp"]
first = recs[0]
assert first["headline"] == "Bitcoin & Ether ETFs see record inflows"
assert first["summary"] == "Funds tracking BTC and ETH drew money."
assert first["symbols"] == ["BTC", "ETH"]
assert first["published_at"] == "2026-12-15T10:00:10.000000Z"  # +0700 converted to UTC
assert recs[1]["summary"] is None and recs[1]["symbols"] == ["XRP", "DOGE"]
for r in recs:
    VALIDATOR.validate(r)
print("PASS RSS parsing")

# tag feed: hint adds the coin even when the text never names it, and keeps the solar item
hinted = parse_feed("fixture", (root / "fixtures" / "rss_sample.xml").read_bytes(), "2026-12-15T11:00:00.000000Z", "SOL")
assert [r["symbols"] for r in hinted] == [["BTC", "ETH", "SOL"], ["SOL"], ["SOL", "XRP", "DOGE"]]
print("PASS tag-feed hint")

# same article in two feeds of one pass -> written once, with both coins
import tempfile
import collect
xml = (root / "fixtures" / "rss_sample.xml").read_bytes()
collect.fetch = lambda url: xml
collect.FEEDS = [("fixture", "a", None), ("fixture", "b", "SOL")]
with tempfile.TemporaryDirectory() as tmp:
    collect.OUT = Path(tmp) / "news_raw.jsonl"
    seen = set()
    collect.poll_once(seen)
    collect.poll_once(seen)  # second pass must add nothing
    rows = [json.loads(l) for l in collect.OUT.read_text(encoding="utf-8").splitlines()]
assert {r["news_key"]: r["symbols"] for r in rows} == {
    "fixture:abc-1": ["BTC", "ETH", "SOL"],
    "fixture:https://example.org/solar": ["SOL"],
    "fixture:https://example.org/doge-xrp": ["SOL", "XRP", "DOGE"],
}
print("PASS merge across feeds")
