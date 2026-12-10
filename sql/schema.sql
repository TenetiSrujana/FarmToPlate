-- FarmToPlate database (SQLite). Rebuilt on every load.

DROP TABLE IF EXISTS prices;
DROP TABLE IF EXISTS dim_commodity;
DROP TABLE IF EXISTS dim_market;
DROP TABLE IF EXISTS quality_log;

-- Fact table: one row = one vegetable variety, in one market, on one day
CREATE TABLE prices (
    date          TEXT NOT NULL,          -- YYYY-MM-DD
    state         TEXT,
    district      TEXT,
    market        TEXT,
    market_type   TEXT,                   -- 'APMC mandi' (wholesale) or 'Rythu Bazar' (farmer-to-consumer)
    commodity     TEXT NOT NULL,
    variety       TEXT,
    grade         TEXT,
    min_price     REAL,                   -- Rs per quintal (100 kg)
    max_price     REAL,
    modal_price   REAL NOT NULL,          -- most common trading price
    price_per_kg  REAL,
    spread        REAL,                   -- max - min: how unequal prices were that day
    year          INTEGER,
    month         INTEGER,
    month_name    TEXT,
    weekday       TEXT,
    season        TEXT,
    is_hyderabad  INTEGER
);
CREATE INDEX idx_prices_cdate ON prices (commodity, date);
CREATE INDEX idx_prices_market ON prices (market);

CREATE TABLE dim_commodity (commodity TEXT PRIMARY KEY, telugu TEXT, hindi TEXT);
CREATE TABLE dim_market (market TEXT, district TEXT, records INTEGER);

CREATE TABLE quality_log (
    step TEXT, rows_before INTEGER, rows_after INTEGER, rows_affected INTEGER, reason TEXT, run_at TEXT
);
