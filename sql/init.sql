PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS candles (
 symbol TEXT NOT NULL, minute_start_utc TEXT NOT NULL,
 open TEXT NOT NULL, high TEXT NOT NULL, low TEXT NOT NULL, close TEXT NOT NULL,
 volume TEXT NOT NULL, trade_count INTEGER NOT NULL CHECK(trade_count>0),
 PRIMARY KEY(symbol,minute_start_utc)
);
CREATE TABLE IF NOT EXISTS candles_1s (
 symbol TEXT NOT NULL, window_start_utc TEXT NOT NULL,
 open TEXT NOT NULL, high TEXT NOT NULL, low TEXT NOT NULL, close TEXT NOT NULL,
 volume TEXT NOT NULL, trade_count INTEGER NOT NULL CHECK(trade_count>0),
 PRIMARY KEY(symbol,window_start_utc)
);
CREATE TABLE IF NOT EXISTS candles_5s (
 symbol TEXT NOT NULL, window_start_utc TEXT NOT NULL,
 open TEXT NOT NULL, high TEXT NOT NULL, low TEXT NOT NULL, close TEXT NOT NULL,
 volume TEXT NOT NULL, trade_count INTEGER NOT NULL CHECK(trade_count>0),
 PRIMARY KEY(symbol,window_start_utc)
);
CREATE TABLE IF NOT EXISTS news (
 news_key TEXT PRIMARY KEY, source TEXT NOT NULL, headline TEXT NOT NULL, summary TEXT,
 url TEXT NOT NULL, published_at TEXT NOT NULL, updated_at TEXT NOT NULL, received_at TEXT NOT NULL,
 label TEXT NOT NULL CHECK(label IN ('positive','neutral','negative')),
 p_positive REAL NOT NULL, p_neutral REAL NOT NULL, p_negative REAL NOT NULL,
 model_id TEXT NOT NULL, scored_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS news_symbols (
 news_key TEXT NOT NULL REFERENCES news(news_key) ON DELETE CASCADE,
 symbol TEXT NOT NULL, PRIMARY KEY(news_key,symbol)
);
CREATE INDEX IF NOT EXISTS news_by_time ON news(published_at);
CREATE INDEX IF NOT EXISTS news_by_coin ON news_symbols(symbol,news_key);
