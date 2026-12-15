# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "marimo",
#     "pandas==3.0.6",
#     "geopandas==1.2.0",
#     "matplotlib==3.11.2",
#     "sqlalchemy==2.1.1",
#     "psycopg2-binary==2.9.13",
#     "altair==6.3.0",
#     "scipy==1.18.1",
#     "statsmodels==0.15.0",
#     "libpysal==4.15.0",
#     "esda==2.10.0",
#     "spreg==1.9.1",
#     "rasterio==1.5.1",
# ]
# ///

import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")

with app.setup(hide_code=True):
    import os
    import sys

    import altair as alt
    import esda
    import geopandas as gpd
    import marimo as mo
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    import rasterio
    import spreg
    import statsmodels.formula.api as smf
    from libpysal.weights import KNN, DistanceBand, Queen, min_threshold_distance
    from matplotlib.colors import TwoSlopeNorm
    from matplotlib.patheffects import withStroke
    from rasterio.features import rasterize
    from rasterio.windows import from_bounds
    from scipy import stats
    from sqlalchemy import create_engine
    from statsmodels.stats.outliers_influence import variance_inflation_factor


@app.cell(hide_code=True)
def _():
    engine = create_engine(f"postgresql+psycopg2:///{os.environ.get('PGDATABASE', 'ggr381_project')}")
    repo = mo.notebook_dir().parent
    tables_dir = repo / "data" / "derived"
    raster_dir = repo / "data" / "interim"  # gitignored: the pixel pictures are skipped where it's missing
    return engine, raster_dir, repo, tables_dir


@app.cell(hide_code=True)
def _(conclusion_numbers):
    _c = conclusion_numbers
    mo.vstack([
        mo.md("""
        # Are lower-income neighbourhoods in Toronto hotter in summer, measured by satellite surface temperature?

        GGR381 group project · Toronto's 158 neighbourhoods · summer satellite surface temperature, 2023–2026
        """),
        mo.callout(mo.md(f"""
        **The short answer**

        1. **On its own, no.** Across the 158 neighbourhoods, the share of people on low income has almost
           nothing to do with summer surface heat (correlation {_c['r_income']:.2f}).
        2. **But the reasons cancel out.** Lower-income neighbourhoods are denser, with fewer trees and more
           paving, which makes their surfaces hotter (about {_c['indirect_10']:+.1f} °C per 10 points of low income,
           through trees and paving). Many of them are also the dense downtown high-rise areas, and tall buildings
           make the ground read cooler, which hides it.
        3. **Comparing like with like,** same trees, same building cover, same building height, lower-income
           neighbourhoods come out slightly hotter at the surface: {_c['li_10']:+.2f} °C per 10 points of low income
           ({_c['li_range']:+.1f} °C between the neighbourhoods with the smallest and largest low-income share). That is
           consistent with our hypothesis, but small, and it shrinks to {_c['sp_10']:+.2f} °C per 10 points
           when we allow for neighbouring areas being alike.
        4. **Household income tells it cleanly:** richer neighbourhoods have cooler surfaces, and all of that runs
           through having more trees and less paving.
        5. **What goes with a hotter surface:** more paving and building cover, fewer trees, and shorter buildings (tall ones read cooler from space). Whether that's their shade, we couldn't prove.
        """), kind="info"),
        mo.md("""
        **How to read this.** The question has a pathway behind it, which the notebook tests one link at a time:
        **lower income → denser → fewer trees and more paving → hotter surface.** Section 1 shows how we turned
        satellite images into one surface-heat number per neighbourhood, and section 2 maps it next to income and
        the built environment. Section 3 asks the question directly; section 4 checks each link of the pathway;
        sections 5–7 explain why the high-rise downtown breaks it; section 8 gives the answer. Each section ends
        with what it means in plain words; the tables behind it are in the grey **details** boxes, for anyone who
        wants them. Words like *anomaly* or *p-value* are explained in the glossary at the end.
        """),
    ])
    return


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 1. How we built it

    Nine public datasets (City of Toronto, Statistics Canada via the City, USGS Landsat, Environment
    Canada, Ontario Hydro Network) go into a **PostgreSQL + PostGIS spatial database**. Spatial SQL
    (overlaps, areas, distances) turns them into one row per neighbourhood: its income, tree cover,
    paving, buildings, distance to the lake, and summer surface heat. This notebook reads that table.
    """)
    return


@app.cell(hide_code=True)
def _(repo):
    mo.image(repo / "docs" / "diagrams" / "architecture.svg", width=620)
    return


@app.cell(hide_code=True)
def _():
    mo.md("""
    ### Heat: from satellite pixels to one number per neighbourhood

    **Heat here is land surface temperature (LST):** how hot the ground, roofs and roads are, measured
    from space by the Landsat 8 and 9 satellites' thermal camera (30 m pixels), not the air temperature
    a weather station reports. The satellites pass over Toronto at about noon (11:57–12:04 local time across the 46 scenes).

    1. **One pass (left).** We kept every June–August pass from 2023 to 2026 where at least 140 of the
       158 neighbourhoods were cloud-free: 31 passes. Clouds and their shadows are masked out (blank).
    2. **Make passes comparable.** A 33 °C day and a 25 °C day can't be averaged directly, so each pass is
       turned into an **anomaly**: how much hotter or cooler each place was than that day's typical
       neighbourhood. Red is hotter than typical, blue cooler.
    3. **Average the 31 passes (middle),** then **average the pixels inside each neighbourhood (right).**
       That right-hand map is the number the whole analysis tries to explain.
    """)
    return


@app.cell(hide_code=True)
def _(engine, hoods_m, raster_dir):
    _tifs = sorted((raster_dir / "landsat").glob("lst_qa_*.tif"))
    mo.stop(not _tifs, mo.callout(mo.md(
        "The satellite pixel files aren't on this computer (`data/interim/landsat/`, made by "
        "`scripts/landsat_zonal.py`), so the pixel maps are skipped. The rest of the notebook doesn't need them."),
        kind="warn"))
    _refs = pd.read_sql("SELECT observation_date::text AS d, avg(mean_lst - anomaly_c) AS ref "
                        "FROM heat_observation GROUP BY 1", engine).set_index("d")["ref"]
    _sum = _count = None
    for _tif in _tifs:
        _date = _tif.stem.removeprefix("lst_qa_")
        with rasterio.open(_tif) as _src:
            _dn, _qa = _src.read(1), _src.read(2)
            pixel_transform = _src.transform
        # clear (QA bits 0-4 off), has a temperature, not water (bit 7); DN to degrees C as in landsat_zonal.py
        _ok = ((_qa & 0b11111) == 0) & (_dn > 0) & ((_qa & 0b10000000) == 0)
        _lst = np.where(_ok, _dn * 0.00341802 + 149 - 273.15, np.nan)
        if _date == "2023-06-17":
            one_pass_lst = _lst
        _anom = np.where(_ok, _lst - _refs[_date], 0.0)
        _sum = _anom if _sum is None else _sum + _anom
        _count = _ok.astype(int) if _count is None else _count + _ok
    _inside = rasterize(((g, 1) for g in hoods_m.geometry), out_shape=_sum.shape, transform=pixel_transform,
                        fill=0, dtype="uint8").astype(bool)
    pixel_anomaly = np.where(_inside & (_count > 0), _sum / np.maximum(_count, 1), np.nan)
    one_pass_lst = np.where(_inside, one_pass_lst, np.nan)
    pixel_extent = (pixel_transform.c, pixel_transform.c + pixel_transform.a * _sum.shape[1],
                    pixel_transform.f + pixel_transform.e * _sum.shape[0], pixel_transform.f)
    return one_pass_lst, pixel_anomaly, pixel_extent


@app.cell(hide_code=True)
def _(hoods_m, one_pass_lst, pixel_anomaly, pixel_extent, places):
    _fig, _axes = plt.subplots(1, 3, figsize=(16, 4.6))
    _norm = TwoSlopeNorm(vcenter=0, vmin=-8, vmax=8)
    _im = _axes[0].imshow(one_pass_lst, extent=pixel_extent, cmap="inferno", vmin=20, vmax=50)
    _fig.colorbar(_im, ax=_axes[0], shrink=0.7, label="°C")
    _axes[0].set_title("1. One pass: 17 June 2023, surface temperature")
    _im = _axes[1].imshow(pixel_anomaly, extent=pixel_extent, cmap="RdBu_r", norm=_norm)
    _fig.colorbar(_im, ax=_axes[1], shrink=0.7, label="°C vs typical neighbourhood")
    _axes[1].set_title("2. Average of 31 passes, as anomalies")
    for _ax in _axes[:2]:
        hoods_m.boundary.plot(ax=_ax, color="black", linewidth=0.15)
        label_places(_ax, places)
        _ax.set_axis_off()
    draw_map(_axes[2], hoods_m, "heat_anomaly_c", "3. Neighbourhood average (what we analyse)", "RdBu_r",
             places, norm=_norm, unit="°C vs typical neighbourhood")
    _fig.tight_layout()
    _fig
    return


@app.cell(hide_code=True)
def _(hoods_m, places):
    _fig, _ax = plt.subplots(figsize=(6.5, 4.6))
    draw_map(_ax, hoods_m, "n_passes", "Cloud-free passes behind each neighbourhood's number", "Blues", places,
             unit="passes (of 31)")
    mo.hstack([_fig, mo.md("""
    **Not every neighbourhood is clear on every pass.** One of the two satellite tracks over Toronto keeps
    clipping north-west Etobicoke at the edge of its image, so those neighbourhoods' numbers rest on about
    16 passes instead of 31. Each neighbourhood is averaged over the passes where it was clear.

    The "typical neighbourhood" each pass is compared with is the average of the 102 neighbourhoods that
    are clear in all 31 passes, so it's the same set of places every day.
    """)], widths=[1.3, 1])
    return


@app.cell(hide_code=True)
def _(engine, tables_dir):
    _air = pd.read_csv(tables_dir / "landsat_shortlist.csv", dtype={"date": str}).query("recommended")
    _ref = pd.read_sql("SELECT observation_date::text AS date, avg(mean_lst - anomaly_c) AS surface_c "
                       "FROM heat_observation GROUP BY 1", engine)
    _d = _ref.merge(_air[["date", "air_temp_11lst_c", "heat_warning_criteria"]], on="date")
    _d = _d.assign(gap=_d["surface_c"] - _d["air_temp_11lst_c"],
                   day=np.where(_d["heat_warning_criteria"], "heat-warning conditions", "other summer day"))
    assert len(_d) == 31
    _lo, _hi = 15, 46
    _points = alt.Chart(_d).mark_circle(size=80, opacity=0.85).encode(
        x=alt.X("air_temp_11lst_c:Q", title="Air temperature at Toronto City station, noon (°C)", scale=alt.Scale(domain=[_lo, 35], nice=False)),
        y=alt.Y("surface_c:Q", title="Surface temperature, typical neighbourhood (°C)", scale=alt.Scale(domain=[_lo, _hi], nice=False)),
        color=alt.Color("day:N", title=None, scale=alt.Scale(domain=["other summer day", "heat-warning conditions"],
                                                            range=["#457b9d", "#e63946"]),
                        legend=alt.Legend(orient="bottom", labelLimit=220)),
        tooltip=["date:N", alt.Tooltip("air_temp_11lst_c:Q", format=".1f", title="air °C"),
                 alt.Tooltip("surface_c:Q", format=".1f", title="surface °C"), alt.Tooltip("gap:Q", format=".1f", title="gap °C")],
    )
    _same = alt.Chart(pd.DataFrame({"x": [_lo, 35], "y": [_lo, 35]})).mark_line(strokeDash=[5, 4], color="grey").encode(x="x:Q", y="y:Q")
    _label = alt.Chart(pd.DataFrame({"x": [33], "y": [31.5], "t": ["surface = air"]})).mark_text(color="grey", align="right").encode(
        x="x:Q", y="y:Q", text="t:N")
    mo.hstack([
        (_same + _label + _points).properties(width=380, height=330),
        mo.md(f"""
        ### Surface temperature is not air temperature

        Each dot is one of the 31 passes: the air temperature at Environment Canada's Toronto City station at
        noon (the overpass time), against the surface temperature of the typical neighbourhood from the satellite.
        Every dot sits far above the dashed "surface = air" line: on these clear summer days the surface ran
        **{_d['gap'].min():.0f} to {_d['gap'].max():.0f} °C hotter than the air** (median {_d['gap'].median():.0f} °C),
        because sun-baked roofs and roads get much hotter than the air above them. The two still rise together
        (correlation {_d['surface_c'].corr(_d['air_temp_11lst_c']):.2f}): hotter days have hotter surfaces.

        So the neighbourhood differences in this notebook are differences in how hot the **ground** gets, which
        drives how much heat the neighbourhood gives back to the air and to people, but they are not air
        temperatures. Toronto has only three active Environment Canada stations (two of them hourly), so there is no open
        neighbourhood-level air temperature to compare with. The closest evidence is a network of 114 air
        sensors across Toronto (Li et al. 2026): it agrees with us that parks cool and built-up land warms, but
        it puts the high-rise downtown core *hottest* in the air, where our surface data has it mid-to-cool.
        """),
    ], widths=[1.1, 1])
    return


@app.cell(hide_code=True)
def _():
    mo.md("""
    ### The other ingredients

    | What | Source | How it became a neighbourhood number |
    |---|---|---|
    | Low-income share (% of people below the low-income line, LIM-AT) and median household income | 2021 Census, City of Toronto neighbourhood profiles | attribute join on neighbourhood |
    | Tree canopy and paving (impervious: roads, buildings, parking) | City's 2018 Forest and Land Cover | sum of each land-cover class's area per neighbourhood |
    | Building cover (% of land under a building) | City's Building Outlines (557,694 footprints) | overlap with each neighbourhood, merged, area |
    | Building height, volume and shadow | City's 3D Massing (2025, 428,184 building parts) | 3 m height map, averaged over each neighbourhood |
    | Distance to Lake Ontario | Ontario Hydro Network | centroid-to-shore distance |
    """)
    return


@app.cell(hide_code=True)
def _(engine):
    hoods = gpd.read_postgis("SELECT * FROM analysis_table ORDER BY neighbourhood_id", engine, geom_col="geom")
    assert len(hoods) == 158 and hoods["heat_anomaly_c"].notna().all()
    hoods = hoods.assign(log_volume=np.log1p(hoods["bldg_volume_m"]),  # built volume is skewed
                         median_income_k=hoods["median_income"] / 1000)
    hoods_m = hoods.to_crs(32617)  # metres (UTM 17N), so the maps aren't squashed
    _anchor = {"Downtown": "Yonge-Bay Corridor", "North York": "Yonge-Doris",
               "Etobicoke": "Etobicoke City Centre", "Scarborough": "Bendale-Glen Andrew"}
    _pts = hoods_m.set_index("name").geometry.representative_point()
    places = {_label: (_pts[_name].x, _pts[_name].y) for _label, _name in _anchor.items()}
    return hoods, hoods_m, places


@app.function(hide_code=True)
def label_places(ax, places):
    """Orientation labels on a Toronto map (places: label -> (x, y) in the map's coordinates)."""
    for _label, (_x, _y) in places.items():
        ax.annotate(_label, (_x, _y), ha="center", va="center", fontsize=8, fontweight="bold",
                    path_effects=[withStroke(linewidth=2.5, foreground="white")])
    ax.text(0.72, 0.04, "Lake Ontario", transform=ax.transAxes, ha="center", fontsize=8, style="italic",
            color="steelblue")


@app.function(hide_code=True)
def draw_map(ax, gdf, column, title, cmap, places, norm=None, unit=""):
    """Neighbourhood choropleth with a labelled colour bar and orientation labels."""
    # pass norm only when given: geopandas draws a 0-1 colour bar if it receives norm=None
    gdf.plot(column=column, cmap=cmap, ax=ax, edgecolor="white", linewidth=0.2, legend=True,
             legend_kwds={"shrink": 0.7, "label": unit}, **({"norm": norm} if norm is not None else {}))
    label_places(ax, places)
    ax.set_title(title)
    ax.set_axis_off()


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 2. What Toronto looks like

    The heat map (top middle) is in °C so it's easy to read: the neighbourhood's average surface temperature
    across the passes. Already you can see the pattern the rest of the notebook pulls apart. The hottest neighbourhoods (Humber Summit, Briar Hill-Belgravia, Junction-Wallace Emerson) are low-rise areas in the north-west with about 10% tree cover and 70% paving. The coolest are on the lake with tall buildings (Humber Bay Shores, St Lawrence-East Bayfront-The Islands), very leafy (High Park-Swansea, Bridle Path-Sunnybrook-York Mills, around 50% tree cover) or barely paved (Morningside Heights, 19% paving). The downtown core, despite being almost all hard surface, is *not* among the hottest, and several lower-income neighbourhoods are there.
    """)
    return


@app.cell(hide_code=True)
def _(hoods_m, places):
    _maps = [
        ("low_income_pct", "Low-income share", "Purples", "% of people"),
        ("mean_lst_c", "Summer surface temperature", "inferno", "°C"),
        ("canopy_pct", "Tree canopy", "Greens", "% of land"),
        ("impervious_pct", "Paving and buildings (impervious)", "Greys", "% of land"),
        ("building_pct", "Building cover", "Oranges", "% of land"),
        ("bldg_height_m", "Average building height", "YlGnBu", "metres"),
    ]
    _fig, _axes = plt.subplots(2, 3, figsize=(16, 8.5))
    for _ax, (_col, _title, _cmap, _unit) in zip(_axes.flat, _maps):
        draw_map(_ax, hoods_m, _col, _title, _cmap, places, unit=_unit)
    _fig.tight_layout()
    _fig
    return


@app.cell(hide_code=True)
def _(correlations):
    mo.md(f"""
    ## 3. Step one: does low income go with surface heat?

    Each dot is a neighbourhood. If lower-income neighbourhoods were hotter, the dots would rise to the
    right. They don't: the line is almost flat (correlation **{correlations.loc['low_income_pct', 'pearson_r']:.2f}**,
    where 0 is no relationship and ±1 a perfect one). The colour is average building height. Among
    the lower-income neighbourhoods on the right, the high-rise ones (dark blue, mostly downtown) sit well
    below the line, cooler than typical, while most low-rise ones sit around or above it. Those tall, cool,
    lower-income neighbourhoods pull the line down; that is the story of this notebook.
    """)
    return


@app.cell(hide_code=True)
def _(hoods):
    _groups = ["low-rise (under 10 m)", "mid-rise (10–20 m)", "high-rise (20 m and up)"]
    _data = hoods.drop(columns="geom").assign(
        building_type=pd.cut(hoods["bldg_height_m"], [0, 10, 20, np.inf], labels=_groups).astype(str))
    _base = alt.Chart(_data)
    _dots = _base.mark_circle(size=70, opacity=0.85, stroke="white", strokeWidth=0.4).encode(
        x=alt.X("low_income_pct:Q", title="Low-income share (% of people)", scale=alt.Scale(zero=False)),
        y=alt.Y("heat_anomaly_c:Q", title="Summer surface heat (°C vs typical neighbourhood)"),
        color=alt.Color("building_type:N", title="Average building height",
                        scale=alt.Scale(domain=_groups, range=["#f4a261", "#2a9d8f", "#1d3557"]), sort=_groups,
                        legend=alt.Legend(labelLimit=220, titleLimit=220, orient="bottom", columns=3)),
        tooltip=["name:N", alt.Tooltip("low_income_pct:Q", format=".1f", title="low income %"),
                 alt.Tooltip("heat_anomaly_c:Q", format=".2f", title="heat °C"),
                 alt.Tooltip("bldg_height_m:Q", format=".0f", title="building height m")],
    )
    # least-squares line computed here: Vega's regression transform fails to render in marimo's frontend
    _slope, _icept = np.polyfit(_data["low_income_pct"], _data["heat_anomaly_c"], 1)
    _xs = np.array([_data["low_income_pct"].min(), _data["low_income_pct"].max()])
    _line = alt.Chart(pd.DataFrame({"low_income_pct": _xs, "heat_anomaly_c": _icept + _slope * _xs})).mark_line(
        color="firebrick").encode(x="low_income_pct:Q", y="heat_anomaly_c:Q")
    (_dots + _line).properties(width=560, height=380)
    return


@app.cell(hide_code=True)
def _(hoods):
    _rows = []
    for _col in ["low_income_pct", "median_income", "canopy_pct", "impervious_pct", "building_pct", "bldg_height_m"]:
        _p = stats.pearsonr(hoods[_col], hoods["heat_anomaly_c"])
        _s = stats.spearmanr(hoods[_col], hoods["heat_anomaly_c"])
        _rows.append({"measure": _col, "pearson_r": _p.statistic, "pearson_p": _p.pvalue,
                      "spearman_rho": _s.statistic, "spearman_p": _s.pvalue})
    correlations = pd.DataFrame(_rows).set_index("measure")
    model1 = smf.ols("heat_anomaly_c ~ low_income_pct", data=hoods).fit(cov_type="HC3")
    model2 = smf.ols("heat_anomaly_c ~ low_income_pct + canopy_pct + impervious_pct", data=hoods).fit(cov_type="HC3")
    w = Queen.from_dataframe(hoods, use_index=False)
    assert not w.islands, f"neighbourhoods with no neighbour: {w.islands}"
    w.transform = "r"
    return correlations, model1, model2, w


@app.cell(hide_code=True)
def _(correlations, model1):
    mo.accordion({"Details: correlations and the baseline regression": mo.vstack([
        mo.md("Correlation of each measure with surface heat across the 158 neighbourhoods. Pearson measures a straight-line "
              "relationship; Spearman ranks both first, so skew and a few extreme places matter less."),
        mo.ui.table(correlations.round(4).reset_index(), selection=None),
        mo.md(f"Baseline regression, heat on low-income share alone (heteroskedasticity-robust HC3 errors): slope "
              f"{model1.params['low_income_pct']:.4f} °C per point, p = {model1.pvalues['low_income_pct']:.3f}, "
              f"R² = {model1.rsquared:.3f}."),
    ])})
    return


@app.cell(hide_code=True)
def _(hoods):
    # (link as read, expected sign, x, y); the last two rows are the branch section 5 takes apart
    _links = [("lower income → denser (people per km²)", "+", "low_income_pct", "population_density"),
              ("denser → tree canopy", "−", "population_density", "canopy_pct"),
              ("denser → paving (impervious)", "+", "population_density", "impervious_pct"),
              ("lower income → tree canopy", "−", "low_income_pct", "canopy_pct"),
              ("lower income → paving (impervious)", "+", "low_income_pct", "impervious_pct"),
              ("tree canopy → surface heat", "−", "canopy_pct", "heat_anomaly_c"),
              ("paving (impervious) → surface heat", "+", "impervious_pct", "heat_anomaly_c"),
              ("lower income → building height", "", "low_income_pct", "bldg_height_m"),
              ("building height → surface heat", "", "bldg_height_m", "heat_anomaly_c")]
    pathway_links = pd.DataFrame([{"link": _l, "expected": _e, "pearson_r": hoods[_x].corr(hoods[_y]),
                                   "spearman_rho": hoods[_x].corr(hoods[_y], method="spearman")}
                                  for _l, _e, _x, _y in _links]).set_index("link")
    return (pathway_links,)


@app.cell(hide_code=True)
def _(pathway_links):
    _rows = "\n    ".join(f"| {_l} | {_r['expected'] or 'not in the pathway'} | {_r['pearson_r']:+.2f} | {_r['spearman_rho']:+.2f} |"
                      for _l, _r in pathway_links.iterrows())
    mo.md(f"""
    ## 4. Step two: the pathway, link by link

    The hypothesis is that lower-income neighbourhoods are hotter *because* they are denser, and denser places
    have fewer trees and more paving. Each link on its own, as a correlation across the 158 neighbourhoods
    (Spearman ranks both first, so a few extreme places matter less):

    | link | expected sign | Pearson r | Spearman ρ |
    |---|---|---|---|
    {_rows}

    Every link of the pathway points the way the hypothesis expects. Density is people per km² of mapped land
    (open lake inside waterfront neighbourhoods is left out, the same denominator as tree cover and paving).
    The last two rows are
    the catch: lower-income neighbourhoods also have taller buildings, and those read cooler (sections 5–7).

    Below, income's link to surface heat is split into the part that runs through trees and paving (measured
    directly, so density itself isn't in the split) and whatever is left over. Bars are per 10 points of
    low-income share, and per $10,000 of median household income, so the two are on a similar scale.
    """)
    return


@app.cell(hide_code=True)
def _(hoods):
    def _split(data, x):
        _out = smf.ols(f"heat_anomaly_c ~ {x} + canopy_pct + impervious_pct", data=data).fit().params
        _ind = sum(smf.ols(f"{m} ~ {x}", data=data).fit().params[x] * _out[m] for m in ["canopy_pct", "impervious_pct"])
        return smf.ols(f"heat_anomaly_c ~ {x}", data=data).fit().params[x], _ind, _out[x]

    _rng = np.random.default_rng(381)
    _rows = []
    for _x in ["low_income_pct", "median_income_k"]:
        _total, _ind, _direct = _split(hoods, _x)
        _boot = [_split(hoods.iloc[_rng.integers(0, len(hoods), len(hoods))], _x)[1] for _ in range(2000)]
        _lo, _hi = np.percentile(_boot, [2.5, 97.5])
        _rows.append({"income measure": _x, "total": _total, "through trees and paving": _ind,
                      "through_lo": _lo, "through_hi": _hi, "everything else": _direct})
    mediation = pd.DataFrame(_rows).set_index("income measure")
    return (mediation,)


@app.cell(hide_code=True)
def _(mediation):
    _fig, _axes = plt.subplots(1, 2, figsize=(11, 3.6), sharey=False)
    for _ax, (_x, _scale, _title) in zip(_axes, [("low_income_pct", 10, "+10 points of low-income share"),
                                                 ("median_income_k", 10, "+$10,000 median household income")]):
        _r = mediation.loc[_x]
        _vals = [_r["total"] * _scale, _r["through trees and paving"] * _scale, _r["everything else"] * _scale]
        _bars = _ax.bar(["overall", "through trees\nand paving", "everything\nelse"], _vals,
                        color=["#555555", "#2e7d32", "#9e9e9e"])
        _ax.errorbar(1, _vals[1], yerr=[[_vals[1] - _r["through_lo"] * _scale], [_r["through_hi"] * _scale - _vals[1]]],
                     color="black", capsize=4)
        _ax.axhline(0, color="black", linewidth=0.8)
        _ax.bar_label(_bars, fmt="%+.2f °C", label_type="center", color="white", fontsize=9, fontweight="bold")
        _ax.set_title(_title)
        _ax.set_ylabel("°C of summer surface heat")
        _ax.spines[["top", "right"]].set_visible(False)
    _fig.tight_layout()
    mo.vstack([_fig, mo.md(f"""
    **Median income (right):** richer neighbourhoods have cooler surfaces, and the part through trees and paving
    ({mediation.loc['median_income_k', 'through trees and paving'] * 10:+.2f} °C) accounts for all of it; nothing is left over.
    **Low-income share (left):** the path the hypothesis expects is there and clearly above zero
    ({mediation.loc['low_income_pct', 'through trees and paving'] * 10:+.2f} °C, black bar = 95% range), but something else
    pulls the other way ({mediation.loc['low_income_pct', 'everything else'] * 10:+.2f} °C) and cancels it. Section 5 finds out what.
    """)])
    return


@app.cell(hide_code=True)
def _(mediation, model2):
    mo.accordion({"Details: the mediation numbers and Model 2": mo.vstack([
        mo.md("Total = slope of heat on income alone. Through trees and paving = income's slope on canopy and on "
              "impervious, each times that variable's slope on heat with income held fixed, summed. Everything else = "
              "income's slope with canopy and impervious held fixed (Model 2). The 95% range is a 2,000-draw bootstrap; "
              "it treats neighbourhoods as independent, so with the clustering in section 8 the real range is wider. "
              "Per percentage point (low income) and per $1,000 (median income)."),
        mo.ui.table(mediation.round(4).reset_index(), selection=None),
        mo.md(f"Model 2 (heat ~ low income + canopy + impervious, HC3): low-income slope "
              f"{model2.params['low_income_pct']:.3f} °C per point (p = {model2.pvalues['low_income_pct']:.4f}), "
              f"R² = {model2.rsquared:.2f}."),
    ])})
    return


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 5. Step three: the downtown puzzle

    Left: how much hotter (red) or cooler (blue) each neighbourhood is than its trees and paving would
    predict. Downtown is the big blue patch: almost all hard surface, yet far cooler than that predicts.
    Right: the same after also accounting for building cover and building height. The downtown gap mostly disappears; what's left hugs the lakeshore (the lake breeze, checked below). Tall buildings explain most of it.
    """)
    return


@app.cell(hide_code=True)
def _(hoods, hoods_m):
    _before = smf.ols("heat_anomaly_c ~ canopy_pct + impervious_pct", data=hoods).fit()
    _after = smf.ols("heat_anomaly_c ~ canopy_pct + impervious_pct + building_pct + bldg_height_m", data=hoods).fit()
    residuals = hoods_m.assign(resid_before=_before.resid, resid_after=_after.resid)
    return (residuals,)


@app.cell(hide_code=True)
def _(places, residuals):
    _lim = float(np.abs(residuals[["resid_before", "resid_after"]]).max().max())
    _norm = TwoSlopeNorm(vcenter=0, vmin=-_lim, vmax=_lim)
    _fig, _axes = plt.subplots(1, 2, figsize=(14, 4.8))
    draw_map(_axes[0], residuals, "resid_before", "Heat left unexplained by trees and paving", "RdBu_r", places,
             norm=_norm, unit="°C hotter (+) / cooler (−) than predicted")
    draw_map(_axes[1], residuals, "resid_after", "…after adding building cover and height", "RdBu_r", places,
             norm=_norm, unit="°C hotter (+) / cooler (−) than predicted")
    _fig.tight_layout()
    _tall_poor = residuals.nlargest(12, "low_income_pct").query("bldg_height_m >= 20")  # high-rise as in section 3
    mo.vstack([_fig, mo.md(f"""
    The {len(_tall_poor)} high-rise neighbourhoods among the 12 with the highest low-income share
    ({", ".join(_tall_poor['name'])}) are on average **{-_tall_poor['resid_before'].mean():.1f} °C cooler**
    than trees and paving predict; with building cover and height added, **{_tall_poor['resid_after'].mean():+.1f} °C**.
    """)])
    return


@app.cell(hide_code=True)
def _(hoods, w):
    def _moran(resid):
        np.random.seed(381)  # esda draws its permutations from numpy's global generator
        return esda.Moran(np.asarray(resid), w, permutations=999).I

    _rows = []
    for _label, _extra in [("none", ""), ("bldg_volume_m", " + bldg_volume_m"), ("log1p(volume)", " + log_volume"),
                           ("bldg_height_m", " + bldg_height_m"), ("tall_pct", " + tall_pct"),
                           ("log1p(volume) + dist_lake_m", " + log_volume + dist_lake_m")]:
        _m = smf.ols("heat_anomaly_c ~ low_income_pct + canopy_pct + impervious_pct" + _extra, data=hoods).fit(cov_type="HC3")
        _rows.append({"added to Model 2": _label, "income_slope": _m.params["low_income_pct"],
                      "income_p": _m.pvalues["low_income_pct"], "r2": _m.rsquared, "residual_morans_i": _moran(_m.resid)})
    height_models = pd.DataFrame(_rows).set_index("added to Model 2")
    return (height_models,)


@app.cell(hide_code=True)
def _(hoods):
    _t = hoods.assign(
        lake=np.where(hoods["dist_lake_m"] < 3000, "near lake (< 3 km)", "far from lake"),
        volume=np.where(hoods["bldg_volume_m"] >= hoods["bldg_volume_m"].quantile(0.9), "top 10% built volume", "other 90%"),
        resid=smf.ols("heat_anomaly_c ~ canopy_pct + impervious_pct", data=hoods).fit().resid,
    )
    lake_table = _t.groupby(["volume", "lake"])["resid"].agg(["mean", "count"]).round(2).reset_index()
    tall_far = _t.query("volume == 'top 10% built volume' and lake == 'far from lake'")[
        ["name", "bldg_volume_m", "dist_lake_m", "resid"]].round(2)
    return lake_table, tall_far


@app.cell(hide_code=True)
def _(tables_dir):
    _v = pd.read_csv(tables_dir / "lst_validation_height.csv")
    _v = _v.assign(n_emis=_v["n_usgs"] * _v["emis_usgs_minus_ndvi"], n_dt=_v["n_usgs"] * _v["own_minus_usgs_K"],
                   n_d2=_v["n_clear"] * _v["dT_emis_minus_0.02_K"], n_d4=_v["n_clear"] * _v["dT_emis_minus_0.04_K"])
    _g = _v.groupby("volume_bin", sort=False)[["n_clear", "n_usgs", "n_emis", "n_dt", "n_d2", "n_d4"]].sum()
    emissivity_check = pd.DataFrame({
        "clear pixels": _g["n_clear"],
        "USGS coverage": _g["n_usgs"] / _g["n_clear"],
        "USGS minus our emissivity": _g["n_emis"] / _g["n_usgs"],
        "our minus USGS LST (K)": _g["n_dt"] / _g["n_usgs"],
        "LST change if emissivity -0.02 (K)": _g["n_d2"] / _g["n_clear"],
        "LST change if emissivity -0.04 (K)": _g["n_d4"] / _g["n_clear"],
    }).rename_axis("built volume, m³/m² of the pixel")
    return (emissivity_check,)


@app.cell(hide_code=True)
def _(emissivity_check, height_models, lake_table, residuals, tall_far):
    _ec = emissivity_check
    _cols = ["name", "low_income_pct", "bldg_volume_m", "bldg_height_m", "dist_lake_m", "resid_before", "resid_after"]
    mo.accordion({
        "Could it be something else? The lake breeze, or how we measured temperature": mo.vstack([
            mo.md(f"""
            **The lake.** Many tall neighbourhoods are near Lake Ontario, whose breeze cools the shore. But tall
            neighbourhoods far from the lake are cool too: North Toronto and Yonge-Doris, 7.5 and 14.4 km inland,
            are about 2.3 °C cooler than trees and paving predict (only {len(tall_far)} neighbourhoods are both
            tall and far from the lake, so this is thin but consistent). The lake has its own cooling effect on
            low-rise shoreline neighbourhoods.

            **Our temperature method.** We compute temperature ourselves because USGS's ready-made product has
            gaps over central Toronto. That needs each surface's *emissivity* (how well it radiates heat); if we
            set it too high for glass and metal towers, they would read too cool. Checked against USGS where USGS
            has values (85% of the tallest pixels): USGS's emissivity is
            {-_ec['USGS minus our emissivity'].max():.3f} to {-_ec['USGS minus our emissivity'].min():.3f} lower than ours at every
            building height, the same everywhere, so it doesn't single out tall areas. Faking a 2–5 °C gap would
            need an error of about 0.03–0.07 on tall pixels only.
            """),
            mo.md("Residual (canopy + impervious model) by lake distance and built volume, cut-offs fixed in advance:"),
            mo.ui.table(lake_table, selection=None),
            mo.md("Tall and far from the lake:"),
            mo.ui.table(tall_far, selection=None),
            mo.md("Our LST and emissivity vs USGS's on six validation passes, by the 30 m pixel's built volume "
                  "(`scripts/validate_lst_by_height.py`):"),
            mo.ui.table(_ec.round(3).reset_index(), selection=None),
        ]),
        "Details: the high-rise neighbourhoods and each height measure in Model 2": mo.vstack([
            mo.ui.table(pd.DataFrame(residuals.nlargest(12, "low_income_pct")[_cols]).round(2), selection=None),
            mo.md("Model 2 with each building measure added (HC3 errors). Built volume = m³ of building per m² of land; "
                  "tall_pct = % of land under building parts ≥ 30 m. Volume is skewed, hence log1p. Don't read the "
                  "coefficients of the volume + lake model: canopy flips sign there because canopy, impervious and "
                  "volume overlap so much."),
            mo.ui.table(height_models.round(4).reset_index(), selection=None),
        ]),
    })
    return


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 6. Step four: building cover warms, building height cools

    A study of Wuhan with the same satellites (Li et al. 2021) found that more building cover heats the
    surface while taller buildings cool it. Toronto shows the same. The chart puts every effect on an
    everyday scale; all four are estimated together, so each is "with the others held the same". Bars
    crossing zero would mean no clear effect.
    """)
    return


@app.cell(hide_code=True)
def _(hoods, w):
    def _moran(resid):
        np.random.seed(381)
        return esda.Moran(np.asarray(resid), w, permutations=999).I

    _specs = {
        "canopy + density + height": "canopy_pct + building_pct + bldg_height_m",
        "canopy + density + shadow": "canopy_pct + building_pct + shadow_pct",
        "canopy + density + height + shadow": "canopy_pct + building_pct + bldg_height_m + shadow_pct",
        "+ low income": "low_income_pct + canopy_pct + building_pct + bldg_height_m",
        "+ low income + impervious": "low_income_pct + canopy_pct + impervious_pct + building_pct + bldg_height_m",
    }
    _rows = []
    for _name, _rhs in _specs.items():
        _m = smf.ols("heat_anomaly_c ~ " + _rhs, data=hoods).fit(cov_type="HC3")
        _row = {"model": _name, "r2": _m.rsquared, "residual_morans_i": _moran(_m.resid)}
        for _t in ["low_income_pct", "canopy_pct", "impervious_pct", "building_pct", "bldg_height_m", "shadow_pct"]:
            if _t in _m.params:
                _row[_t] = _m.params[_t]
                _row[_t + "_p"] = _m.pvalues[_t]
        _rows.append(_row)
    li_models = pd.DataFrame(_rows).set_index("model")
    li_income = smf.ols("heat_anomaly_c ~ " + _specs["+ low income"], data=hoods).fit(cov_type="HC3")
    return li_income, li_models


@app.cell(hide_code=True)
def _(li_income, li_models):
    _terms =[("bldg_height_m", 10, "10 m taller buildings"), ("canopy_pct", 10, "+10 points tree canopy"),
              ("low_income_pct", 10, "+10 points low-income share"), ("building_pct", 10, "+10 points building cover")]
    _ci = li_income.conf_int()
    _labels = [t[2] for t in _terms]
    _vals = [li_income.params[t] * s for t, s, _ in _terms]
    _err = [[(li_income.params[t] - _ci.loc[t, 0]) * s for t, s, _ in _terms],
            [(_ci.loc[t, 1] - li_income.params[t]) * s for t, s, _ in _terms]]
    _fig, _ax = plt.subplots(figsize=(8, 3.2))
    _ax.barh(_labels, _vals, xerr=_err, capsize=4, color=["#1565c0" if v < 0 else "#c62828" for v in _vals])
    _ax.axvline(0, color="black", linewidth=0.8)
    for _i, _v in enumerate(_vals):
        _end = _v + _err[1][_i] + 0.06 if _v >= 0 else _v - _err[0][_i] - 0.06
        _ax.text(_end, _i, f"{_v:+.1f} °C", va="center", ha="left" if _v >= 0 else "right", fontsize=9)
    _ax.set_xlim(min(_v - e for _v, e in zip(_vals, _err[0])) - 0.5, max(_v + e for _v, e in zip(_vals, _err[1])) + 0.5)
    _ax.set_xlabel("Change in summer surface heat (°C), with the others held the same; whiskers = 95% range")
    _ax.spines[["top", "right"]].set_visible(False)
    _fig.tight_layout()
    mo.vstack([_fig, mo.md(f"""
    Together these four explain **{li_income.rsquared:.0%}** of the differences in summer surface heat between
    neighbourhoods ({li_models.loc['canopy + density + height', 'r2']:.0%} with trees, building cover and height
    alone). Built volume, which mixes cover and height, barely relates to surface heat on its own because
    the two pull in opposite directions.
    """)])
    return


@app.cell(hide_code=True)
def _(hoods, li_income):
    # exact split of the raw low-income slope under this model: income's slope on each feature times that feature's
    # slope on heat, plus what is left on income itself. The four parts add up to the overall slope.
    _a = {_m: smf.ols(f"{_m} ~ low_income_pct", data=hoods).fit().params["low_income_pct"]
          for _m in ["canopy_pct", "building_pct", "bldg_height_m"]}
    _split = pd.Series({_m: _a[_m] * li_income.params[_m] for _m in _a}
                       | {"left over": li_income.params["low_income_pct"]}) * 10
    _total = smf.ols("heat_anomaly_c ~ low_income_pct", data=hoods).fit().params["low_income_pct"] * 10
    assert abs(_split.sum() - _total) < 1e-9
    mo.md(f"""
    **Where the low-income link goes under this model.** Per 10 points of low-income share:
    **{_split['canopy_pct']:+.2f} °C** through having fewer trees, **{_split['building_pct']:+.2f} °C** through more
    building cover, **{_split['bldg_height_m']:+.2f} °C** through taller buildings, and {_split['left over']:+.2f} °C
    left over. They add up to the overall {_total:+.2f} °C: the tower branch cancels the two warming ones almost
    exactly, which is why low income on its own shows almost no link to surface heat.
    """)
    return


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 7. Step five: is it the shade?

    Tall buildings could read cool from space for several reasons: their **shadows** shade the street at the noon overpass, their heavy concrete **warms up slowly** in the morning, or the satellite simply
    sees **roofs** high above the hot street. We computed exactly where every building's shadow falls at each
    pass from the sun's position. Below is downtown on a June pass and a late-August pass: in August the
    sun is lower, so the same towers cast much longer shadows (dark).
    """)
    return


@app.cell(hide_code=True)
def _(hoods_m, raster_dir, repo, tables_dir):
    _h3 = raster_dir / "buildings" / "height_3m.tif"
    mo.stop(not _h3.exists(), mo.callout(mo.md(
        "The 3 m building-height map isn't on this computer (`data/interim/buildings/height_3m.tif`, made by "
        "`scripts/building_height.py` from the 3D Massing), so the shadow pictures are skipped."), kind="warn"))
    if str(repo / "scripts") not in sys.path:
        sys.path.insert(0, str(repo / "scripts"))
    from building_shadow import shadow as _shadow

    _sun = pd.read_csv(tables_dir / "building_shadow_pass_hood.csv").drop_duplicates("observation_date") \
        .set_index("observation_date")[["sun_azimuth", "sun_elevation"]]
    _c = hoods_m.set_index("name").geometry["Yonge-Bay Corridor"].centroid
    _half, _pad = 700, 450  # metres shown either side of the centre; extra margin so edge towers still cast
    with rasterio.open(_h3) as _src:
        _win = from_bounds(_c.x - _half - _pad, _c.y - _half - _pad, _c.x + _half + _pad, _c.y + _half + _pad,
                           _src.transform).round_offsets().round_lengths()
        _h = _src.read(1, window=_win)
    _k = int(_pad / 3)
    _inner = (slice(_k, -_k), slice(_k, -_k))
    _ext = (-_half, _half, -_half, _half)
    _fig, _axes = plt.subplots(1, 2, figsize=(12, 6))
    for _ax, _date in zip(_axes, ["2023-06-17", "2024-08-30"]):
        _az, _el = _sun.loc[_date]
        _s = _shadow(_h, _az, _el)[_inner]
        _hi = _h[_inner]
        _ax.imshow(np.where(_hi > 0, _hi, np.nan), extent=_ext, cmap="YlOrBr", vmin=-40, vmax=400)
        _shade = np.zeros(_hi.shape + (4,))
        _shade[..., :3] = (0.10, 0.14, 0.49)
        _shade[..., 3] = np.where(_hi == 0, 0.85 * _s, 0)  # shadow on the ground only
        _ax.imshow(_shade, extent=_ext)
        _x0, _y0 = _half - 320, _half - 90  # arrow points towards the sun: east = sin(azimuth), north = cos(azimuth)
        _ax.annotate("", xy=(_x0 + 180 * np.sin(np.radians(_az)), _y0 + 180 * np.cos(np.radians(_az))), xytext=(_x0, _y0),
                     arrowprops=dict(arrowstyle="->", color="darkorange", lw=2.5))
        _ax.text(-_half + 30, _half - 60, f"{pd.Timestamp(_date):%d %B %Y}\nsun {_el:.0f}° up, towards the arrow\n"
                 f"{100 * _s[_hi == 0].mean():.0f}% of open ground in shadow",
                 fontsize=9, va="top", bbox=dict(facecolor="white", alpha=0.85, edgecolor="none"))
        _ax.set_xticks([])
        _ax.set_yticks([])
        _ax.set_title("Downtown (Yonge-Bay Corridor), 1.4 km across")
    _fig.legend(handles=[plt.Rectangle((0, 0), 1, 1, color="#fec44f", label="building (darker = taller)"),
                         plt.Rectangle((0, 0), 1, 1, color=(0.10, 0.14, 0.49, 0.85), label="building shadow on the ground"),
                         plt.Rectangle((0, 0), 1, 1, facecolor="white", edgecolor="grey", label="open ground in sun")],
                loc="lower center", ncol=3, frameon=False)
    _fig.tight_layout(rect=(0, 0.05, 1, 1))
    _fig
    return


@app.cell(hide_code=True)
def _(engine, hoods, tables_dir):
    _sh = pd.read_csv(tables_dir / "building_shadow_pass_hood.csv", parse_dates=["observation_date"])
    _obs = pd.read_sql("SELECT neighbourhood_id, observation_date, anomaly_c FROM heat_observation", engine,
                       parse_dates=["observation_date"])
    panel = (_obs.merge(_sh, on=["neighbourhood_id", "observation_date"])
             .merge(hoods[["neighbourhood_id", "canopy_pct", "building_pct", "bldg_height_m", "dist_lake_m", "bldg_volume_m"]],
                    on="neighbourhood_id")
             .assign(shadow_pct=lambda d: 100 * d["shadow_frac"]))
    _base = "anomaly_c ~ shadow_pct + C(neighbourhood_id) + C(observation_date)"
    # X:C(date) over every pass sums to X, which the neighbourhood effects already hold, so statsmodels warns the
    # design is rank-deficient; that redundancy is among the fixed effects, and shadow_pct stays identified.
    _rows = []
    for _label, _extra in [("hood + pass effects", ""),
                           ("+ canopy x pass", " + canopy_pct:C(observation_date)"),
                           ("+ lake distance x pass", " + dist_lake_m:C(observation_date)"),
                           ("+ height x pass", " + bldg_height_m:C(observation_date)"),
                           ("+ building density x pass", " + building_pct:C(observation_date)")]:
        _m = smf.ols(_base + _extra, data=panel).fit(cov_type="cluster", cov_kwds={"groups": panel["neighbourhood_id"]})
        _rows.append({"model": _label, "shadow_coef": _m.params["shadow_pct"], "p": _m.pvalues["shadow_pct"]})
    shadow_panel = pd.DataFrame(_rows).set_index("model")
    _fe = smf.ols("shadow_pct ~ C(neighbourhood_id) + C(observation_date)", data=panel).fit().resid.var()
    _fe_density = smf.ols("shadow_pct ~ C(neighbourhood_id) + C(observation_date) + building_pct:C(observation_date)",
                          data=panel).fit().resid.var()
    shadow_absorbed = 1 - _fe_density / _fe
    return panel, shadow_absorbed, shadow_panel


@app.cell(hide_code=True)
def _(hoods, li_models, panel, shadow_absorbed, shadow_panel):
    _sp = shadow_panel
    _within = panel.groupby("neighbourhood_id")["shadow_pct"].std()
    _top = hoods.nlargest(10, "bldg_volume_m")["neighbourhood_id"]
    mo.vstack([
        mo.md(f"""
        **The test.** Because the sun drops through the summer, each neighbourhood's shadows grow from June to
        August. If shade cools, a neighbourhood should read cooler on the passes when its shadows are longer.
        It does: about **{_sp.loc['hood + pass effects', 'shadow_coef']:+.2f} °C per extra point of land in shadow**.
        But late summer differs in other ways too, and the effect disappears once built-up neighbourhoods are
        allowed their own late-summer pattern (shadow growth follows building cover so closely that this
        control takes {shadow_absorbed:.0%} of it). Across neighbourhoods, shadow and height also rise together,
        so they can't be separated either.

        **Verdict: tall buildings make neighbourhoods read cooler, but our data can't say whether it's their shade.**
        """),
        mo.accordion({"Details: the shadow models": mo.vstack([
            mo.md(f"Within-neighbourhood test on {len(panel)} neighbourhood-passes: heat anomaly ~ shadow % + one effect per "
                  "neighbourhood + one per pass, errors clustered by neighbourhood; each extra row lets that "
                  f"neighbourhood characteristic have its own effect on every pass. Shadow % varies by "
                  f"{_within[_top].mean():.1f} points (SD) across passes in the 10 most built-up neighbourhoods, "
                  f"{_within.median():.1f} in the median one."),
            mo.ui.table(_sp.round(4).reset_index(), selection=None),
            mo.md("Across neighbourhoods (OLS, HC3), Li-style models with height, shadow, or both:"),
            mo.ui.table(li_models.round(4).reset_index(), selection=None),
        ])}),
    ])
    return


@app.cell(hide_code=True)
def _(engine, hoods, tables_dir):
    # the 31 passes come from two satellite tracks that look at Toronto from opposite sides: one composite per track
    _path = pd.read_csv(tables_dir / "landsat_shortlist.csv", dtype={"date": str}).query("recommended")[["date", "path"]]
    _obs = pd.read_sql("SELECT neighbourhood_id, observation_date::text AS date, anomaly_c FROM heat_observation", engine)
    _o = _obs.merge(_path, on="date")
    _mean = _o.pivot_table(index="neighbourhood_id", columns="path", values="anomaly_c", aggfunc="mean")
    _n = _o.pivot_table(index="neighbourhood_id", columns="path", values="anomaly_c", aggfunc="size")
    _both = _n.index[(_n >= 8).all(axis=1)]  # north-west Etobicoke is clear on too few path-17 passes to compare
    by_path = hoods.set_index("neighbourhood_id").loc[_both].assign(path17=_mean[17], path18=_mean[18])
    return (by_path,)


@app.cell(hide_code=True)
def _(by_path):
    _d = by_path["path17"] - by_path["path18"]
    _tall = by_path.nlargest(10, "tall_pct")
    _f = " ~ low_income_pct + canopy_pct + building_pct + bldg_height_m"
    _h = {_p: smf.ols(_p + _f, data=by_path).fit().params["bldg_height_m"] for _p in ("path17", "path18")}
    # viewing side and angle are from the scene footprints (USGS STAC): Toronto lies about 78 km west of path 17's
    # ground track and 44 km east of path 18's, from 705 km up; the sun's azimuth is 134-148 degrees on the 31 passes
    mo.md(f"""
    **One hint that it is partly shade: the two satellite tracks.** Our passes come from two tracks. Path 17 flies
    east of Toronto and looks back at the city from the east (about 6° off straight down), the side the late-morning
    sun is on. Path 18 flies to the west and looks from the west (about 4°). Averaging each track's passes
    separately, over the {len(by_path)} neighbourhoods clear on at least 8 passes of each, the two agree closely
    (correlation {by_path['path17'].corr(by_path['path18']):.2f}). But where they differ follows building height
    (correlation of the difference with average building height: {_d.corr(by_path['bldg_height_m']):+.2f}). The ten
    neighbourhoods with the most tall buildings read **{_tall['path17'].mean():+.2f} °C** from the sun's side and
    **{_tall['path18'].mean():+.2f} °C** from the other side.

    A satellite looking from the sun's side sees sunlit walls; from the other side it sees shaded walls and the
    shadows behind towers. So part of "tall reads cool" depends on which way the satellite looks, and that points to
    shade. It is a hint, not proof, because the two tracks also fly on different days. Building height cools on
    each track by itself ({_h['path17']:+.2f} and {_h['path18']:+.2f} °C per metre), so the result does not depend on it.
    """)
    return


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 8. So: does low income go with surface heat? How the answer depends on the comparison

    Each row is the same question, low-income share against surface heat, asked while holding different things the
    same. Dots are the estimate per 10 points of low-income share; lines are the 95% range. Rows whose line
    crosses the dashed zero line show no clear relationship.

    The last row allows for **spatial clustering**: neighbouring neighbourhoods are alike (Moran's I below),
    so 158 neighbourhoods carry less independent information than 158 separate cases would. The spatial
    model accounts for that, which is why it's the most cautious.
    """)
    return


@app.cell(hide_code=True)
def _(hoods, model1, model2, w):
    _ols = {
        "low income alone": model1,
        "same trees and paving": model2,
        "same trees, paving and built volume": smf.ols(
            "heat_anomaly_c ~ low_income_pct + canopy_pct + impervious_pct + bldg_volume_m", data=hoods).fit(cov_type="HC3"),
        "same trees, building cover and height": smf.ols(
            "heat_anomaly_c ~ low_income_pct + canopy_pct + building_pct + bldg_height_m", data=hoods).fit(cov_type="HC3"),
    }
    _rows = [{"comparison": k, "slope": m.params["low_income_pct"], "lo": m.conf_int().loc["low_income_pct", 0],
              "hi": m.conf_int().loc["low_income_pct", 1], "p": m.pvalues["low_income_pct"]} for k, m in _ols.items()]
    _xs = ["low_income_pct", "canopy_pct", "building_pct", "bldg_height_m"]
    _e = spreg.ML_Error(hoods[["heat_anomaly_c"]].to_numpy(), hoods[_xs].to_numpy(), w=w,
                        name_y="heat_anomaly_c", name_x=_xs)
    _b, _se = _e.betas[1][0], _e.std_err[1]
    _rows.append({"comparison": "…and allowing for neighbours being alike (spatial model)", "slope": _b,
                  "lo": _b - 1.96 * _se, "hi": _b + 1.96 * _se, "p": _e.z_stat[1][1]})
    income_path = pd.DataFrame(_rows).set_index("comparison")

    # why an error model and not a lag model: robust Lagrange multiplier tests on the OLS fit, AIC, and
    # whether the error model's filtered residuals are still clustered
    _o = spreg.OLS(hoods[["heat_anomaly_c"]].to_numpy(), hoods[_xs].to_numpy(), w=w, spat_diag=True, name_x=_xs)
    _lag = spreg.ML_Lag(hoods[["heat_anomaly_c"]].to_numpy(), hoods[_xs].to_numpy(), w=w, name_x=_xs)
    np.random.seed(381)
    spatial_choice = {"rlm_error_p": _o.rlm_error[1], "rlm_lag_p": _o.rlm_lag[1], "aic_error": _e.aic,
                      "aic_lag": _lag.aic, "filtered_moran": esda.Moran(_e.e_filtered.flatten(), w, permutations=999).I}

    _checks = []
    for _label, _cols in [("Li-style", _xs), ("Li-style + impervious", _xs[:2] + ["impervious_pct"] + _xs[2:])]:
        _f = "heat_anomaly_c ~ " + " + ".join(_cols)
        for _drop in [0, 5, 10]:
            _d = hoods.drop(index=hoods.nlargest(_drop, "bldg_volume_m").index)
            _m = smf.ols(_f, data=_d).fit(cov_type="HC3")
            _checks.append({"model": _label, "fit": f"OLS, without top {_drop} by volume" if _drop else "OLS, all 158",
                            "income_slope": _m.params["low_income_pct"], "p": _m.pvalues["low_income_pct"]})
        _s = spreg.ML_Error(hoods[["heat_anomaly_c"]].to_numpy(), hoods[_cols].to_numpy(), w=w,
                            name_y="heat_anomaly_c", name_x=_cols)
        _checks.append({"model": _label, "fit": f"spatial error model (lambda = {_s.lam:.2f})",
                        "income_slope": _s.betas[1][0], "p": _s.z_stat[1][1]})
    income_checks = pd.DataFrame(_checks)
    return income_checks, income_path, spatial_choice


@app.cell(hide_code=True)
def _(income_path):
    _d = income_path.iloc[::-1] * 1  # first comparison on top
    _fig, _ax = plt.subplots(figsize=(9, 3.4))
    _y = np.arange(len(_d))
    _ax.errorbar(_d["slope"] * 10, _y, xerr=[(_d["slope"] - _d["lo"]) * 10, (_d["hi"] - _d["slope"]) * 10],
                 fmt="o", color="#333333", ecolor="#888888", capsize=4)
    _ax.axvline(0, color="black", linestyle="--", linewidth=0.8)
    _ax.set_yticks(_y, _d.index)
    _ax.set_xlabel("°C of summer surface heat per 10 points of low-income share")
    _ax.spines[["top", "right"]].set_visible(False)
    _fig.tight_layout()
    _fig
    return


@app.cell(hide_code=True)
def _(hoods, li_income, model2, w):
    np.random.seed(381)
    morans = pd.DataFrame(
        [{"variable": k, "morans_i": (_m := esda.Moran(np.asarray(v), w, permutations=999)).I, "p_sim": _m.p_sim}
         for k, v in {"heat_anomaly_c": hoods["heat_anomaly_c"], "low_income_pct": hoods["low_income_pct"],
                      "Model 2 residuals (trees and paving)": model2.resid,
                      "residuals of low income + trees + building cover + height": li_income.resid}.items()]
    ).set_index("variable")
    return (morans,)


@app.cell(hide_code=True)
def _(income_checks, income_path, morans, spatial_choice, w):
    _sc = spatial_choice
    mo.accordion({"Details: robustness of the income result, and spatial clustering": mo.vstack([
        mo.ui.table(income_path.round(4).reset_index(), selection=None),
        mo.md("Low-income slope (°C per point) with the most built-up neighbourhoods left out, and in a spatial error "
              "model (`spreg.ML_Error`, queen-contiguity weights), which lets neighbouring neighbourhoods' errors be "
              "correlated:"),
        mo.ui.table(income_checks.round(4), selection=None),
        mo.md(f"**Why an error model rather than a lag model** (low income + trees + building cover + height): the "
              f"robust Lagrange multiplier test for spatial error is significant (p = {_sc['rlm_error_p']:.1g}) and the "
              f"one for a spatial lag is not (p = {_sc['rlm_lag_p']:.2f}), and the error model fits far better "
              f"(AIC {_sc['aic_error']:.0f} vs {_sc['aic_lag']:.0f}). Its spatially filtered residuals are no longer "
              f"clustered (Moran's I {_sc['filtered_moran']:+.2f}). So the clustering is in what the model leaves out "
              "(things like the lake breeze that neighbours share), not heat spilling from one neighbourhood to the next."),
        mo.md(f"Moran's I (queen contiguity: neighbourhoods sharing an edge or corner, {w.mean_neighbors:.1f} neighbours on "
              "average, row-standardised; p from 999 random shuffles, so 0.001 is the smallest possible). About 0 is "
              "random; positive means similar values sit next to each other."),
        mo.ui.table(morans.round(3).reset_index(), selection=None),
    ])})
    return


@app.cell(hide_code=True)
def _(by_path, engine, hoods, hoods_m, w):
    # stress tests of the like-for-like income slope (low income + trees + building cover + height); none flips its sign
    _xs = ["low_income_pct", "canopy_pct", "building_pct", "bldg_height_m"]
    _f = "heat_anomaly_c ~ " + " + ".join(_xs)
    _rows = []

    def _add(group, test, slope, p):
        _rows.append({"group": group, "test": test, "slope per 10 points": slope * 10, "p": p})

    _main = smf.ols(_f, data=hoods).fit(cov_type="HC3")
    _add("reference", "OLS, all 158 (section 8)", _main.params["low_income_pct"], _main.pvalues["low_income_pct"])

    # 1. spatial model under other definitions of "neighbour"
    _pts = np.c_[hoods_m.centroid.x, hoods_m.centroid.y]
    _thr = min_threshold_distance(_pts)  # shortest distance that gives every neighbourhood a neighbour
    for _name, _w in [("queen contiguity (section 8)", w), ("6 nearest neighbours", KNN.from_array(_pts, k=6)),
                      (f"all within {_thr / 1000:.1f} km", DistanceBand.from_array(_pts, _thr, silence_warnings=True))]:
        _w.transform = "r"
        for _label, _cols in [("", _xs), (", + impervious", _xs[:2] + ["impervious_pct"] + _xs[2:])]:
            _e = spreg.ML_Error(hoods[["heat_anomaly_c"]].to_numpy(), hoods[_cols].to_numpy(), w=_w)
            _add("spatial error model, neighbours =", _name + _label + f" (λ {_e.lam:.2f})", _e.betas[1][0],
                 _e.z_stat[1][1])

    # 2. each summer on its own, from the per-pass anomalies
    _passes = pd.read_sql("SELECT neighbourhood_id, observation_date, anomaly_c FROM heat_observation "
                          "WHERE anomaly_c IS NOT NULL", engine)
    _passes["summer"] = pd.to_datetime(_passes["observation_date"]).dt.year
    _h = hoods.set_index("neighbourhood_id")
    for _yr, _g in _passes.groupby("summer"):
        _d = _h.join(_g.groupby("neighbourhood_id")["anomaly_c"].mean().rename("y"), how="inner")
        _m = smf.ols("y ~ " + " + ".join(_xs), data=_d).fit(cov_type="HC3")
        _add("one summer at a time", f"{_yr} ({_g['observation_date'].nunique()} passes, {len(_d)} neighbourhoods)",
             _m.params["low_income_pct"], _m.pvalues["low_income_pct"])
    _per_pass = np.array([smf.ols("anomaly_c ~ " + " + ".join(_xs), data=_h.join(_g.set_index("neighbourhood_id"),
                                                                                 how="inner")).fit().params["low_income_pct"]
                          for _, _g in _passes.groupby("observation_date")])
    # each satellite track on its own: the two view Toronto from opposite sides (section 7)
    for _p, _name in [("path17", "path 17, viewing from the east"), ("path18", "path 18, viewing from the west")]:
        _m = smf.ols(_p + " ~ " + " + ".join(_xs), data=by_path).fit(cov_type="HC3")
        _add("one satellite track at a time", f"{_name} ({len(by_path)} neighbourhoods)", _m.params["low_income_pct"],
             _m.pvalues["low_income_pct"])

    # 3. neighbourhoods seen on fewer passes (north-west Etobicoke)
    _m = smf.wls(_f, data=hoods, weights=hoods["n_passes"]).fit(cov_type="HC3")
    _add("cloud gaps", "weighted by number of clear passes", _m.params["low_income_pct"], _m.pvalues["low_income_pct"])
    _keep = hoods["n_passes"] >= 25
    _m = smf.ols(_f, data=hoods[_keep]).fit(cov_type="HC3")
    _add("cloud gaps", f"only neighbourhoods with 25+ clear passes ({_keep.sum()})", _m.params["low_income_pct"],
         _m.pvalues["low_income_pct"])

    # 4. a few unusual neighbourhoods
    _infl = smf.ols(_f, data=hoods).fit().get_influence()
    _order = np.argsort(_infl.cooks_distance[0])[::-1]
    for _k in (3, 5, 10):
        _m = smf.ols(_f, data=hoods.drop(index=hoods.index[_order[:_k]])).fit(cov_type="HC3")
        _add("unusual neighbourhoods", f"without the {_k} most influential (Cook's distance)",
             _m.params["low_income_pct"], _m.pvalues["low_income_pct"])
    _m = smf.rlm(_f, data=hoods).fit()
    _add("unusual neighbourhoods", "robust regression (Huber), down-weights outliers", _m.params["low_income_pct"],
         _m.pvalues["low_income_pct"])

    # 5. a missing variable: distance to the lake (km), the strongest extra predictor in Part B's stepwise comparison
    _hl = hoods.assign(dist_lake_km=hoods["dist_lake_m"] / 1000)
    _lake = {}
    for _label, _cols in [("", _xs), (", + impervious", _xs[:2] + ["impervious_pct"] + _xs[2:])]:
        _cols = _cols + ["dist_lake_km"]
        _m = smf.ols("heat_anomaly_c ~ " + " + ".join(_cols), data=_hl).fit(cov_type="HC3")
        _add("adding distance to the lake", "OLS" + _label, _m.params["low_income_pct"], _m.pvalues["low_income_pct"])
        _e = spreg.ML_Error(_hl[["heat_anomaly_c"]].to_numpy(), _hl[_cols].to_numpy(), w=w)
        _add("adding distance to the lake", f"spatial error model, queen{_label} (λ {_e.lam:.2f})", _e.betas[1][0],
             _e.z_stat[1][1])
        if not _label:
            _lake = {"per_km": _m.params["dist_lake_km"], "r2": _m.rsquared, "lam": _e.lam,
                     "ols": _m.params["low_income_pct"] * 10, "ols_p": _m.pvalues["low_income_pct"],
                     "sem": _e.betas[1][0] * 10, "sem_p": _e.z_stat[1][1]}

    # 6. two more missing variables: industrial land and distance to an expressway, each
    # alone, together, and with lake distance. Stress rows only; the headline stays the fixed main model.
    _hi = _hl.assign(dist_expressway_km=hoods["dist_expressway_m"] / 1000)
    _group, _ind = "adding industrial land and expressway distance", {}
    for _tag, _extra in [("industrial land", ["industrial_pct"]), ("expressway distance", ["dist_expressway_km"]),
                         ("both", ["industrial_pct", "dist_expressway_km"]),
                         ("both + distance to the lake", ["industrial_pct", "dist_expressway_km", "dist_lake_km"])]:
        _cols = _xs + _extra
        _m = smf.ols("heat_anomaly_c ~ " + " + ".join(_cols), data=_hi).fit(cov_type="HC3")
        _add(_group, f"OLS, {_tag}", _m.params["low_income_pct"], _m.pvalues["low_income_pct"])
        _e = spreg.ML_Error(_hi[["heat_anomaly_c"]].to_numpy(), _hi[_cols].to_numpy(), w=w)
        _add(_group, f"spatial error model, queen, {_tag} (λ {_e.lam:.2f})", _e.betas[1][0], _e.z_stat[1][1])
        _ind[_tag] = {"ols": _m.params["low_income_pct"] * 10, "ols_p": _m.pvalues["low_income_pct"],
                      "sem": _e.betas[1][0] * 10, "sem_p": _e.z_stat[1][1]}
        if _tag == "both":
            _ind["coef"] = {c: _m.params[c] for c in _extra} | {c + "_p": _m.pvalues[c] for c in _extra}
    stress = pd.DataFrame(_rows)
    assert (stress["slope per 10 points"] > 0).all() and (_per_pass > 0).sum() >= 29, "income sign claim is stale"

    _vif = pd.Series([variance_inflation_factor(hoods[_xs].assign(const=1.0).to_numpy(), _i) for _i in range(4)],
                     index=_xs)
    stress_notes = {"per_pass_pos": int((_per_pass > 0).sum()), "n_pass": len(_per_pass),
                    "influential": list(hoods["name"].iloc[_order[:5]]), "vif_max": _vif.max(), "vif": _vif,
                    "lake": _lake, "ind": _ind}
    return stress, stress_notes


@app.cell(hide_code=True)
def _(stress, stress_notes):
    _s, _n = stress, stress_notes
    _sig = _s[_s["p"] < 0.05]
    _ols = _s.loc[~_s["group"].str.startswith(("spatial", "adding")), "slope per 10 points"]
    _lk, _in = _n["lake"], _n["ind"]
    mo.accordion({"Details: stress tests of the like-for-like income result": mo.vstack([
        mo.md(f"""
        The like-for-like result (lower-income neighbourhoods slightly hotter, with the same trees, building cover
        and height) was checked against the ways it could be fragile. Slopes are °C per 10 points of low-income share.

        - **The sign never changes.** The slope is positive in all {len(_s)} versions below, in every summer and on each
          satellite track on its own, and in {_n['per_pass_pos']} of the {_n['n_pass']} single passes.
        - **The size is stable in ordinary regression** ({_ols.min():+.2f} to {_ols.max():+.2f} per 10 points) whatever the summer,
          the satellite track, the weighting for cloud gaps, or outliers, as long as the same four features are used.
        - **Adding distance to the lake** (each km inland {_lk['per_km']:+.2f} °C; R² {_lk['r2']:.2f}) is the
          biggest test, a different kind from re-weighting or dropping outliers: it adds a variable the model left
          out. Ordinary regression's slope falls to {_lk['ols']:+.2f} per 10 points (p {_lk['ols_p']:.2f}). The
          spatial model's barely moves ({_lk['sem']:+.2f}, p {_lk['sem_p']:.3f}, borderline), and its λ falls to
          {_lk['lam']:.2f}, because the lake explains much of the clustering that model was already allowing for. So
          the spatial estimate, the one the report relies on, is the robust size; the larger ordinary-regression one
          is not. (Lake distance is a surface effect at noon; near-lake *air* is warmer, Li et al. 2026.)
        - **Adding industrial land and distance to an expressway** (zoned employment-industrial share and km to the
          nearest expressway or ramp; each alone, together, and with lake distance) tests whether the hot industrial
          belt along the 400-series highways explains the income slope. With both, ordinary regression gives
          {_in['both']['ols']:+.2f} per 10 points (p {_in['both']['ols_p']:.2f}) and the spatial model
          {_in['both']['sem']:+.2f} (p {_in['both']['sem_p']:.3f}); with lake distance as well,
          {_in['both + distance to the lake']['ols']:+.2f} and {_in['both + distance to the lake']['sem']:+.2f}.
          Industrial land is counted from zoning, so it is a lower bound where land sits outside By-law 569-2013.
        - **The p-value is what's fragile.** It stays under 0.05 in {len(_sig)} of {len(_s)} versions. The
          exceptions: {'; '.join(f"{t} (p {p:.2f})" for t, p in _s.loc[_s['p'] >= 0.05, ['test', 'p']].to_numpy())}.
          The 5 most influential neighbourhoods are {', '.join(_n['influential'])}. This is why the conclusion calls
          it consistent with the hypothesis but small, not established.
        - **The predictors don't overlap too much to separate**: the largest variance inflation factor is
          {_n['vif_max']:.1f} (worry starts around 5).
        """),
        mo.ui.table(_s.round(3), selection=None),
    ])})
    return


@app.cell(hide_code=True)
def _(correlations, hoods, income_path, li_models, mediation):
    _li = income_path.loc["same trees, building cover and height", "slope"]
    _range = hoods["low_income_pct"].max() - hoods["low_income_pct"].min()
    conclusion_numbers = {
        "r_income": correlations.loc["low_income_pct", "pearson_r"],
        "indirect_10": mediation.loc["low_income_pct", "through trees and paving"] * 10,
        "li_10": _li * 10,
        "li_range": _li * _range,
        "sp_10": income_path.iloc[-1]["slope"] * 10,
        "r2_form": li_models.loc["canopy + density + height", "r2"],
    }
    return (conclusion_numbers,)


@app.cell(hide_code=True)
def _(conclusion_numbers, hoods, income_path):
    _c = conclusion_numbers
    _sp = income_path.iloc[-1]
    mo.md(f"""
    ## 9. Conclusion

    **Lower-income neighbourhoods in Toronto do not have hotter surfaces overall, but that hides two opposite
    things.** They are denser, with fewer trees and more paving, which heats them; and many of them are the dense
    downtown towers, which read cool from space. Comparing neighbourhoods with the same trees, building cover and building height,
    lower-income ones are slightly hotter ({_c['li_10']:+.2f} °C per 10 points of low-income share, about
    {_c['li_range']:+.1f} °C across the {hoods['low_income_pct'].min():.0f}–{hoods['low_income_pct'].max():.0f}% range
    of the city). Allowing for neighbours being alike, it is {_c['sp_10']:+.2f} °C per 10 points (p = {_sp['p']:.2f}), and
    it isn't significant in every version of the model. So the data are **consistent with** the idea that
    lower-income areas carry more surface heat, through their built environment, but the extra effect is small.

    Higher household income goes with cooler surfaces, entirely through more trees and less paving.
    Trees, building cover and building height together explain {_c['r2_form']:.0%} of the differences in summer surface heat between neighbourhoods. The clearest levers are more tree canopy and less paving. Building height is not a lever we can recommend from this: we couldn't show it's the shade, this is daytime surface temperature only, and dense built-up areas give off stored heat at night.

    **Limits to keep in mind**

    - **Surface, not air.** The satellite measures how hot surfaces are, not the air people breathe;
      the two are related but not the same. They disagree most downtown: a Toronto air-sensor study
      (Li et al. 2026) finds the high-rise core hottest in the air, while it reads mid-to-cool here. So these
      results don't show that people in lower-income tower neighbourhoods are less exposed to heat.
    - **One time of day.** Every pass is at about noon. Afternoon satellite images (ECOSTRESS,
      `docs/ecostress_afternoon_check.md`) gave no sign that the cool downtown is just a noon effect, but night-time
      heat, when dense, built-up areas release stored heat, isn't checked.
    - **Clouds.** North-west Etobicoke's numbers rest on about 16 passes instead of 31.
    - **Different years.** Income is the 2021 Census, trees are the 2018 survey (some ash trees have died
      since), temperatures are 2023–2026.
    - **Neighbourhood averages** hide differences within each neighbourhood, and the answer can change
      with how the boundaries are drawn.
    - **158 neighbourhoods, and neighbours are alike,** so there is less independent evidence than the count
      suggests.
    - **Association, not cause.** These are patterns across places; they fit the explanations above but
      don't prove them.
    """)
    return


@app.cell(hide_code=True)
def _():
    mo.accordion({"Glossary": mo.md("""
    - **Land surface temperature (LST):** how hot the surface itself is (roofs, roads, grass, treetops),
      measured from the infrared light it gives off. On our clear passes the city's average surface ran about 7 to 16 °C hotter than the air temperature at the weather station.
    - **Anomaly:** a value compared with a baseline. Here, how much hotter or cooler a neighbourhood was
      than that day's typical neighbourhood, so hot and mild days can be averaged together.
    - **Per percentage point:** for the share of something (low income, tree cover), "per point" means
      going from, say, 20% to 21%. "Per 10 points" is 20% to 30%.
    - **Correlation (r):** how closely two things move together, from −1 (one up, other down) through 0
      (unrelated) to +1 (both up together).
    - **Regression, "holding X the same":** a fitted equation that estimates each factor's effect as if
      the others were equal, i.e. comparing neighbourhoods that are alike in those other respects.
    - **95% range (confidence interval):** the range of values the data are consistent with. If it
      includes zero, we can't rule out "no effect".
    - **p-value:** how surprising the result would be if there were really no relationship. Below 0.05 is
      conventionally called "significant". Not the chance the finding is true.
    - **Spatial clustering, Moran's I:** neighbouring neighbourhoods resemble each other. Moran's I measures
      it (0 = none). Clustering makes ordinary p-values too optimistic, which the spatial model corrects.
    - **Emissivity:** how efficiently a surface gives off heat as infrared light. Needed to turn what the
      satellite sees into a temperature.
    - **Built volume, building cover, height:** cover = % of land under a building (2D); height = average
      height of those buildings; volume = cover × height, m³ of building per m² of land.
    """)})
    return


if __name__ == "__main__":
    app.run()
