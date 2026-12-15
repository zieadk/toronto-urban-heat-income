# /// script
# requires-python = ">=3.11"
# dependencies = ["pandas", "geopandas", "matplotlib", "sqlalchemy", "psycopg2-binary"]
# ///
"""Maps and the surface-versus-air scatter for the report, drawn from the analysis tables.
"""

import os
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import TwoSlopeNorm
from matplotlib.patheffects import withStroke
from sqlalchemy import create_engine

REPO = Path(__file__).resolve().parent.parent
OUT_DIR = REPO / "figures"
engine = create_engine(f"postgresql+psycopg2:///{os.environ.get('PGDATABASE', 'ggr381_project')}")

# Downtown core = the high-rise central neighbourhoods the report discusses: the seven 2022 downtown
# neighbourhoods (164-170) plus North St.James Town (74). Ours, not the City's Downtown Plan boundary.
DOWNTOWN = [164, 165, 166, 167, 168, 169, 170, 74]
# ECCC Toronto City (climate ID 6158355, station 31688): coordinates from the station's bulk CSV
# (Longitude (x), Latitude (y)), given to 0.01 degrees.
STATION_LONLAT = (-79.40, 43.67)
# Orientation labels, anchored like the notebook's maps
PLACES = {"North York": "Yonge-Doris", "Etobicoke": "Etobicoke City Centre",
          "Scarborough": "Bendale-Glen Andrew"}
LAKE = REPO / "data/raw/ontario-hydro-network/lake-ontario-4326.geojson"

plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
                     "font.size": 8, "pdf.fonttype": 42, "svg.fonttype": "none"})
HALO = [withStroke(linewidth=2.5, foreground="white")]


def save(fig, name):
    fig.savefig(OUT_DIR / f"{name}.png", dpi=200, bbox_inches="tight")
    print(f"wrote figures/{name}.png")


def study_area():
    hoods = gpd.read_postgis("SELECT neighbourhood_id, name, geom FROM neighbourhood", engine,
                             geom_col="geom").to_crs(32617)  # UTM 17N: metres, same as the Landsat grid
    assert len(hoods) == 158
    lake = gpd.read_file(LAKE).to_crs(32617).simplify(15)  # 15 m: invisible at this scale, keeps the PDF small
    station = gpd.GeoSeries(gpd.points_from_xy([STATION_LONLAT[0]], [STATION_LONLAT[1]]), crs=4326).to_crs(32617)
    core = hoods[hoods["neighbourhood_id"].isin(DOWNTOWN)]
    assert len(core) == len(DOWNTOWN)

    x0, y0, x1, y1 = hoods.total_bounds
    xlim, ylim = (x0 - 1500, x1 + 1500), (y0 - 4500, y1 + 1500)
    fig, ax = plt.subplots(figsize=(6.8, 6.8 * (ylim[1] - ylim[0]) / (xlim[1] - xlim[0])))
    fig.subplots_adjust(0, 0, 1, 1)
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    hoods.plot(ax=ax, facecolor="#e9e6df", edgecolor="#8a8a8a", linewidth=0.3)
    core.plot(ax=ax, facecolor="#f2b38f", edgecolor="#b4532a", linewidth=0.5)
    # lake on top: some neighbourhood polygons run up to 48% into the lake
    lake.plot(ax=ax, facecolor="#cfe1ee", edgecolor="#7aa6c2", linewidth=0.4)
    ax.plot(station.x, station.y, marker="^", markersize=7, color="#1d3557", markeredgecolor="white",
            markeredgewidth=0.6, linestyle="none")
    ax.annotate("Toronto City station", (station.x.iloc[0], station.y.iloc[0]),
                xytext=(-7, 5), textcoords="offset points", ha="right", fontsize=7, path_effects=HALO)

    pts = hoods.set_index("name").geometry.representative_point()
    for label, name in PLACES.items():
        ax.annotate(label, (pts[name].x, pts[name].y), ha="center", va="center", fontsize=8,
                    fontweight="bold", path_effects=HALO)
    cx, cy = core.dissolve().geometry.iloc[0].centroid.coords[0]
    ax.annotate("Downtown core", (cx, cy), xytext=(cx + 6000, cy - 3500), fontsize=8, fontweight="bold",
                path_effects=HALO, arrowprops={"arrowstyle": "-", "color": "#b4532a", "lw": 0.6})
    ax.text(0.55, 0.12, "Lake Ontario", transform=ax.transAxes, ha="center", fontsize=9, style="italic",
            color="#3d6f8f")

    # scale bar (10 km) and north arrow; UTM 17N is close enough to true north over the city
    sx, sy = x1 - 12000, y0 - 3000
    ax.plot([sx, sx + 10000], [sy, sy], color="black", lw=1.5, solid_capstyle="butt")
    for t in (sx, sx + 5000, sx + 10000):
        ax.plot([t, t], [sy, sy + 500], color="black", lw=0.8)
    for t, label in ((0, "0"), (5000, "5"), (10000, "10 km")):
        ax.text(sx + t, sy + 900, label, ha="center", fontsize=7)
    ax.annotate("N", xy=(x1 - 300, y1 - 500), xytext=(x1 - 300, y1 - 4500), ha="center", fontsize=9,
                fontweight="bold", arrowprops={"arrowstyle": "-|>", "color": "black", "lw": 1})
    ax.set_aspect("equal")
    ax.set_axis_off()
    save(fig, "study_area")
    plt.close(fig)


def surface_vs_air():
    air = pd.read_csv(REPO / "data/derived/landsat_shortlist.csv", dtype={"date": str}).query("recommended")
    ref = pd.read_sql("SELECT observation_date::text AS date, avg(mean_lst - anomaly_c) AS surface_c "
                      "FROM heat_observation GROUP BY 1", engine)
    d = ref.merge(air[["date", "air_temp_11lst_c", "heat_warning_criteria"]], on="date")
    assert len(d) == 31
    d["gap"] = d["surface_c"] - d["air_temp_11lst_c"]
    print(f"gap {d['gap'].min():.1f} to {d['gap'].max():.1f} °C, median {d['gap'].median():.1f}; "
          f"r = {d['surface_c'].corr(d['air_temp_11lst_c']):.2f}")

    lo, hi = 15, 46
    fig, ax = plt.subplots(figsize=(3.3, 3.0))
    ax.plot([lo, 35], [lo, 35], ls="--", color="grey", lw=0.8)
    ax.text(34.5, 32.2, "surface = air", color="grey", ha="right", fontsize=7)
    for flag, color, label in [(False, "#457b9d", "other summer day"), (True, "#e63946", "heat-warning conditions")]:
        s = d[d["heat_warning_criteria"] == flag]
        ax.scatter(s["air_temp_11lst_c"], s["surface_c"], s=22, color=color, alpha=0.9, edgecolor="white",
                   linewidth=0.4, label=f"{label} ({len(s)})")
    ax.set_xlim(lo, 35)
    ax.set_ylim(lo, hi)
    ax.set_xlabel("Air temperature, Toronto City station, noon (°C)")
    ax.set_ylabel("Surface temperature, typical neighbourhood (°C)")
    ax.text(0.04, 0.96, f"surface {d['gap'].min():.0f}–{d['gap'].max():.0f} °C hotter than air\n"
            f"(median {d['gap'].median():.0f} °C)", transform=ax.transAxes, va="top", fontsize=7)
    ax.legend(loc="lower right", fontsize=7, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    save(fig, "surface_vs_air")
    plt.close(fig)


def analysis_hoods():
    # UTM 17N; outlines simplified so the PDFs stay small
    hoods = gpd.read_postgis("SELECT * FROM analysis_table ORDER BY neighbourhood_id", engine, geom_col="geom").to_crs(32617)
    assert len(hoods) == 158 and hoods["heat_anomaly_c"].notna().all()
    return hoods.set_geometry(hoods.geometry.simplify(20)), gpd.read_file(LAKE).to_crs(32617).simplify(30)


def choropleth(ax, hoods, lake, column, title, cmap, unit, norm=None):
    # one map, colour bar under it, lake drawn on top
    hoods.plot(column=column, cmap=cmap, ax=ax, edgecolor="white", linewidth=0.15, legend=True,
               legend_kwds={"orientation": "horizontal", "shrink": 0.55, "pad": 0.02, "aspect": 30, "label": unit},
               **({"norm": norm} if norm is not None else {}))  # geopandas draws a 0-1 bar if handed norm=None
    x0, y0, x1, y1 = hoods.total_bounds
    lake.plot(ax=ax, facecolor="#e8f0f5", edgecolor="none")  # some neighbourhood polygons run into the lake
    ax.set_xlim(x0 - 500, x1 + 500)
    ax.set_ylim(y0 - 500, y1 + 500)
    pts = hoods.set_index("name").geometry.representative_point()
    for label, name in (PLACES | {"Downtown": "Yonge-Bay Corridor"}).items():
        ax.annotate(label, (pts[name].x, pts[name].y), ha="center", va="center", fontsize=6.5, fontweight="bold",
                    path_effects=HALO)
    ax.set_title(title, fontsize=9)
    ax.set_axis_off()


def income_heat_maps():
    hoods, lake = analysis_hoods()
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.3))
    choropleth(axes[0], hoods, lake, "low_income_pct", "Low-income share (LIM-AT, 2021)", "Purples", "% of people")
    lim = float(hoods["heat_anomaly_c"].abs().max())
    choropleth(axes[1], hoods, lake, "heat_anomaly_c", "Summer surface heat, 2023–2026", "RdBu_r",
               "°C hotter (+) or cooler (−) than the typical neighbourhood", TwoSlopeNorm(vcenter=0, vmin=-lim, vmax=lim))
    fig.tight_layout()
    save(fig, "income_heat_maps")
    plt.close(fig)


def residual_maps():
    hoods, lake = analysis_hoods()
    y = hoods["heat_anomaly_c"].to_numpy()

    def residual(columns):  # ordinary least squares with an intercept
        X = np.column_stack([np.ones(len(hoods))] + [hoods[c].to_numpy() for c in columns])
        return y - X @ np.linalg.lstsq(X, y, rcond=None)[0]

    hoods = hoods.assign(before=residual(["canopy_pct", "impervious_pct"]),
                         after=residual(["canopy_pct", "impervious_pct", "building_pct", "bldg_height_m"]))
    lim = float(hoods[["before", "after"]].abs().max().max())
    norm = TwoSlopeNorm(vcenter=0, vmin=-lim, vmax=lim)
    unit = "°C hotter (+) or cooler (−) than predicted"
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.3))
    choropleth(axes[0], hoods, lake, "before", "Unexplained by tree canopy and paving", "RdBu_r", unit, norm)
    choropleth(axes[1], hoods, lake, "after", "…after adding building cover and height", "RdBu_r", unit, norm)
    fig.tight_layout()
    save(fig, "residual_maps")
    plt.close(fig)


if __name__ == "__main__":
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for figure in (study_area, surface_vs_air, income_heat_maps, residual_maps):
        if not sys.argv[1:] or figure.__name__ in sys.argv[1:]:
            figure()
