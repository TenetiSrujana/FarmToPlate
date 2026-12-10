"""
Builds the data behind the FarmToPlate website.

The website is a static site (HTML + JavaScript, no server), so every number it shows is
computed here in Python from the SQLite database and saved as JSON:
    web/data/site.json        - all analytics for the pages
    web/data/farmtoplate.db   - a slim copy of the database for the in-browser SQL lab

Run:  python -m web.export
"""
import json
import math
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from analysis import insights as ins  # noqa: E402

OUT = Path(__file__).resolve().parent / "data"

EMOJI = {"Tomato": "🍅", "Onion": "🧅", "Potato": "🥔", "Green Chilli": "🌶️", "Brinjal": "🍆",
         "Bhindi(Ladies Finger)": "🌿", "Cabbage": "🥬", "Cauliflower": "🥦", "Carrot": "🥕", "Beans": "🫛"}
SHORT = {"Bhindi(Ladies Finger)": "Bhindi"}
# Shelf life at room temperature, in days (used for the farmer's sell-or-wait advice)
SHELF_DAYS = {"Tomato": 7, "Onion": 120, "Potato": 90, "Green Chilli": 7, "Brinjal": 5,
              "Bhindi(Ladies Finger)": 3, "Cabbage": 14, "Cauliflower": 5, "Carrot": 14, "Beans": 4}


def clean(x):
    """Make values JSON-safe: numpy -> python, NaN -> None, dates -> text."""
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        return None if (x is None or math.isnan(x) or math.isinf(x)) else round(float(x), 2)
    if isinstance(x, (pd.Timestamp, datetime)):
        return x.strftime("%Y-%m-%d")
    if hasattr(x, "isoformat"):
        return x.isoformat()
    return x


def records(df):
    return clean(df.to_dict(orient="records"))


def commodity_block(c, kp):
    d = ins.daily(c)
    rbz = ins.q("SELECT date, avg_per_kg FROM v_daily_rbz WHERE commodity = ? ORDER BY date", (c,))
    season, week = ins.best_time_to_buy(c)
    mandi, where, as_of = ins.latest_price(c, "APMC mandi")
    rbz_now, rbz_where, _ = ins.latest_price(c, "Rythu Bazar")

    s = d.set_index("date")["avg_per_kg"]
    end = s.index.max()

    def mean_between(a, b):
        part = s[(s.index > end - pd.Timedelta(days=a)) & (s.index <= end - pd.Timedelta(days=b))]
        return part.mean() if len(part) else np.nan

    this_week, last_week, month_ago = mean_between(7, 0), mean_between(14, 7), mean_between(37, 30)

    fc = ins.forecast(c)
    advice = ins.sell_or_hold(c)
    fc_block = None
    if fc:
        hist = fc["history"][-26:]
        fc_block = {"history": {"dates": [clean(i) for i in hist.index], "values": clean(list(hist.values))},
                    "forecast": {"dates": [clean(i) for i in fc["forecast"].index], "values": clean(list(fc["forecast"].values))},
                    "mape": fc["mape"], "change_pct": fc["change_pct"]}

    # Markets that reported in the last 14 days (the website ranks them for the farmer, after transport)
    markets = ins.q("""SELECT market, district, ROUND(AVG(modal_price), 0) AS price_qtl, COUNT(*) AS days,
                              MAX(date) AS last_seen
                       FROM v_mandi WHERE commodity = ?
                         AND date >= DATE((SELECT MAX(date) FROM v_mandi WHERE commodity = ?), '-14 day')
                       GROUP BY market, district ORDER BY price_qtl DESC""", (c, c))

    k = kp.get(c, {})
    wk = ins.weekday_effect_test(c)
    return {
        "name": c, "short": SHORT.get(c, c), "emoji": EMOJI.get(c, "🥗"),
        "telugu": config.COMMODITIES[c]["telugu"].split(" (")[0], "hindi": config.COMMODITIES[c]["hindi"],
        "storable": c in ins.STORABLE, "shelf_days": SHELF_DAYS.get(c),
        "mandi_now": mandi, "mandi_where": where, "as_of": clean(as_of),
        "rbz_now": rbz_now, "rbz_where": rbz_where,
        "this_week": clean(this_week), "last_week": clean(last_week), "month_ago": clean(month_ago),
        "avg_1y": k.get("avg_1y_per_kg"), "high": k.get("all_time_high"), "low": k.get("all_time_low"),
        "daily": {"dates": [clean(x) for x in d["date"]], "avg": clean(list(d["avg_per_kg"])),
                  "ma7": clean(list(d["ma7_per_kg"])), "markets": clean(list(d["markets_reporting"]))},
        "rbz_daily": {"dates": list(rbz["date"]), "avg": clean(list(rbz["avg_per_kg"]))},
        "season": records(season[["month", "month_name", "avg_per_kg", "seasonal_index", "advice"]]),
        "weekday": records(week[["weekday", "avg_per_kg", "records"]].assign(weekday=week["weekday"].astype(str))),
        "weekday_test": clean(wk) if wk else None,
        "forecast": fc_block, "advice": clean(advice),
        "markets": records(markets),
    }


def story(veg, alerts, gap):
    """Plain-English headlines generated from the data (changes every day)."""
    lines = []
    movers = sorted([v for v in veg.values() if v["this_week"] and v["last_week"]],
                    key=lambda v: (v["this_week"] - v["last_week"]) / v["last_week"])
    if movers:
        dn, up = movers[0], movers[-1]
        up_pct = 100 * (up["this_week"] - up["last_week"]) / up["last_week"]
        dn_pct = 100 * (dn["this_week"] - dn["last_week"]) / dn["last_week"]
        if up_pct > 0:
            lines.append({"icon": "📈", "text": f"{up['short']} is up {up_pct:.0f}% on last week at the mandi."})
        if dn_pct < 0:
            lines.append({"icon": "📉", "text": f"{dn['short']} is down {abs(dn_pct):.0f}% on last week - a good buy."})
    month = datetime.now().month
    cheap = [v["short"] for v in veg.values() for s in v["season"] if s["month"] == month and s["seasonal_index"] and s["seasonal_index"] < 90]
    if cheap:
        lines.append({"icon": "🌱", "text": f"In season and cheaper than usual this month: {', '.join(cheap[:4])}."})
    if not gap.empty:
        g = gap.iloc[0]
        lines.append({"icon": "⚖️", "text": f"Rythu Bazars charge about {g['gap_pct']:.0f}% more than mandis for {SHORT.get(g['commodity'], g['commodity'])}."})
    spikes = alerts[alerts["status"] == "SPIKE"]
    if not spikes.empty:
        lines.append({"icon": "🚨", "text": "Price spike alert: " + ", ".join(SHORT.get(c, c) for c in spikes["commodity"]) + "."})
    return lines


def slim_database():
    """Copy of the database for the browser: prices + small tables + views."""
    dst = OUT / "farmtoplate.db"
    if dst.exists():
        dst.unlink()
    src = sqlite3.connect(config.DB_PATH)
    out = sqlite3.connect(dst)
    for (sql,) in src.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name IN ('prices','dim_commodity','dim_market','quality_log')"):
        out.execute(sql)
    for t in ["prices", "dim_commodity", "dim_market", "quality_log"]:
        rows = src.execute(f"SELECT * FROM {t}").fetchall()
        if rows:
            out.executemany(f"INSERT INTO {t} VALUES ({','.join('?' * len(rows[0]))})", rows)
    out.commit()
    out.executescript((config.ROOT / "sql" / "views.sql").read_text())
    out.execute("VACUUM")
    out.close()
    src.close()
    return dst.stat().st_size


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    kp = {r["commodity"]: r for r in ins.kpis().to_dict(orient="records")}
    veg = {c: commodity_block(c, kp) for c in config.COMMODITIES}

    alerts = ins.spike_alerts()
    gap = ins.rythu_bazar_gap()
    vol = ins.volatility_hotspots()
    vol_d = vol.groupby("district").agg(cv_pct=("cv_pct", "mean"), vegetables=("commodity", "nunique")).round(1).reset_index()
    seg = ins.market_segments()
    basket = ins.basket_index().reset_index().rename(columns={"index": "idx", "date": "week"})
    corr = ins.price_correlation()
    coords = ins.district_coords()

    stats = ins.q("""SELECT COUNT(*) AS records, COUNT(DISTINCT market) AS markets, COUNT(DISTINCT district) AS districts,
                            MIN(date) AS first_date, MAX(date) AS last_date FROM prices""").iloc[0].to_dict()
    site = {
        "meta": {**clean(stats), "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                 "source": "Agmarknet via data.gov.in (Open Government Data Platform India)",
                 "transport_rs_per_qtl_km": config.TRANSPORT_RS_PER_QTL_KM},
        "vegetables": veg,
        "story": story(veg, alerts, gap),
        "basket_kg": ins.FAMILY_BASKET,
        "basket": records(basket),
        "alerts": records(alerts),
        "rbz_gap": records(gap),
        "market_gap": records(ins.market_gap()),
        "volatility": records(vol_d.merge(coords, on="district", how="left")),
        "volatility_detail": records(vol.head(15)),
        "segments": records(seg.merge(coords, on="district", how="left")),
        "correlation": {"labels": [SHORT.get(c, c) for c in corr.columns], "matrix": clean(corr.values.tolist())},
        "districts": records(coords),
        "quality": records(ins.quality_log()),
        "sql_examples": sql_examples(),
    }
    (OUT / "site.json").write_text(json.dumps(site, ensure_ascii=False, separators=(",", ":")))
    size = slim_database()
    print(f"site.json: {(OUT / 'site.json').stat().st_size / 1e6:.2f} MB | farmtoplate.db: {size / 1e6:.2f} MB")


def sql_examples():
    """The business questions from sql/business_questions.sql, as ready-to-run examples."""
    text = (config.ROOT / "sql" / "business_questions.sql").read_text()
    out, title, body = [], None, []
    for line in text.splitlines():
        if line.startswith("-- Q"):
            if title and body:
                out.append({"title": title, "sql": "\n".join(body).strip()})
            title, body = line[3:].strip(), []
        elif title is not None and not (line.startswith("--") and not body):
            body.append(line)
    if title and body:
        out.append({"title": title, "sql": "\n".join(body).strip()})
    return out


if __name__ == "__main__":
    main()
