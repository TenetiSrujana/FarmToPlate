"""
Step 3 of the pipeline: LOAD into a SQLite database, then build the SQL views.

    python -m etl.load
"""
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from etl.transform import clean, read_raw  # noqa: E402

SQL_DIR = config.ROOT / "sql"


def run():
    raw = read_raw()
    prices, quality = clean(raw)

    commodities = pd.DataFrame(
        [{"commodity": k, "telugu": v["telugu"], "hindi": v["hindi"]} for k, v in config.COMMODITIES.items()]
    )
    markets = (prices.groupby(["market", "district"]).size().reset_index(name="records"))

    con = sqlite3.connect(config.DB_PATH)
    con.executescript((SQL_DIR / "schema.sql").read_text())
    prices.drop(columns=["source_file"]).to_sql("prices", con, if_exists="append", index=False)
    commodities.to_sql("dim_commodity", con, if_exists="append", index=False)
    markets.to_sql("dim_market", con, if_exists="append", index=False)
    quality.assign(run_at=datetime.now().isoformat(timespec="seconds")).to_sql(
        "quality_log", con, if_exists="append", index=False)
    con.executescript((SQL_DIR / "views.sql").read_text())
    con.commit()

    n_raw, n_clean = len(raw), len(prices)
    span = f"{prices['date'].min()} to {prices['date'].max()}"
    con.close()
    print(f"raw rows: {n_raw:,} | clean rows: {n_clean:,} | markets: {len(markets)} | dates: {span}")
    print(quality[["step", "rows_affected"]].to_string(index=False))


if __name__ == "__main__":
    run()
