# 🥕 FarmToPlate

**From the farmer's field to your plate: live Telangana vegetable prices, explained for shoppers, farmers and government.**

A farmer near Hyderabad sells tomatoes at the mandi for around ₹10–20 a kilo. In the same weeks, the government's own Rythu Bazars charge about 60% more, and shop prices are higher again. Prices also jump without warning (remember the tomato and onion crises). FarmToPlate turns the government's daily mandi price data into clear answers for the three groups who feel this most:

| Who | Their question | What FarmToPlate gives them |
|---|---|---|
| 🛒 **Shopper** | "Am I being overcharged?" | **Fair Price Check**: type the shop price, get a verdict against today's mandi price, plus how much of your rupee reaches the mandi |
| | "When is it cheapest to buy?" | **Seasonal price index** by month, weekday pattern **with a significance test** |
| | "Is my kitchen getting costlier?" | **Hyderabad Family Basket Index**: weekly cost of a family's vegetables |
| 👨‍🌾 **Farmer** | "Where should I sell today?" | **Where-to-sell ranking**: markets ranked by take-home money (**price minus transport cost**), not just price |
| | "Sell now or wait?" | **Sell-or-hold advice** from a forecast **with its measured error**, and it knows tomatoes spoil but onions store |
| 🏛️ **Government** | "Which price is about to spike?" | **Early-warning alerts** (z-score against the last 90 days, and vs last year) |
| | "Where are farmers losing out?" | **Volatility hotspots** by district, **same-day market price gaps**, **K-means market segments** |

### 🌐 The website
🔗 **Live site:** https://tenetisrujana.github.io/FarmToPlate/ (rebuilt from new government data)

Everything above, plus:
- **English, Telugu and Hindi**, light and dark themes, works on phones.
- **Live price ticker and price board**: tap any vegetable for its full history, month-by-month calendar and best weekday.
- **Bargaining help** in Telugu or Hindi when a shop price is too high, and per kg, ½ kg or 250 g (pav) prices.
- **My weekly basket** (fair shop bill for your family) and **My price diary** (saved only on your device).
- **Harvest planner** for farmers: sow today, harvest when, and what prices are usually like then.
- **Auto-written weekly brief** for officials, with a district volatility map.
- **Data Lab**: the whole SQLite database runs **inside the browser** (sql.js). Run the 7 business questions or your own SQL and download the result as CSV.
- **Share on WhatsApp**: send today's prices to family in one tap.

---

## 🔎 Key findings (data: Nov 2025 – 9 Dec 2026, 44,373 clean records, 40 markets)

1. **Telangana's data mixes two kinds of market.** APMC mandis (wholesale) average about ₹19/kg across the 10 vegetables; Rythu Bazars (government farmer-to-consumer markets) about ₹31/kg. Treating them as one "market price" would be wrong, so FarmToPlate separates them.
2. **Reaching the consumer adds 13% to 60%.** In the same week, Rythu Bazars charge about **60% more than mandis for tomato and brinjal**, but only about 13% more for beans.
3. **Mandis disagree a lot on the same day.** For brinjal, the costliest mandi paid on average **about 3.8× the cheapest** on the same day (a 277% gap). Part of this is quality and grade; part is farmers not knowing prices elsewhere.
4. **Tomato has a clear season:** cheapest in **February–March**, costliest in **May–June**.
5. **Weekday matters for some vegetables:** tomato (p = 0.013) and onion (p = 0.001) prices differ significantly by weekday (Kruskal-Wallis test), while green chilli's do not.
6. **Forecast accuracy depends on the vegetable:** backtest error is about **6% for onion**, 16% for tomato and 28% for green chilli. The website always shows this error next to the forecast.
7. **Early warning (as of 9 Dec 2026):** brinjal and bhindi are about **31% above their 90-day normal** ("Watch" level).
8. **A Hyderabad family's weekly vegetables** cost about **₹204 at wholesale**, about 15% above the first months of the data.

---

## 📊 Data analytics skills covered

| Area | Where |
|---|---|
| Data collection from a live **REST API** (pagination, retries, rate limits, resumable downloads) | `etl/fetch.py` |
| **Data cleaning**: types, swapped values, duplicates, robust outlier removal (median ± MAD), market and vegetable name standardisation, mandi vs Rythu Bazar classification, a **data-quality log** | `etl/transform.py` |
| **ETL pipeline** into a **SQLite** database with a star-style schema (fact + dimension tables) | `etl/load.py`, `sql/schema.sql` |
| **SQL**: CTEs, joins, `GROUP BY`/`HAVING`, `CASE`, window functions (`LAG`, `RANK`, `ROW_NUMBER`, moving averages) | `sql/views.sql`, `sql/business_questions.sql` |
| **Descriptive statistics**, distributions, skewness | notebook |
| **Time series**: moving averages, seasonal index, seasonal decomposition | `v_daily_trend`, `v_seasonal_index`, notebook |
| **Hypothesis testing** (Kruskal-Wallis) and **correlation analysis** | `analysis/insights.py` |
| **Forecasting** (Holt-Winters) with a **backtest error (MAPE)** | `forecast()` |
| **Anomaly detection** (z-score spike alerts) | `spike_alerts()` |
| **Clustering** (K-means market segmentation) | `market_segments()` |
| **KPIs and an index** (family basket index, base year = 100) | `basket_index()` |
| **Geospatial** distance (haversine) for the farmer's route cost | `where_to_sell()` |
| **Website** (HTML, CSS, JavaScript, ECharts, Leaflet maps, sql.js) built from Python-exported JSON | `web/` |
| **Excel reporting**: formatted tables, pivot matrix, colour scales, conditional formatting, native charts, formulas | `reports/build_excel.py` |
| **Jupyter notebook** with full exploratory analysis | `notebooks/` |
| **Automation**: daily download on a schedule (`update_and_publish.sh`) and automatic publishing with **GitHub Actions** | `.github/workflows/daily_update.yml` |
| **Testing** of cleaning rules (pytest) | `tests/` |

---

## 🗂️ Project structure

```
FarmToPlate/
├── config.py                  vegetables (+ Telugu names), API settings
├── etl/
│   ├── fetch.py               1. Extract: download prices from data.gov.in
│   ├── transform.py           2. Transform: clean + add features
│   ├── load.py                3. Load: SQLite database + SQL views
│   └── geocode.py             district locations (OpenStreetMap)
├── sql/
│   ├── schema.sql             tables
│   ├── views.sql              reusable analysis views
│   └── business_questions.sql 7 business questions in SQL
├── analysis/insights.py       statistics, forecasting, alerts, clustering
├── web/                       the website (index.html, app.js, style.css, i18n.js)
│   └── export.py              builds web/data/site.json + browser database
├── reports/build_excel.py     Excel report
├── notebooks/                 analysis notebook
├── tests/                     cleaning tests
├── .github/workflows/         publishes the website on every push
└── run_all.sh                 one command to run everything
```

---

## ▶️ How to run

**Requirements:** Python 3.10 or newer.

```bash
cd FarmToPlate
./run_all.sh
```

This creates a virtual environment, downloads the data, builds the database, the Excel report and the website data, runs the tests, and opens the website at **http://localhost:8000**. Use `./run_all.sh --skip-download` to reuse data already downloaded.

Step by step instead:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m etl.fetch            # download prices (about 2 minutes with your own key; hours with the sample key)
python -m etl.geocode          # district locations, one time
python -m etl.load             # clean + build the database
python -m reports.build_excel  # -> reports/FarmToPlate_Report.xlsx
python notebooks/build_notebook.py   # -> notebooks/FarmToPlate_Analysis.ipynb
python -m web.export           # -> web/data/site.json + web/data/farmtoplate.db
pytest -q
python -m http.server 8000 -d web    # website at http://localhost:8000
```

### 🚀 Put the website online (free, GitHub Pages)
1. Push the project to GitHub.
2. In the repository: **Settings → Pages → Source: GitHub Actions**.
3. **Actions → Publish website → Run workflow**. After it finishes, the site is live at `https://<your-username>.github.io/FarmToPlate/`. Every later push publishes it again.
4. **Fresh prices every day:** data.gov.in refuses most connections from servers outside India, including GitHub's, so the download runs on your own computer. `./update_and_publish.sh` downloads today's prices, rebuilds everything, tests it and pushes, and the site updates about 2 minutes later. On a Mac it can run by itself every morning with a `launchd` job.

### 🔑 Faster downloads with your own free API key
The built-in public sample key returns only 10 rows per request and allows one request at a time, so a full download takes hours. Register free at [data.gov.in](https://data.gov.in) (login with Jan Parichay), open **My Account → API Key → Generate Key**, then:

```bash
export DATA_GOV_API_KEY="your-key"
```

For the daily GitHub Action, add the same key as a repository secret named `DATA_GOV_API_KEY`.

---

## ⚠️ Honest limits

- Prices are **wholesale mandi prices** (₹ per quintal, converted to ₹ per kg). The government does not publish daily **shop** prices for every Hyderabad area, so the Fair Price Check compares your shop price with the mandi price plus an adjustable fair markup (default 50–100% for transport, wastage and the shop's margin).
- The government history API currently returns about **13 months** of data. Monthly seasonality is therefore based on one year; it becomes more reliable as the daily job adds data.
- Not every market reports every day, so some days have fewer markets.
- The government search is fuzzy ("Beans" also returns black gram), so the cleaning step keeps exact names only, plus local aliases (French beans = "beans" in Hyderabad).
- Forecasts are a guide, not a guarantee. The website always shows the model's measured error.
- Transport distance is straight-line distance between district centres × 1.3.

## 📚 Data source
Daily mandi prices from **Agmarknet** (Directorate of Marketing and Inspection, Ministry of Agriculture and Farmers Welfare), published on the **Open Government Data Platform India** ([data.gov.in](https://data.gov.in)) under the Government Open Data Licence – India. District locations from OpenStreetMap (Nominatim).
