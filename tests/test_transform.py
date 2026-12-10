"""Tests for the cleaning rules.   Run: pytest"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etl.transform import clean, season  # noqa: E402


def raw(rows):
    base = {"state": "Telangana", "district": "Rangareddi", "market": "Bowenpally APMC", "commodity": "Tomato",
            "variety": "Local", "grade": "FAQ", "source_file": "test.csv"}
    return pd.DataFrame([{**base, **r} for r in rows])


def normal_rows(n=40):
    return [{"arrival_date": f"{(i % 28) + 1:02d}/0{(i % 9) + 1}/2025", "min_price": "1800",
             "max_price": "2200", "modal_price": str(2000 + i)} for i in range(n)]


def test_swapped_min_max_is_fixed():
    df, log = clean(raw(normal_rows() + [{"arrival_date": "01/10/2025", "min_price": "3000", "max_price": "1000", "modal_price": "2000"}]))
    assert (df["min_price"] <= df["max_price"]).all()
    assert log.set_index("step").at["Fix swapped min/max", "rows_affected"] == 1


def test_zero_price_and_bad_date_dropped():
    df, _ = clean(raw(normal_rows() + [{"arrival_date": "01/10/2025", "min_price": "0", "max_price": "0", "modal_price": "0"},
                                       {"arrival_date": "not a date", "min_price": "1", "max_price": "2", "modal_price": "2"}]))
    assert len(df) == 40


def test_duplicates_removed():
    df, _ = clean(raw(normal_rows() + normal_rows()[:5]))
    assert len(df) == 40


def test_typing_error_outlier_removed():
    df, _ = clean(raw(normal_rows() + [{"arrival_date": "02/10/2025", "min_price": "90000", "max_price": "95000", "modal_price": "92000"}]))
    assert df["modal_price"].max() < 10000


def test_price_per_kg_and_names():
    df, _ = clean(raw(normal_rows(1)))
    assert df.loc[0, "price_per_kg"] == 20.0
    assert df.loc[0, "market"] == "Bowenpally"


def test_seasons():
    assert season(7).startswith("Kharif") and season(12).startswith("Rabi") and season(4).startswith("Summer")


def test_rythu_bazar_names_are_merged_and_typed():
    from etl.transform import standard_market
    assert standard_market("Kukatpally,Rbz") == standard_market("Kukatpally(Rythu Bazar)") == ("Kukatpally Rythu Bazar", "Rythu Bazar")
    assert standard_market("Mehndipatnam(Rythu Bazar)")[0] == standard_market("Rythu Bazar Mehdipatnam")[0]
    assert standard_market("Vantamamidi APMC") == ("Vantamamidi", "APMC mandi")
    assert standard_market("Apmc Patancheru") == ("Patancheru", "APMC mandi")
