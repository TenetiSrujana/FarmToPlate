"""
Looks up the map location of every district in the data (one time), using OpenStreetMap's
free Nominatim service. Needed for the farmer's "where to sell" distance calculation.

    python -m etl.geocode
"""
import sys
import time
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

OUT = config.ROOT / "data" / "district_coords.csv"
URL = "https://nominatim.openstreetmap.org/search"
HEADERS = {"User-Agent": "FarmToPlate open-data student project"}

# Old Agmarknet district names -> names OpenStreetMap knows
SEARCH_AS = {"Rangareddi": "Ranga Reddy", "Medchal-Malkajgiri": "Medchal Malkajgiri",
             "Warangal Urban": "Hanumakonda", "Warangal Rural": "Warangal"}


def districts_in_data():
    names = set()
    for f in config.RAW_DIR.glob("*.csv"):
        df = pd.read_csv(f, dtype=str)
        df.columns = [c.lower() for c in df.columns]
        if "district" in df:
            names |= set(df["district"].dropna().str.strip())
    from etl.transform import DISTRICT_FIX
    return sorted({DISTRICT_FIX.get(n, n) for n in names})


def lookup(name):
    query = f"{SEARCH_AS.get(name, name)} district, Telangana, India"
    r = requests.get(URL, params={"q": query, "format": "json", "limit": 1}, headers=HEADERS, timeout=30)
    r.raise_for_status()
    hits = r.json()
    if not hits:  # fall back to the town of the same name
        r = requests.get(URL, params={"q": f"{SEARCH_AS.get(name, name)}, Telangana, India", "format": "json", "limit": 1},
                         headers=HEADERS, timeout=30)
        hits = r.json()
    return (float(hits[0]["lat"]), float(hits[0]["lon"])) if hits else (None, None)


def run():
    known = pd.read_csv(OUT) if OUT.exists() else pd.DataFrame(columns=["district", "lat", "lon"])
    rows = known.to_dict("records")
    for d in districts_in_data():
        if d in set(known["district"]):
            continue
        lat, lon = lookup(d)
        print(f"{d}: {lat}, {lon}")
        if lat is not None:
            rows.append({"district": d, "lat": round(lat, 4), "lon": round(lon, 4)})
        time.sleep(1.1)  # Nominatim's rule: at most one request per second
    pd.DataFrame(rows).sort_values("district").to_csv(OUT, index=False)
    print(f"saved {len(rows)} districts -> {OUT.name}")


if __name__ == "__main__":
    run()
