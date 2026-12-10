"""
Step 2 of the pipeline: TRANSFORM (data cleaning).

Raw government data has problems: text instead of numbers, swapped min/max,
duplicate rows, typing mistakes (a tomato at Rs 90,000 per quintal), and the
same district spelled two ways. Every fix is counted in a data-quality log,
so we can show exactly what was changed and why.
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

DISTRICT_FIX = {
    "Ranga Reddy": "Rangareddi",
    "Rangareddy": "Rangareddi",
    "Medchal Malkajgiri": "Medchal-Malkajgiri",
    "Mahbubnagar": "Mahabubnagar",
    "Mahaboob Nagar": "Mahabubnagar",
    "Hanmakonda": "Hanumakonda",
}

# What Hyderabad calls "beans" is French beans; some markets write "Ladies Finger" for bhindi
COMMODITY_ALIASES = {"French Beans(Frasbean)": "Beans", "French Beans (Frasbean)": "Beans",
                     "Ladies Finger": "Bhindi(Ladies Finger)"}

# Same place, different spellings in the source data
MARKET_SPELLING = {"Mehndipatnam": "Mehdipatnam", "Ibrahimputnam": "Ibrahimpatnam", "Apmc Patancheru": "Patancheru"}

RYTHU_BAZAR = re.compile(r"rythu\s*bazar|\brbz\b", re.IGNORECASE)


def standard_market(name):
    """'Kukatpally,Rbz' and 'Kukatpally(Rythu Bazar)' -> ('Kukatpally Rythu Bazar', 'Rythu Bazar').

    Telangana data mixes two kinds of market:
      APMC mandi  - wholesale market where farmers sell to traders
      Rythu Bazar - government farmer-to-consumer market, prices close to retail
    """
    is_rbz = bool(RYTHU_BAZAR.search(name))
    base = RYTHU_BAZAR.sub(" ", name)
    base = re.sub(r"\(under apmc [^)]*\)", " ", base, flags=re.IGNORECASE)
    base = re.sub(r"\s*APMC$", "", base, flags=re.IGNORECASE)
    base = re.sub(r"[(),]", " ", base)
    base = re.sub(r"\s+", " ", base).strip().title()
    base = MARKET_SPELLING.get(base, base)
    return (f"{base} Rythu Bazar", "Rythu Bazar") if is_rbz else (base, "APMC mandi")


def season(month):
    """Indian crop seasons: Kharif (monsoon), Rabi (winter), Zaid (summer)."""
    if month in (6, 7, 8, 9, 10):
        return "Kharif (Jun-Oct)"
    if month in (11, 12, 1, 2):
        return "Rabi (Nov-Feb)"
    return "Summer (Mar-May)"


def read_raw():
    frames = []
    for f in sorted(config.RAW_DIR.glob("*.csv")):
        df = pd.read_csv(f, dtype=str)
        if df.empty:
            continue
        df.columns = [c.strip().lower() for c in df.columns]
        df["source_file"] = f.name
        frames.append(df)
    if not frames:
        raise SystemExit("No raw files found. Run: python -m etl.fetch")
    return pd.concat(frames, ignore_index=True)


def clean(raw: pd.DataFrame):
    log = []

    def note(step, before, after, why):
        log.append({"step": step, "rows_before": before, "rows_after": after,
                    "rows_affected": before - after, "reason": why})

    df = raw.rename(columns={"arrival_date": "date"}).copy()
    df = df[["date", "state", "district", "market", "commodity", "variety", "grade",
             "min_price", "max_price", "modal_price", "source_file"]]

    # 1. Keep only the 10 vegetables we study. The API search is fuzzy ("Beans" also returns
    #    black gram), so match exact names, plus the local names markets use for the same vegetable.
    n = len(df)
    df["commodity"] = df["commodity"].str.strip().replace(COMMODITY_ALIASES)
    df = df[df["commodity"].isin(config.COMMODITIES)]
    note("Keep 10 study vegetables", n, len(df), "other commodities from the daily feed")

    # 2. Types: text -> dates and numbers
    df["date"] = pd.to_datetime(df["date"], format="%d/%m/%Y", errors="coerce")
    for c in ("min_price", "max_price", "modal_price"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    n = len(df)
    df = df.dropna(subset=["date", "modal_price"])
    note("Drop unreadable date/price", n, len(df), "date or modal price could not be parsed")

    # 3. Tidy text columns so the same place is always spelled the same way
    for c in ("district", "market", "variety", "grade"):
        df[c] = df[c].fillna("Unknown").str.strip().str.replace(r"\s+", " ", regex=True)
    df["district"] = df["district"].replace(DISTRICT_FIX)
    std = df["market"].map(standard_market)
    df["market"] = std.str[0]
    df["market_type"] = std.str[1]

    # 4. Zero or negative prices are data-entry errors
    n = len(df)
    df = df[df["modal_price"] > 0]
    note("Drop zero prices", n, len(df), "modal price was 0 or negative")

    # 5. Min/max swapped by the clerk -> swap back
    swapped = df["min_price"] > df["max_price"]
    df.loc[swapped, ["min_price", "max_price"]] = df.loc[swapped, ["max_price", "min_price"]].values
    log.append({"step": "Fix swapped min/max", "rows_before": len(df), "rows_after": len(df),
                "rows_affected": int(swapped.sum()), "reason": "min price was above max price"})

    # 6. Exact duplicates (same market, day, vegetable, variety, price)
    n = len(df)
    df = df.drop_duplicates(subset=["date", "market", "commodity", "variety", "grade", "modal_price"])
    note("Remove duplicates", n, len(df), "same record reported twice")

    # 7. Outliers: robust rule per vegetable (median +- 5 x MAD on log price)
    logp = np.log(df["modal_price"])
    med = logp.groupby(df["commodity"]).transform("median")
    mad = (logp - med).abs().groupby(df["commodity"]).transform("median")
    outlier = (logp - med).abs() > 5 * 1.4826 * mad.clip(lower=0.05)
    n = len(df)
    df = df[~outlier]
    note("Remove extreme outliers", n, len(df), "price far outside normal range (typing error)")

    # 8. Useful extra columns (feature engineering)
    df["price_per_kg"] = (df["modal_price"] / 100).round(2)  # API prices are Rs per quintal
    df["spread"] = df["max_price"] - df["min_price"]
    df["year"] = df["date"].dt.year
    df["month"] = df["date"].dt.month
    df["month_name"] = df["date"].dt.strftime("%b")
    df["weekday"] = df["date"].dt.day_name()
    df["season"] = df["month"].map(season)
    df["is_hyderabad"] = df["district"].isin(config.HYDERABAD_DISTRICTS)
    df["date"] = df["date"].dt.date.astype(str)

    return df.sort_values(["commodity", "date", "market"]).reset_index(drop=True), pd.DataFrame(log)
