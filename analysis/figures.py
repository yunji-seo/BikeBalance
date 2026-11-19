"""Render shareable aggregate figures. Matplotlib is an analysis-only dependency."""
from pathlib import Path
from textwrap import fill

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import pandas as pd

HERE = Path(__file__).resolve().parent
BLUE, ORANGE = "#165888", "#ad4f17"


def figures():
    panel = pd.read_parquet(HERE / "local/station_hour.parquet")
    od = pd.read_parquet(HERE / "local/od.parquet")
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.8), sharey=True, layout="constrained")
    for ax, weekend in zip(axes, [False, True]):
        rows = panel.loc[panel.weekday.ge(5).eq(weekend)]
        by_hour = rows.groupby("hour")[["departures", "arrivals"]].mean()
        for col, color in [("departures", BLUE), ("arrivals", ORANGE)]:
            ax.plot(by_hour.index, by_hour[col], color=color, label=col.capitalize(), linewidth=2.4)
        ax.set(title="Weekend" if weekend else "Weekday", xlabel="Hour in Cambridge",
               xticks=[0, 4, 8, 12, 16, 20, 23], xlim=(0, 23), ylim=(0, None))
        ax.grid(axis="y", alpha=.2)
        ax.spines[["right", "top"]].set_visible(False)
    axes[0].set_ylabel("Completed trips per station-hour")
    axes[1].legend(frameon=False)
    fig.suptitle("Pickups and returns across 18 Cambridge stations", fontsize=15)
    fig.savefig(HERE / "hourly.png", dpi=160)
    plt.close(fig)

    top = od.dropna(subset=["start_station_id", "end_station_id"]).head(6).iloc[::-1]
    labels = [fill(f"{r.start_station_name}  →  {r.end_station_name}", 51)
              for r in top.itertuples()]
    fig, ax = plt.subplots(figsize=(10, 4.6), layout="constrained")
    bars = ax.barh(range(len(top)), top.rides, color=BLUE)
    ax.set(yticks=range(len(top)), yticklabels=labels, xlabel="Completed rides",
           title="Most traveled directed station pairs touching the study area")
    ax.bar_label(bars, padding=4)
    ax.set_xlim(0, top.rides.max() * 1.13)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.spines[["right", "top", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    fig.savefig(HERE / "od.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    figures()
