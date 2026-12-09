"""PNG charts for the StoryMap, from the CSVs in outputs/.

    python scripts/make_charts.py      # after build_measures.py and vlw_baseline.py

Writes outputs/charts/*.png (1600 x 900 px).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import FuncFormatter, PercentFormatter  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
CHARTS = OUT / "charts"

# Reference categorical palette, fixed order; text and grid in neutral inks.
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
LINE_COLOR = {"capital_metro": BLUE, "vlse": ORANGE, "vlw": AQUA}
LINE_NAME = {"capital_metro": "Capital & Metro", "vlse": "Valley Line SE", "vlw": "Valley Line West"}
# Line-level dates from docs/STATIONS.md (checked against City sources 2026-12-08).
MILESTONES = {"capital_metro": [(2015.7, "Metro opened")],
              "vlse": [(2016.3, "construction"), (2023.85, "opened")],
              "vlw": [(2021.0, "construction")]}
TEXT, MUTED, GRID = "#191919", "#666666", "#e5e5e5"
SOURCE = "Data: City of Edmonton Open Data. Analysis: yeg-growth-atlas."

plt.rcParams.update({
    "font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 11, "text.color": TEXT,
    "axes.labelcolor": MUTED, "axes.edgecolor": GRID, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "xtick.major.size": 0, "ytick.major.size": 0, "legend.frameon": False,
    "figure.facecolor": "white", "axes.facecolor": "white", "savefig.dpi": 200,
    "text.parse_math": False,  # plain "$" in labels
})


def billions(v, _=None):
    """Format a number of billions as "$NNNB".

    Args:
        v: Value in billions of dollars.
        _: Tick position; unused, but matplotlib's formatter passes it.

    Returns:
        The label, e.g. "$239B".
    """
    return f"${v:,.0f}B"


def finish(fig, title, subtitle, note, name):
    """Add the title block and footnotes, then save the chart to outputs/charts.

    Args:
        fig: The matplotlib figure.
        title: Bold title line.
        subtitle: Grey line under the title.
        note: First footnote line (caveats); the data source is added below it.
        name: File name, e.g. "1_new_homes_near_lines.png".
    """
    fig.text(0.04, 0.955, title, ha="left", va="top", fontsize=15, fontweight="bold")
    fig.text(0.04, 0.875, subtitle, ha="left", va="top", fontsize=10.5, color=MUTED)
    fig.text(0.04, 0.05, note, ha="left", fontsize=8.5, color=MUTED)
    fig.text(0.04, 0.018, SOURCE, ha="left", fontsize=8.5, color=MUTED)
    CHARTS.mkdir(parents=True, exist_ok=True)
    path = CHARTS / name
    fig.savefig(path)
    plt.close(fig)
    print(f"wrote {path}")


def near_line_shares():
    """Chart 1: share of new homes within 800 m of each line, one panel per line."""
    rs = pd.read_csv(OUT / "ring_shares.csv")
    rs = rs[rs["within_m"] == 800]
    new = rs[rs["measure"] == "new_units_gross"].pivot(index="year", columns="group", values="share")
    base = rs[rs["measure"] == "residential_accounts_2012"].set_index("group")["share"]
    fig, axes = plt.subplots(1, 3, figsize=(8, 4.5), sharey=True)
    fig.subplots_adjust(left=0.09, right=0.98, top=0.70, bottom=0.21, wspace=0.08)
    for ax, g in zip(axes, ["capital_metro", "vlse", "vlw"]):
        c = LINE_COLOR[g]
        ax.plot(new.index, new[g], color=c, lw=2, marker="o", ms=3.5)
        ax.axhline(base[g], color=c, lw=1.2, ls=(0, (4, 3)))
        for x, label in MILESTONES[g]:
            ax.axvline(x, color=MUTED, lw=0.8, ls=":")
            ax.text(x + 0.2, 0.198, label, fontsize=8, color=MUTED, va="top")
        ax.set_title(LINE_NAME[g], loc="left", fontsize=11.5, fontweight="bold", color=TEXT, pad=18)
        ax.text(0, 1.02, f"dashed: its share of homes in 2012, {base[g]:.0%}", transform=ax.transAxes,
                fontsize=8.5, color=MUTED)
        ax.set_xlim(2008.5, 2026.5)
        ax.set_xticks([2010, 2014, 2018, 2022, 2026])
        ax.set_ylim(0, 0.2)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("Share of the city's new homes")
    fig.supxlabel("Year permitted", fontsize=10, color=MUTED, y=0.09)
    axes[0].set_yticks([0, 0.05, 0.10, 0.15, 0.20])
    axes[0].yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    finish(fig, "Share of Edmonton's new homes within 800 m of each line",
           "New homes permitted each year (gross) near stations, compared with each corridor's share of existing homes",
           "Corridors overlap downtown. Line dates: City of Edmonton. 2026 to Dec 7.",
           "1_new_homes_near_lines.png")


def city_value():
    """Chart 2: total assessed value as assessed and in 2025 dollars."""
    cw = pd.read_csv(OUT / "citywide_by_year.csv").dropna(subset=["value"])
    fig, ax = plt.subplots(figsize=(8, 4.5))
    fig.subplots_adjust(left=0.11, right=0.97, top=0.78, bottom=0.21)
    series = [("value", BLUE, "As assessed"), ("value_real", ORANGE, "In 2025 dollars")]
    for col, c, label in series:
        ax.plot(cw["year"], cw[col] / 1e9, color=c, lw=2, marker="o", ms=3.5, label=label)
    ax.set_ylim(0, 260)
    ax.set_ylabel("Total assessed value")
    ax.set_xlabel("Assessment year")
    ax.yaxis.set_major_formatter(FuncFormatter(billions))
    ax.set_xticks(range(2012, 2027, 2))
    ax.grid(axis="x", visible=False)
    ax.legend(loc="lower left", ncols=2, fontsize=9.5)
    first, last = cw.iloc[0], cw.iloc[-1]
    finish(fig, "Total assessed value of Edmonton property",
           f"{billions(first['value'] / 1e9)} → {billions(last['value'] / 1e9)} as assessed; "
           f"{billions(first['value_real'] / 1e9)} → {billions(last['value_real'] / 1e9)} in 2025 dollars "
           "(Alberta CPI)",
           "Assessment year N values property at July 1 of N−1, so 2026 is already in 2025 dollars. "
           "Includes tax-exempt property.",
           "2_city_value_over_time.png")


def vlw_stops():
    """Chart 3: homes permitted and development-permit homes per VLW stop."""
    f = sorted(OUT.glob("vlw_baseline_*.csv"))[-1]
    b = pd.read_csv(f)
    s = b[b["area_type"] == "vlw_stop"].reset_index(drop=True)  # east to west, station order
    measures = [("units_gross_2016_2026", BLUE, "Homes permitted, 2016–2026"),
                ("dp_dwellings_stated_2023_2026", ORANGE, "Homes in approved development permits, 2023–2026")]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    fig.subplots_adjust(left=0.27, right=0.97, top=0.80, bottom=0.21)
    y = range(len(s))
    h = 0.38
    n_down = int((s["share_within_800m_of_open_line"] > 0.5).sum())
    ax.axhspan(-0.5, n_down - 0.5, color="#f3f3f3", zorder=0)
    ax.text(3850, 1, "shaded: downtown stops already within 800 m of existing lines", fontsize=8.5,
            color=MUTED, ha="right", va="center")
    for i, (col, c, label) in enumerate(measures):
        ax.barh([v + (i - 0.5) * (h + 0.04) for v in y], s[col], height=h, color=c, label=label)
    ax.set_yticks(list(y))
    ax.set_yticklabels(s["area"], fontsize=9, color=TEXT)
    ax.invert_yaxis()
    ax.set_xlim(0, 3900)
    ax.set_xlabel("Homes (units)")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right", fontsize=9)
    finish(fig, "Valley Line West: new homes by stop, before opening",
           "Within 800 m of each stop, each area assigned to its nearest stop (east to west)",
           "Development-permit homes are read from permit text and may not all be built.",
           "3_vlw_stops.png")


def city_units():
    """Chart 4: homes permitted (up) and demolished (down) each year."""
    cw = pd.read_csv(OUT / "citywide_by_year.csv").dropna(subset=["units_gross"])
    fig, ax = plt.subplots(figsize=(8, 4.5))
    fig.subplots_adjust(left=0.11, right=0.97, top=0.78, bottom=0.21)
    ax.bar(cw["year"], cw["units_gross"], width=0.75, color=BLUE, label="New homes permitted")
    ax.bar(cw["year"], -cw["units_removed"], width=0.75, color=ORANGE, label="Homes demolished")
    ax.axhline(0, color=MUTED, lw=0.8)
    ax.axvline(2018.5, color=MUTED, lw=0.8, ls=":")
    ax.text(2018.6, ax.get_ylim()[1] * 0.97, "permit records\nchange from 2019", fontsize=8, color=MUTED,
            va="top")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{abs(v):,.0f}"))
    ax.set_ylabel("Homes (units)")
    ax.set_xlabel("Year permitted")
    ax.set_xticks(range(2009, 2027, 2))
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left", fontsize=9.5)
    finish(fig, "Homes permitted and demolished in Edmonton each year",
           "Building permits, gross units added (up) and removed (down)",
           "Permitted, not completed. 2026 to Dec 7.", "4_city_units_by_year.png")


def main() -> None:
    """Make all four charts."""
    near_line_shares()
    city_value()
    vlw_stops()
    city_units()


if __name__ == "__main__":
    main()
