-- FarmToPlate: business questions answered in SQL.
-- Run any of these in the website's Data Lab (in the browser), or with:
--   sqlite3 data/farmtoplate.db < sql/business_questions.sql

-- Q1. Which vegetable had the biggest price jump between two consecutive weeks? (CTE + LAG)
WITH weekly AS (
    SELECT commodity, STRFTIME('%Y-%W', date) AS yw, AVG(price_per_kg) AS avg_kg
    FROM prices GROUP BY commodity, yw
), jumps AS (
    SELECT commodity, yw, avg_kg,
           LAG(avg_kg) OVER (PARTITION BY commodity ORDER BY yw) AS prev_kg
    FROM weekly
)
SELECT commodity, yw AS week, ROUND(prev_kg, 1) AS before_kg, ROUND(avg_kg, 1) AS after_kg,
       ROUND(100 * (avg_kg - prev_kg) / prev_kg, 0) AS jump_pct
FROM jumps WHERE prev_kg IS NOT NULL
ORDER BY jump_pct DESC LIMIT 10;

-- Q2. Top 3 cheapest markets for each vegetable over the last 90 days (ROW_NUMBER)
WITH recent AS (
    SELECT commodity, market, district, AVG(price_per_kg) AS avg_kg, COUNT(*) AS days
    FROM prices WHERE date >= DATE((SELECT MAX(date) FROM prices), '-90 day')
    GROUP BY commodity, market HAVING days >= 10
)
SELECT * FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY commodity ORDER BY avg_kg) AS rn FROM recent
) WHERE rn <= 3;

-- Q3. Year-on-year change, comparing the SAME month in consecutive years (self-join)
WITH m AS (SELECT commodity, year, month, AVG(price_per_kg) AS avg_kg FROM v_mandi GROUP BY commodity, year, month)
SELECT a.commodity, a.year || '-' || PRINTF('%02d', a.month) AS month,
       ROUND(b.avg_kg, 1) AS last_year_kg, ROUND(a.avg_kg, 1) AS this_year_kg,
       ROUND(100 * (a.avg_kg - b.avg_kg) / b.avg_kg, 1) AS yoy_pct
FROM m a JOIN m b ON a.commodity = b.commodity AND a.month = b.month AND a.year = b.year + 1
ORDER BY a.commodity, a.month;

-- Q4. Which season is cheapest for each vegetable? (CASE + aggregation)
SELECT commodity, season, ROUND(AVG(price_per_kg), 1) AS avg_kg,
       CASE WHEN AVG(price_per_kg) = MIN(AVG(price_per_kg)) OVER (PARTITION BY commodity) THEN 'Cheapest' ELSE '' END AS flag
FROM prices GROUP BY commodity, season ORDER BY commodity, avg_kg;

-- Q5. Districts with the most unstable prices last year (coefficient of variation)
SELECT district, commodity, COUNT(*) AS records, ROUND(AVG(price_per_kg), 1) AS mean_kg,
       ROUND(100 * SQRT(AVG(price_per_kg * price_per_kg) - AVG(price_per_kg) * AVG(price_per_kg)) / AVG(price_per_kg), 1) AS cv_pct
FROM prices WHERE date >= DATE((SELECT MAX(date) FROM prices), '-365 day')
GROUP BY district, commodity HAVING records >= 60
ORDER BY cv_pct DESC LIMIT 15;

-- Q6. Running (cumulative) average price this year for tomato (window frame)
SELECT date, avg_per_kg,
       ROUND(AVG(avg_per_kg) OVER (ORDER BY date ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW), 2) AS running_avg
FROM v_daily WHERE commodity = 'Tomato' AND date >= STRFTIME('%Y-01-01', (SELECT MAX(date) FROM prices));

-- Q7. Data freshness check: which markets stopped reporting? (last seen > 30 days ago)
SELECT market, district, MAX(date) AS last_report,
       CAST(JULIANDAY((SELECT MAX(date) FROM prices)) - JULIANDAY(MAX(date)) AS INT) AS days_silent
FROM prices GROUP BY market HAVING days_silent > 30 ORDER BY days_silent DESC LIMIT 15;
