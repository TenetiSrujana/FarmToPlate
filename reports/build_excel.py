"""
Builds an Excel report for people who live in spreadsheets (officers, traders, managers).

    python -m reports.build_excel   ->  reports/FarmToPlate_Report.xlsx

Shows Excel skills: formatted tables, a pivot-style monthly matrix with a colour scale,
conditional formatting on alerts, native Excel charts, formulas and frozen headers.
"""
import sys
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.dataframe import dataframe_to_rows

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from analysis import insights as ins  # noqa: E402

OUT = config.EXPORT_DIR / "FarmToPlate_Report.xlsx"
HEAD = PatternFill("solid", fgColor="2E7D32")
WHITE_BOLD = Font(color="FFFFFF", bold=True)


def write_table(ws, df, start_row=1, title=None):
    r = start_row
    if title:
        ws.cell(r, 1, title).font = Font(bold=True, size=13, color="1B5E20")
        r += 2
    for i, row in enumerate(dataframe_to_rows(df, index=False, header=True)):
        for j, v in enumerate(row, start=1):
            c = ws.cell(r + i, j, v)
            if i == 0:
                c.fill, c.font = HEAD, WHITE_BOLD
                c.alignment = Alignment(horizontal="center", wrap_text=True)
    for j, col in enumerate(df.columns, start=1):
        width = max(len(str(col)), *(len(str(v)) for v in df[col].head(200))) + 2
        ws.column_dimensions[get_column_letter(j)].width = min(max(width, 10), 40)
    ws.freeze_panes = ws.cell(r + 1, 1)
    return r, r + len(df)  # header row, last row


def run():
    wb = Workbook()

    # 1. Summary
    ws = wb.active
    ws.title = "Summary"
    k = ins.kpis()
    k["vs_1y_%"] = (100 * (k["latest_per_kg"] - k["avg_1y_per_kg"]) / k["avg_1y_per_kg"]).round(1)
    head, last = write_table(ws, k, title="FarmToPlate: Telangana vegetable prices (₹ per kg, wholesale)")
    col = list(k.columns).index("vs_1y_%") + 1
    rng = f"{get_column_letter(col)}{head + 1}:{get_column_letter(col)}{last}"
    ws.conditional_formatting.add(rng, CellIsRule(operator="greaterThan", formula=["15"], fill=PatternFill("solid", fgColor="FFCDD2")))
    ws.conditional_formatting.add(rng, CellIsRule(operator="lessThan", formula=["-15"], fill=PatternFill("solid", fgColor="C8E6C9")))
    # Excel formulas, so the reader can see live calculations
    ws.cell(last + 2, 1, "Average latest price (formula)").font = Font(bold=True)
    pc = get_column_letter(list(k.columns).index("latest_per_kg") + 1)
    ws.cell(last + 2, 2, f"=ROUND(AVERAGE({pc}{head + 1}:{pc}{last}),2)")
    ws.cell(last + 3, 1, "Vegetables above normal (formula)").font = Font(bold=True)
    ws.cell(last + 3, 2, f'=COUNTIF({rng},">0")')

    # 2. Spike alerts
    ws = wb.create_sheet("Spike Alerts")
    a = ins.spike_alerts()
    head, last = write_table(ws, a, title="Early warning: this week vs the last 90 days")
    sc = get_column_letter(list(a.columns).index("status") + 1)
    for word, color in (("SPIKE", "EF9A9A"), ("Watch", "FFE0B2"), ("Falling", "C8E6C9")):
        ws.conditional_formatting.add(f"{sc}{head + 1}:{sc}{last}",
                                      CellIsRule(operator="equal", formula=[f'"{word}"'], fill=PatternFill("solid", fgColor=color)))
    chart = BarChart()
    chart.title, chart.y_axis.title = "Change vs normal (%)", "%"
    cc = list(a.columns).index("change_pct") + 1
    chart.add_data(Reference(ws, min_col=cc, min_row=head, max_row=last), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=head + 1, max_row=last))
    chart.height, chart.width = 8, 18
    ws.add_chart(chart, f"A{last + 3}")

    # 3. Monthly matrix (pivot) with a colour scale: the seasonal pattern at a glance
    ws = wb.create_sheet("Seasonality")
    s = ins.q("SELECT commodity, month, seasonal_index FROM v_seasonal_index")
    piv = s.pivot(index="commodity", columns="month", values="seasonal_index").reset_index()
    piv.columns = ["Vegetable"] + ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][: len(piv.columns) - 1]
    head, last = write_table(ws, piv, title="Seasonal index (100 = normal; green = cheap month, red = costly month)")
    ws.conditional_formatting.add(f"B{head + 1}:{get_column_letter(len(piv.columns))}{last}",
                                  ColorScaleRule(start_type="num", start_value=70, start_color="66BB6A",
                                                 mid_type="num", mid_value=100, mid_color="FFFFFF",
                                                 end_type="num", end_value=140, end_color="EF5350"))

    # 4. Monthly trend with a native line chart
    ws = wb.create_sheet("Monthly Trend")
    m = ins.q("SELECT commodity, year || '-' || printf('%02d', month) AS ym, avg_per_kg FROM v_monthly")
    mp = m.pivot(index="ym", columns="commodity", values="avg_per_kg").tail(36).reset_index()
    head, last = write_table(ws, mp, title="Average monthly price, last 36 months (₹/kg)")
    lc = LineChart()
    lc.title, lc.y_axis.title, lc.height, lc.width = "Monthly price trend", "₹/kg", 10, 26
    lc.add_data(Reference(ws, min_col=2, max_col=len(mp.columns), min_row=head, max_row=last), titles_from_data=True)
    lc.set_categories(Reference(ws, min_col=1, min_row=head + 1, max_row=last))
    ws.add_chart(lc, f"A{last + 3}")

    # 5. Market ranking
    ws = wb.create_sheet("Market Ranking")
    write_table(ws, ins.q("SELECT * FROM v_market_rank_30d ORDER BY commodity, cheap_rank"),
                title="Cheapest to costliest markets, latest 30 days")

    # 6. Family basket
    ws = wb.create_sheet("Family Basket")
    b = ins.basket_index().reset_index().rename(columns={"date": "week"})
    b["week"] = b["week"].dt.date
    write_table(ws, b.tail(104), title="Weekly vegetable basket for a family of four (₹, wholesale)")

    # 7. Data quality
    ws = wb.create_sheet("Data Quality")
    write_table(ws, ins.quality_log(), title="Cleaning steps and rows affected")

    config.EXPORT_DIR.mkdir(exist_ok=True)
    wb.save(OUT)
    print(f"saved {OUT}")


if __name__ == "__main__":
    run()
