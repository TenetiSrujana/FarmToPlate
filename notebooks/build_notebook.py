"""
Creates and runs the analysis notebook, so the saved notebook always shows real outputs.

    python notebooks/build_notebook.py   ->  notebooks/FarmToPlate_Analysis.ipynb
"""
from pathlib import Path

import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor

HERE = Path(__file__).resolve().parent
nb = nbf.v4.new_notebook()
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell

nb.cells = [
    md("# FarmToPlate: exploratory and statistical analysis\n"
       "Telangana wholesale vegetable prices from the Government of India's open data platform.\n\n"
       "**Questions:** How much do prices swing? Is there a cheap season or a cheap weekday? "
       "Which prices move together? Can we forecast the next weeks, and how accurate is that forecast?"),
    code("import sys, sqlite3\nsys.path.insert(0, '..')\nimport pandas as pd, numpy as np\n"
         "import matplotlib.pyplot as plt\nfrom scipy import stats\nimport config\nfrom analysis import insights as ins\n"
         "pd.set_option('display.width', 140)\ncon = sqlite3.connect(config.DB_PATH)\n"
         "df = pd.read_sql_query('SELECT * FROM prices', con, parse_dates=['date'])\ndf.shape"),
    md("## 1. Data overview and quality"),
    code("df.info()"),
    code("ins.quality_log()"),
    code("df.groupby('commodity').agg(records=('price_per_kg','size'), markets=('market','nunique'),\n"
         "    first=('date','min'), last=('date','max')).sort_values('records', ascending=False)"),
    md("## 2. Descriptive statistics (₹ per kg)"),
    code("df.groupby('commodity')['price_per_kg'].describe(percentiles=[.25,.5,.75]).round(1)"),
    code("fig, ax = plt.subplots(figsize=(11,4))\n"
         "df.boxplot(column='price_per_kg', by='commodity', ax=ax, rot=30, showfliers=False)\n"
         "ax.set_title('Price distribution by vegetable'); plt.suptitle(''); ax.set_ylabel('₹/kg'); plt.show()"),
    md("**Skewness:** most vegetables have a long right tail: prices are usually moderate but occasionally spike."),
    code("df.groupby('commodity')['price_per_kg'].skew().round(2).sort_values(ascending=False)"),
    md("## 3. Seasonality: is there a cheap month?"),
    code("si = ins.q('SELECT commodity, month, seasonal_index FROM v_seasonal_index')\n"
         "si.pivot(index='commodity', columns='month', values='seasonal_index')"),
    md("**Time-series decomposition (tomato).** The data covers about 13 months, so a yearly cycle cannot be "
       "separated statistically yet (that needs 2 full years). Here the daily series is split into trend, "
       "a 7-day (weekly) cycle and the remaining noise."),
    code("from statsmodels.tsa.seasonal import seasonal_decompose\n"
         "t = ins.daily('Tomato').set_index('date')['avg_per_kg'].asfreq('D').interpolate()\n"
         "res = seasonal_decompose(t, model='multiplicative', period=7)\n"
         "res.plot().set_size_inches(11,7); plt.show()"),
    md("## 4. Hypothesis test: do prices differ by weekday?\n"
       "H0: the price distribution is the same on every weekday. Kruskal-Wallis is used because prices are not normally distributed."),
    code("rows = []\nfor c in config.COMMODITIES:\n    r = ins.weekday_effect_test(c)\n"
         "    if r: rows.append({'commodity': c, **r})\npd.DataFrame(rows)"),
    md("## 5. Which prices move together? (correlation of daily % changes)"),
    code("corr = ins.price_correlation()\nfig, ax = plt.subplots(figsize=(8,6))\n"
         "im = ax.imshow(corr, cmap='RdBu_r', vmin=-1, vmax=1)\n"
         "ax.set_xticks(range(len(corr))); ax.set_xticklabels(corr.columns, rotation=60, ha='right')\n"
         "ax.set_yticks(range(len(corr))); ax.set_yticklabels(corr.index); plt.colorbar(im); plt.show()"),
    md("## 6. Volatility and market gaps"),
    code("ins.volatility_hotspots().head(10)"),
    code("ins.market_gap()"),
    md("## 7. Market segmentation (K-means)"),
    code("seg = ins.market_segments()\nseg.groupby('segment').agg(markets=('market','count'), price_level=('price_level','mean'),\n"
         "    instability=('instability','mean')).round(2)"),
    md("## 8. Forecasting with a measured error\n"
       "Holt-Winters exponential smoothing on weekly prices. The last 8 weeks are hidden, forecast, and compared with reality (MAPE)."),
    code("rows = []\nfor c in config.COMMODITIES:\n    f = ins.forecast(c)\n"
         "    if f: rows.append({'commodity': c, 'backtest_MAPE_%': f['mape'], 'next_2_weeks_change_%': f['change_pct']})\n"
         "pd.DataFrame(rows).sort_values('backtest_MAPE_%')"),
    md("## 9. Early-warning alerts and the family basket"),
    code("ins.spike_alerts()"),
    code("b = ins.basket_index()\nb['basket_cost'].tail(156).plot(figsize=(11,3.5), title='Weekly family basket cost (₹, wholesale)'); plt.show()"),
    md("## 10. Key findings\n"
       "Read the tables above for the current numbers. The findings are summarised in the README after each data refresh."),
]

ExecutePreprocessor(timeout=600, kernel_name="python3").preprocess(nb, {"metadata": {"path": str(HERE)}})
out = HERE / "FarmToPlate_Analysis.ipynb"
nbf.write(nb, out)
print(f"saved {out}")
