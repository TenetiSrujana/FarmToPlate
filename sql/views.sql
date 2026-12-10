-- Reusable SQL views. They use CTEs, GROUP BY, window functions (LAG, AVG OVER, RANK)
-- and CASE, so the website and Excel report read finished numbers straight from SQL.

DROP VIEW IF EXISTS v_daily;
DROP VIEW IF EXISTS v_daily_trend;
DROP VIEW IF EXISTS v_monthly;
DROP VIEW IF EXISTS v_seasonal_index;
DROP VIEW IF EXISTS v_weekday;
DROP VIEW IF EXISTS v_market_rank_30d;
DROP VIEW IF EXISTS v_kpis;
DROP VIEW IF EXISTS v_daily_rbz;
DROP VIEW IF EXISTS v_mandi;

-- Wholesale prices only. Rythu Bazars sell to consumers at near-retail prices, so mixing them in
-- would make the 'mandi price' jump whenever more Rythu Bazars happen to report that day.
CREATE VIEW v_mandi AS SELECT * FROM prices WHERE market_type = 'APMC mandi';

-- 1. One price per vegetable per day across Telangana
CREATE VIEW v_daily AS
SELECT commodity,
       date,
       ROUND(AVG(price_per_kg), 2)       AS avg_per_kg,
       ROUND(MIN(price_per_kg), 2)       AS cheapest_market_per_kg,
       ROUND(MAX(price_per_kg), 2)       AS costliest_market_per_kg,
       COUNT(DISTINCT market)            AS markets_reporting
FROM v_mandi
GROUP BY commodity, date;

-- 1b. Same, for Rythu Bazars (farmer-to-consumer, government-fixed near-retail prices)
CREATE VIEW v_daily_rbz AS
SELECT commodity, date, ROUND(AVG(price_per_kg), 2) AS avg_per_kg, COUNT(DISTINCT market) AS markets_reporting,
       ROUND(AVG(CASE WHEN is_hyderabad = 1 THEN price_per_kg END), 2) AS hyderabad_per_kg
FROM prices WHERE market_type = 'Rythu Bazar'
GROUP BY commodity, date;

-- 2. Trend: 7-day moving average and day-on-day change (window functions)
CREATE VIEW v_daily_trend AS
SELECT commodity,
       date,
       avg_per_kg,
       ROUND(AVG(avg_per_kg) OVER (PARTITION BY commodity ORDER BY date
                                   ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2) AS ma7_per_kg,
       ROUND(100.0 * (avg_per_kg - LAG(avg_per_kg) OVER w) / LAG(avg_per_kg) OVER w, 1) AS change_pct,
       markets_reporting
FROM v_daily
WINDOW w AS (PARTITION BY commodity ORDER BY date);

-- 3. Monthly summary with volatility (standard deviation = SQRT(E[x^2] - E[x]^2))
CREATE VIEW v_monthly AS
SELECT commodity, year, month, month_name,
       ROUND(AVG(price_per_kg), 2) AS avg_per_kg,
       ROUND(SQRT(MAX(AVG(price_per_kg * price_per_kg) - AVG(price_per_kg) * AVG(price_per_kg), 0)), 2) AS std_per_kg,
       COUNT(*) AS records
FROM v_mandi
GROUP BY commodity, year, month;

-- 4. Seasonal index: is this month cheaper (<100) or dearer (>100) than the yearly normal?
CREATE VIEW v_seasonal_index AS
WITH m AS (
    SELECT commodity, month, month_name, AVG(price_per_kg) AS m_avg
    FROM v_mandi GROUP BY commodity, month
), y AS (
    SELECT commodity, AVG(m_avg) AS y_avg FROM m GROUP BY commodity
)
SELECT m.commodity, m.month, m.month_name,
       ROUND(m.m_avg, 2) AS avg_per_kg,
       ROUND(100.0 * m.m_avg / y.y_avg, 0) AS seasonal_index,
       CASE WHEN m.m_avg / y.y_avg < 0.85 THEN 'Cheap month - stock up'
            WHEN m.m_avg / y.y_avg > 1.15 THEN 'Costly month - buy less'
            ELSE 'Normal' END AS advice
FROM m JOIN y USING (commodity);

-- 5. Which day of the week is cheapest at the mandi?
CREATE VIEW v_weekday AS
SELECT commodity, weekday,
       ROUND(AVG(price_per_kg), 2) AS avg_per_kg,
       COUNT(*) AS records
FROM v_mandi
GROUP BY commodity, weekday;

-- 6. Cheapest and costliest markets over the latest 30 days of data (RANK)
CREATE VIEW v_market_rank_30d AS
WITH latest AS (SELECT commodity, DATE(MAX(date), '-30 day') AS since FROM prices GROUP BY commodity),
recent AS (
    SELECT p.commodity, p.market, p.district, p.market_type, AVG(p.price_per_kg) AS avg_per_kg, COUNT(*) AS days
    FROM prices p JOIN latest l ON p.commodity = l.commodity AND p.date >= l.since
    GROUP BY p.commodity, p.market
)
SELECT commodity, market, district, market_type, ROUND(avg_per_kg, 2) AS avg_per_kg, days,
       RANK() OVER (PARTITION BY commodity, market_type ORDER BY avg_per_kg ASC) AS cheap_rank
FROM recent;

-- 7. Headline numbers per vegetable
CREATE VIEW v_kpis AS
WITH last_day AS (SELECT commodity, MAX(date) AS d FROM v_daily GROUP BY commodity)
SELECT t.commodity,
       t.date AS latest_date,
       t.avg_per_kg AS latest_per_kg,
       t.ma7_per_kg,
       (SELECT ROUND(AVG(avg_per_kg), 2) FROM v_daily d
         WHERE d.commodity = t.commodity AND d.date >= DATE(t.date, '-365 day')) AS avg_1y_per_kg,
       -- Record range only from days when at least 3 mandis reported (one odd market can't set a record)
       (SELECT ROUND(MAX(avg_per_kg), 2) FROM v_daily d WHERE d.commodity = t.commodity AND d.markets_reporting >= 3) AS all_time_high,
       (SELECT ROUND(MIN(avg_per_kg), 2) FROM v_daily d WHERE d.commodity = t.commodity AND d.markets_reporting >= 3) AS all_time_low
FROM v_daily_trend t JOIN last_day l ON t.commodity = l.commodity AND t.date = l.d;
