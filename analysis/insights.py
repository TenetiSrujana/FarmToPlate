"""
The analysis engine. Every number on the website and in the Excel report comes from here.

Three groups of people, three sets of questions:
  Shopper    - "Am I being overcharged?"  "When is it cheapest to buy?"
  Farmer     - "Where should I sell today?" "Should I sell now or wait?"
  Government - "Which price is about to spike?" "Where are markets unfair to farmers?"
"""
import math
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

# Vegetables that keep for weeks in storage. A farmer can wait for a better price only with these.
STORABLE = {"Onion", "Potato"}

# Shop price above the mandi price is normal: transport, loading, wastage (perishables lose
# 20-30% on the way) and the shop's own margin. These defaults can be changed in the app.
DEFAULT_FAIR_MARKUP = (0.5, 1.0)  # 50% to 100% above the wholesale price


def connect():
    return sqlite3.connect(config.DB_PATH, check_same_thread=False)


def q(sql, params=()):
    with connect() as con:
        return pd.read_sql_query(sql, con, params=params)


# --------------------------------------------------------------------------- basics
def daily(commodity):
    df = q("SELECT * FROM v_daily_trend WHERE commodity = ? ORDER BY date", (commodity,))
    df["date"] = pd.to_datetime(df["date"])
    return df


def kpis():
    return q("SELECT * FROM v_kpis ORDER BY commodity")


def latest_price(commodity, market_type="APMC mandi", hyderabad_first=True, days=14):
    """Median price per kg over the latest days of data, in Hyderabad markets if they reported, else Telangana.
    Returns (price, where, as_of) or (None, None, None) if nothing reported."""
    p = q("SELECT date, price_per_kg, is_hyderabad FROM prices WHERE commodity = ? AND market_type = ?",
          (commodity, market_type))
    if p.empty:
        return None, None, None
    p["date"] = pd.to_datetime(p["date"])
    recent = p[p["date"] > p["date"].max() - pd.Timedelta(days=days)]
    as_of = p["date"].max().date()
    if hyderabad_first and recent["is_hyderabad"].any():
        return round(recent.loc[recent["is_hyderabad"] == 1, "price_per_kg"].median(), 2), "Hyderabad", as_of
    return round(recent["price_per_kg"].median(), 2), "Telangana", as_of


# --------------------------------------------------------------------------- shopper
def fair_price_check(commodity, shop_price_per_kg, markup=DEFAULT_FAIR_MARKUP):
    """Compare a shop price with (a) the wholesale mandi price plus a fair markup and
    (b) the government Rythu Bazar price, which is a real near-retail reference."""
    mandi, where, as_of = latest_price(commodity, "APMC mandi")
    rbz, rbz_where, rbz_as_of = latest_price(commodity, "Rythu Bazar")
    if mandi is None:
        return None
    low, high = mandi * (1 + markup[0]), mandi * (1 + markup[1])
    if rbz:  # a Rythu Bazar price is real evidence of a fair retail price, so widen the band to include it
        high = max(high, rbz * 1.15)
    markup_pct = 100 * (shop_price_per_kg - mandi) / mandi
    if shop_price_per_kg <= low:
        verdict = "Great price"
    elif shop_price_per_kg <= high:
        verdict = "Fair price"
    elif shop_price_per_kg <= high * 1.3:
        verdict = "A little high - try bargaining"
    else:
        verdict = "Overpriced - check another shop or a Rythu Bazar"
    return {"mandi_per_kg": mandi, "source": f"{where} mandis", "as_of": as_of,
            "rbz_per_kg": rbz, "rbz_source": f"{rbz_where} Rythu Bazars" if rbz else None,
            "fair_low": round(low, 2), "fair_high": round(high, 2), "markup_pct": round(markup_pct),
            "verdict": verdict, "farmer_share_pct": round(min(100 * mandi / shop_price_per_kg, 100))}


def rythu_bazar_gap():
    """How much more do Rythu Bazars charge than the wholesale mandi in the same week?
    That gap is roughly what it costs to move vegetables from the mandi to a consumer."""
    p = q("SELECT commodity, date, market_type, price_per_kg FROM prices")
    p["week"] = pd.to_datetime(p["date"]).dt.to_period("W")
    w = p.pivot_table(index=["commodity", "week"], columns="market_type", values="price_per_kg", aggfunc="median").dropna()
    if w.empty or "Rythu Bazar" not in w:
        return pd.DataFrame()
    w["gap_pct"] = 100 * (w["Rythu Bazar"] - w["APMC mandi"]) / w["APMC mandi"]
    out = w.groupby("commodity").agg(mandi_per_kg=("APMC mandi", "median"), rythu_bazar_per_kg=("Rythu Bazar", "median"),
                                     gap_pct=("gap_pct", "median"), weeks=("gap_pct", "size")).round(1)
    return out.reset_index().sort_values("gap_pct", ascending=False)


def best_time_to_buy(commodity):
    season = q("SELECT * FROM v_seasonal_index WHERE commodity = ? ORDER BY month", (commodity,))
    week = q("SELECT * FROM v_weekday WHERE commodity = ?", (commodity,))
    order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    week["weekday"] = pd.Categorical(week["weekday"], order, ordered=True)
    return season, week.sort_values("weekday")


def weekday_effect_test(commodity):
    """Kruskal-Wallis test: do prices really differ by weekday, or is it just noise?"""
    p = q("SELECT weekday, price_per_kg FROM prices WHERE commodity = ?", (commodity,))
    groups = [g["price_per_kg"].values for _, g in p.groupby("weekday") if len(g) > 20]
    if len(groups) < 3:
        return None
    h, pval = stats.kruskal(*groups)
    return {"h": round(h, 2), "p_value": pval, "significant": pval < 0.05}


# --------------------------------------------------------------------------- farmer
_coords_cache = None


def district_coords():
    global _coords_cache
    if _coords_cache is None:
        f = config.ROOT / "data" / "district_coords.csv"
        _coords_cache = pd.read_csv(f) if f.exists() else pd.DataFrame(columns=["district", "lat", "lon"])
    return _coords_cache


def road_km(d1, d2):
    """Straight-line distance between district centres x 1.3 (roads are not straight)."""
    c = district_coords().set_index("district")
    if d1 not in c.index or d2 not in c.index:
        return None
    lat1, lon1, lat2, lon2 = map(math.radians, [c.at[d1, "lat"], c.at[d1, "lon"], c.at[d2, "lat"], c.at[d2, "lon"]])
    a = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return round(2 * 6371 * math.asin(math.sqrt(a)) * 1.3, 1)


def where_to_sell(commodity, home_district, quintals, days=14, rs_per_qtl_km=config.TRANSPORT_RS_PER_QTL_KM):
    """Rank APMC mandis by what the farmer actually takes home: price minus transport cost.
    (Rythu Bazars are left out: only farmers registered at that Rythu Bazar can sell there.)"""
    p = q("""SELECT market, district, AVG(modal_price) AS price_qtl, COUNT(*) AS days_reported, MAX(date) AS last_seen
             FROM v_mandi WHERE commodity = ? AND date >= DATE((SELECT MAX(date) FROM v_mandi WHERE commodity = ?), ?)
             GROUP BY market, district""", (commodity, commodity, f"-{days} day"))
    if p.empty:
        return p
    p["distance_km"] = p["district"].apply(lambda d: 0.0 if d == home_district else road_km(home_district, d))
    p = p.dropna(subset=["distance_km"])
    p["transport_cost"] = (p["distance_km"] * rs_per_qtl_km * quintals).round(0)
    p["gross_income"] = (p["price_qtl"] * quintals).round(0)
    p["take_home"] = p["gross_income"] - p["transport_cost"]
    p = p.sort_values("take_home", ascending=False).reset_index(drop=True)
    nearest = p.loc[p["distance_km"].idxmin()]
    p["extra_vs_nearest"] = (p["take_home"] - nearest["take_home"]).round(0)
    return p


def forecast(commodity, horizon_days=14):
    """Holt-Winters exponential smoothing on the weekly average, with a backtest error (MAPE)."""
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    d = daily(commodity).set_index("date")["avg_per_kg"]
    w = d.resample("W").mean().interpolate().dropna()
    w = w[w.index > w.index.max() - pd.Timedelta(weeks=156)]  # last 3 years
    if len(w) < 30:
        return None

    def fit(series):
        seasonal = "mul" if len(series) >= 2 * 52 + 4 else None
        return ExponentialSmoothing(series, trend="add", damped_trend=True, seasonal=seasonal,
                                    seasonal_periods=52 if seasonal else None,
                                    initialization_method="estimated").fit()

    # Backtest: hide the last 8 weeks, forecast them, measure the error
    test_n = 8
    try:
        bt = fit(w[:-test_n]).forecast(test_n)
        mape = float(np.mean(np.abs((w[-test_n:].values - bt.values) / w[-test_n:].values)) * 100)
        model = fit(w)
    except Exception:
        return None
    steps = max(1, round(horizon_days / 7))
    fc = model.forecast(steps)
    return {"history": w, "forecast": fc, "mape": round(mape, 1),
            "change_pct": round(100 * (fc.iloc[-1] - w.iloc[-1]) / w.iloc[-1], 1)}


def sell_or_hold(commodity):
    f = forecast(commodity)
    if f is None:
        return {"advice": "Not enough history to advise", "reason": ""}
    ch = f["change_pct"]
    if commodity not in STORABLE:
        return {"advice": "Sell now", "change_pct": ch, "mape": f["mape"],
                "reason": f"{commodity} spoils within days, so waiting is risky even if prices may move {ch:+.0f}%."}
    if ch > 8:
        return {"advice": "Consider holding 1-2 weeks", "change_pct": ch, "mape": f["mape"],
                "reason": f"Prices are expected to rise about {ch:.0f}% and {commodity} stores well."}
    if ch < -5:
        return {"advice": "Sell now", "change_pct": ch, "mape": f["mape"],
                "reason": f"Prices are expected to fall about {abs(ch):.0f}% in the next two weeks."}
    return {"advice": "Sell when convenient", "change_pct": ch, "mape": f["mape"],
            "reason": "Prices are expected to stay roughly flat."}


# --------------------------------------------------------------------------- government
def spike_alerts(window=7, base_days=90, z_alert=2.0):
    """Early warning: is this week's price far above the normal of the last 3 months?"""
    out = []
    for c in config.COMMODITIES:
        d = daily(c).set_index("date")["avg_per_kg"]
        if len(d) < 30:
            continue
        end = d.index.max()
        now = d[d.index > end - pd.Timedelta(days=window)]
        base = d[(d.index <= end - pd.Timedelta(days=window)) & (d.index > end - pd.Timedelta(days=window + base_days))]
        if len(base) < 10 or len(now) == 0:
            continue
        z = (now.mean() - base.mean()) / (base.std() or 1)
        last_year = d[(d.index > end - pd.Timedelta(days=365 + window)) & (d.index <= end - pd.Timedelta(days=365))]
        yoy = 100 * (now.mean() - last_year.mean()) / last_year.mean() if len(last_year) else np.nan
        level = "SPIKE" if z >= z_alert else "Watch" if z >= 1 else "Falling" if z <= -z_alert else "Normal"
        out.append({"commodity": c, "this_week_per_kg": round(now.mean(), 2), "normal_per_kg": round(base.mean(), 2),
                    "change_pct": round(100 * (now.mean() - base.mean()) / base.mean(), 1),
                    "z_score": round(z, 2), "vs_last_year_pct": round(yoy, 1), "status": level, "as_of": end.date()})
    return pd.DataFrame(out).sort_values("z_score", ascending=False)


def volatility_hotspots(min_records=60):
    """Coefficient of variation (std / mean) per district: high = farmers face unpredictable prices."""
    p = q("SELECT district, commodity, price_per_kg FROM v_mandi WHERE date >= DATE((SELECT MAX(date) FROM prices), '-365 day')")
    g = p.groupby(["district", "commodity"])["price_per_kg"].agg(["mean", "std", "count"]).reset_index()
    g = g[g["count"] >= min_records]
    g["cv_pct"] = (100 * g["std"] / g["mean"]).round(1)
    return g.sort_values("cv_pct", ascending=False)


def market_gap(days=30):
    """On the same day, how far apart are the cheapest and costliest markets?
    A big gap means farmers near the cheap market are losing money for lack of information."""
    p = q("""SELECT date, commodity, market, district, price_per_kg FROM v_mandi
             WHERE date >= DATE((SELECT MAX(date) FROM prices), ?)""", (f"-{days} day",))
    g = p.groupby(["commodity", "date"])["price_per_kg"].agg(["min", "max", "count"]).reset_index()
    g = g[g["count"] >= 3]
    g["gap_pct"] = 100 * (g["max"] - g["min"]) / g["min"]
    return g.groupby("commodity").agg(avg_gap_pct=("gap_pct", "mean"), worst_gap_pct=("gap_pct", "max"),
                                      days=("date", "nunique")).round(1).reset_index().sort_values("avg_gap_pct", ascending=False)


def market_segments(k=4):
    """K-means clustering of markets by price level and stability (last 12 months)."""
    from sklearn.cluster import KMeans
    from sklearn.preprocessing import StandardScaler

    p = q("""SELECT market, district, market_type, commodity, price_per_kg FROM prices
             WHERE date >= DATE((SELECT MAX(date) FROM prices), '-365 day')""")
    # Price relative to that vegetable's state average, so tomato and onion are comparable
    p["rel"] = p["price_per_kg"] / p.groupby("commodity")["price_per_kg"].transform("mean")
    f = p.groupby(["market", "district", "market_type"]).agg(price_level=("rel", "mean"), instability=("rel", "std"),
                                             records=("rel", "size")).dropna().reset_index()
    f = f[f["records"] >= 30]
    if len(f) < k:
        return f
    X = StandardScaler().fit_transform(f[["price_level", "instability"]])
    f["cluster"] = KMeans(n_clusters=k, n_init=10, random_state=42).fit_predict(X)
    # Name each cluster from its centre
    centres = f.groupby("cluster")[["price_level", "instability"]].mean()
    # Name clusters by their rank on price, so every cluster gets a distinct, readable name
    order = centres["price_level"].rank(method="first").astype(int)
    price_words = {1: "Cheapest", 2: "Below average", 3: "Above average", 4: "Costliest"} if k == 4 else {}
    stable_cut = centres["instability"].median()
    names = {cl: f"{price_words.get(order[cl], f'Group {order[cl]}')} price, "
                 f"{'volatile' if centres.at[cl, 'instability'] > stable_cut else 'stable'}" for cl in centres.index}
    f["segment"] = f["cluster"].map(names)
    return f.round(3)


# A typical week of vegetables for a Hyderabad family of four (kg)
FAMILY_BASKET = {"Tomato": 2.0, "Onion": 2.0, "Potato": 1.5, "Green Chilli": 0.25, "Brinjal": 1.0,
                 "Bhindi(Ladies Finger)": 0.5, "Cabbage": 0.5, "Cauliflower": 0.5, "Carrot": 0.5, "Beans": 0.5}


def basket_index():
    """Weekly cost of the family basket at mandi prices, and an index where the first year = 100."""
    d = q("SELECT commodity, date, avg_per_kg FROM v_daily")
    d["date"] = pd.to_datetime(d["date"])
    w = (d.pivot_table(index="date", columns="commodity", values="avg_per_kg")
           .resample("W").mean().interpolate(limit=4))
    have = [c for c in FAMILY_BASKET if c in w.columns]
    if not have:
        return pd.DataFrame(columns=["basket_cost", "index"])
    w = w.dropna(subset=have)
    cost = sum(w[c] * FAMILY_BASKET[c] for c in have)
    base = cost[cost.index < cost.index.min() + pd.Timedelta(days=365)].mean()
    return pd.DataFrame({"basket_cost": cost.round(0), "index": (100 * cost / base).round(1)})


def price_correlation():
    d = q("SELECT commodity, date, avg_per_kg FROM v_daily")
    wide = d.pivot(index="date", columns="commodity", values="avg_per_kg")
    return wide.pct_change(fill_method=None).corr(min_periods=60).round(2)


def quality_log():
    return q("SELECT step, rows_before, rows_after, rows_affected, reason FROM quality_log "
             "WHERE run_at = (SELECT MAX(run_at) FROM quality_log)")
