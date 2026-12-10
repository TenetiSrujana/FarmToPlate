"""
Step 1 of the pipeline: EXTRACT.

Downloads Telangana mandi (wholesale market) prices from the government's
open data API and saves them as raw CSV files, one per vegetable.

    python -m etl.fetch            # full history + today's prices
    python -m etl.fetch --today    # only today's prices (used by the daily job)

The government server is slow and sometimes refuses requests, so every page is saved
to a ".partial" file as it arrives. If the download stops, run it again: it resumes.
"""
import os
import argparse
import csv
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

API = "https://api.data.gov.in/resource/{}"
HEADERS = {"User-Agent": "curl/8.7.1 FarmToPlate-open-data", "Connection": "close"}


def get_page(resource, filters, offset, limit, attempts=int(os.getenv("FETCH_ATTEMPTS", "30"))):
    """One API call. The server rejects the default python-requests User-Agent and
    sometimes hangs or refuses, so use short timeouts and keep retrying patiently."""
    params = {"api-key": config.API_KEY, "format": "json", "limit": limit, "offset": offset}
    params.update({f"filters[{k}]": v for k, v in filters.items()})
    for attempt in range(attempts):
        try:
            r = requests.get(API.format(resource), params=params, timeout=(5, 10), headers=HEADERS)
            r.raise_for_status()
            data = r.json()
            if "records" in data:
                return data
            raise ValueError("no records field")
        except (requests.RequestException, ValueError) as e:
            wait = min(2 ** attempt, 60)
            print(f"    retry {attempt + 1} at offset {offset}: {type(e).__name__}, waiting {wait}s", flush=True)
            time.sleep(wait)
    raise RuntimeError(f"API failed at offset {offset} for {filters}")


def page_size():
    return 10 if config.API_KEY == config.SAMPLE_KEY else 1000


def fetch_to_file(resource, filters, out: Path, pause=0.25):
    """Download every page into out (resumable). Returns rows saved."""
    partial = out.with_suffix(".partial.csv")
    first = get_page(resource, filters, 0, page_size())
    total = int(first.get("total", 0))
    page = len(first["records"]) or page_size()

    have = 0
    if partial.exists():
        have = sum(1 for _ in open(partial)) - 1  # minus header row
        print(f"  resuming {filters.get('commodity', 'today')} at {have}/{total}", flush=True)
    else:
        pd.DataFrame(first["records"]).to_csv(partial, index=False)
        have = len(first["records"])

    with open(partial, newline="") as f:
        header = next(csv.reader(f))
    with open(partial, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
        for i, offset in enumerate(range(have, total, page), start=1):
            writer.writerows(get_page(resource, filters, offset, page)["records"])
            f.flush()
            time.sleep(pause)
            if i % 50 == 0:
                print(f"  {filters.get('commodity', 'today')}: {min(offset + page, total)}/{total}", flush=True)

    partial.rename(out)
    return total


def safe_name(name):
    return name.split("(")[0].strip().replace(" ", "_")


def fetch_history():
    for name in config.COMMODITIES:
        out = config.RAW_DIR / f"history_{safe_name(name)}.csv"
        if out.exists():
            print(f"skip {name} (already downloaded)")
            continue
        start = time.time()
        total = fetch_to_file(config.HISTORY_RESOURCE, {"state": config.STATE, "commodity": name}, out)
        print(f"{name}: {total} rows in {time.time() - start:.0f}s", flush=True)


def fetch_today():
    out = config.RAW_DIR / f"today_{date.today().isoformat()}.csv"
    total = fetch_to_file(config.TODAY_RESOURCE, {"state.keyword": config.STATE}, out)
    print(f"today: {total} rows -> {out.name}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--today", action="store_true", help="only download today's prices")
    args = ap.parse_args()
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    if not args.today:
        fetch_history()
    fetch_today()
