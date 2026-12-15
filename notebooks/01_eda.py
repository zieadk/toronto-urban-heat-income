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
# ]
# ///

import marimo

__generated_with = "0.25.0"
app = marimo.App(width="medium")

with app.setup(hide_code=True):
    import os

    import altair as alt
    import geopandas as gpd
    import marimo as mo
    import matplotlib.pyplot as plt
    import pandas as pd
    from sqlalchemy import create_engine

    engine = create_engine(f"postgresql+psycopg2:///{os.environ.get('PGDATABASE', 'ggr381_project')}")
    tables_dir = mo.notebook_dir().parent / "data" / "derived"


@app.cell(hide_code=True)
def _():
    mo.md("""
    # Toronto heat, income and the built environment — data walkthrough

    GGR381 group project. Everything here is read live from the PostGIS database
    (`ggr381_project`) or from `data/derived/`, so the notebook always shows what
    the SQL files in `sql/` actually built. Needs the database from `sql/README.md`
    running locally.
    """)
    return


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 1. What is in the database
    """)
    return


@app.cell
def _():
    counts = pd.read_sql(
        """
        SELECT 'neighbourhood' AS table_name, count(*) AS rows FROM neighbourhood
        UNION ALL SELECT 'demographics', count(*) FROM demographics
        UNION ALL SELECT 'environmental_features', count(*) FROM environmental_features
        UNION ALL SELECT 'park', count(*) FROM park
        UNION ALL SELECT 'building', count(*) FROM building
        UNION ALL SELECT 'heat_observation', count(*) FROM heat_observation
        """,
        engine,
    )
    mo.vstack([
        mo.md("Row counts per table. `heat_observation` fills once the Landsat zonal-stats step and `sql/04` have run."),
        mo.ui.table(counts, selection=None),
    ])
    return (counts,)


@app.cell
def _():
    hoods = gpd.read_postgis(
        """
        SELECT n.neighbourhood_id, n.name, n.geom,
               d.population, d.low_income_pct, d.median_income, d.population_density,
               e.park_pct, e.building_pct, e.canopy_pct, e.impervious_pct, e.dist_lake_m
        FROM neighbourhood n
        LEFT JOIN demographics d ON d.neighbourhood_id = n.neighbourhood_id AND d.census_year = 2021
        LEFT JOIN environmental_features e ON e.neighbourhood_id = n.neighbourhood_id
        """,
        engine,
        geom_col="geom",
    )
    measures = [
        "low_income_pct", "median_income", "population_density",
        "canopy_pct", "impervious_pct", "building_pct", "park_pct", "dist_lake_m",
    ]
    hoods.drop(columns="geom").describe().T.round(2)
    return hoods, measures


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 2. Explore the neighbourhoods

    Pick what to colour the map by and what goes on the scatter's axes. **Drag a box on
    the scatter** to select neighbourhoods: they stay highlighted on the map and are listed
    in the table. Hover anything for its name and values. Demographics are the 2021 Census;
    the environmental measures come from `sql/03_features_environment.sql` (percentages
    0–100, distance to Lake Ontario in metres).
    """)
    return


@app.cell
def _(measures):
    map_var = mo.ui.dropdown(measures, value="impervious_pct", label="Colour map by")
    x_var = mo.ui.dropdown(measures, value="impervious_pct", label="Scatter x")
    y_var = mo.ui.dropdown(measures, value="low_income_pct", label="Scatter y")
    mo.hstack([map_var, x_var, y_var], justify="start")
    return map_var, x_var, y_var


@app.cell
def _(hoods, x_var, y_var):
    points = hoods.drop(columns="geom")
    scatter = mo.ui.altair_chart(
        alt.Chart(points)
        .mark_circle(size=70, opacity=0.7)
        .encode(
            x=alt.X(f"{x_var.value}:Q", scale=alt.Scale(zero=False)),
            y=alt.Y(f"{y_var.value}:Q", scale=alt.Scale(zero=False)),
            tooltip=["name:N", f"{x_var.value}:Q", f"{y_var.value}:Q"],
        )
        .add_params(alt.selection_interval())
        .properties(width=420, height=360)
    )
    return points, scatter


@app.cell
def _(hoods, map_var, points, scatter):
    _ids = sorted(scatter.value["neighbourhood_id"])
    _picked = 0 < len(_ids) < len(points)
    choropleth = (
        alt.Chart(hoods)
        .mark_geoshape(stroke="white", strokeWidth=0.5)
        .encode(
            color=alt.Color(f"{map_var.value}:Q", scale=alt.Scale(scheme="viridis")),
            opacity=(
                alt.condition(alt.FieldOneOfPredicate(field="neighbourhood_id", oneOf=_ids), alt.value(1), alt.value(0.12))
                if _picked
                else alt.value(1)
            ),
            tooltip=["name:N", f"{map_var.value}:Q"],
        )
        .project("mercator")
        .properties(width=480, height=360)
    )
    mo.hstack([scatter, choropleth], justify="start")
    return


@app.cell
def _(points, scatter, x_var, y_var):
    _cols = list(dict.fromkeys(["name", x_var.value, y_var.value]))
    _shown = scatter.value if len(scatter.value) else points
    mo.vstack([
        mo.md(
            f"**{len(scatter.value)}** of {len(points)} neighbourhoods selected."
            if len(scatter.value)
            else f"No selection: showing all {len(points)} neighbourhoods."
        ),
        mo.ui.table(_shown[_cols].round(1), selection=None, page_size=8),
    ])
    return


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 3. Look up one neighbourhood

    Its value for each measure, the city median, and where it ranks (percentile among the
    158; 90 means higher than 90% of neighbourhoods).
    """)
    return


@app.cell
def _(hoods):
    hood_pick = mo.ui.dropdown(
        sorted(hoods["name"]), value="Rosedale-Moore Park", searchable=True, label="Neighbourhood"
    )
    hood_pick
    return (hood_pick,)


@app.cell
def _(hood_pick, hoods, measures):
    _vals = hoods.set_index("name").loc[hood_pick.value, measures].astype(float)
    profile = pd.DataFrame(
        {
            "value": _vals,
            "city median": hoods[measures].median(),
            "percentile": [(hoods[m] <= _vals[m]).mean() * 100 for m in measures],
        }
    ).round(1)
    mo.ui.table(profile, selection=None)
    return


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 4. How the predictors relate

    Part A asks whether low income goes with heat; Part B predicts heat from the built
    environment. Predictors that move together (impervious, building, canopy) are why the
    report uses both a linear baseline and a Random Forest.
    """)
    return


@app.cell
def _(hoods, measures):
    corr = hoods[measures].corr().round(2)
    _fig, _ax = plt.subplots(figsize=(7, 5.5))
    _im = _ax.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1)
    _ax.set_xticks(range(len(measures)), measures, rotation=45, ha="right")
    _ax.set_yticks(range(len(measures)), measures)
    for _i in range(len(measures)):
        for _j in range(len(measures)):
            _ax.text(_j, _i, corr.iloc[_i, _j], ha="center", va="center", fontsize=8)
    _fig.colorbar(_im, ax=_ax, shrink=0.8)
    _fig.tight_layout()
    _ax
    return


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 5. The heat target: Landsat passes

    Heat is the mean of per-pass LST anomalies over every clear June–August pass in
    2023–2026 (`docs/landsat_shortlist.md`). The kept passes are stored as PostGIS rasters
    (`landsat_pass_raster`), summarised per neighbourhood in SQL (`sql/04a`), loaded into
    `heat_observation` by `sql/04_features_heat.sql`, and averaged in `sql/05`.
    """)
    return


@app.cell
def _():
    shortlist = pd.read_csv(tables_dir / "landsat_shortlist.csv", parse_dates=["date"])
    min_hoods = mo.ui.slider(100, 158, value=140, step=1, show_value=True, label="Passes need at least this many of 158 neighbourhoods clear")
    min_hoods
    return min_hoods, shortlist


@app.cell
def _(min_hoods, shortlist):
    _kept = shortlist[(shortlist["hoods_clear_ge50"] >= min_hoods.value) & (shortlist["lst_minus_air_c"] >= 5)]
    by_year = (
        _kept.assign(year=_kept["date"].dt.year.astype(str)).groupby("year").size().rename("passes").reset_index()
    )
    mo.vstack([
        mo.md(
            f"**{len(_kept)}** passes kept at >= {min_hoods.value} neighbourhoods clear (the project uses 140, "
            "which keeps 31). Passes whose city LST is under 5 °C above air temperature are dropped as haze."
        ),
        alt.Chart(by_year)
        .mark_bar()
        .encode(x="year:N", y=alt.Y("passes:Q", scale=alt.Scale(domain=[0, 12])), tooltip=["year", "passes"])
        .properties(width=360, height=220),
    ])
    return


@app.cell
def _(counts):
    n_heat = int(counts.set_index("table_name").loc["heat_observation", "rows"])
    mo.callout(
        mo.md(
            f"`heat_observation` has **{n_heat}** rows."
            + ("" if n_heat else " The zonal-stats step that writes `data/derived/heat_pass_hood.csv` is the next thing to build, so there is no heat map yet.")
        ),
        kind="success" if n_heat else "warn",
    )
    return


if __name__ == "__main__":
    app.run()
