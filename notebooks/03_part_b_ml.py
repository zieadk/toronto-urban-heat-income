# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "marimo",
#     "numpy==2.5.3",
#     "pandas==3.0.6",
#     "geopandas==1.2.0",
#     "matplotlib==3.11.2",
#     "sqlalchemy==2.1.1",
#     "psycopg2-binary==2.9.13",
#     "scikit-learn==1.9.1",
#     "shap==0.54.1",
#     "statsmodels==0.15.0",
# ]
# ///

import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")

with app.setup(hide_code=True):
    import os

    import geopandas as gpd
    import marimo as mo
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    import shap
    import statsmodels.api as sm
    from sklearn.cluster import KMeans
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import LinearRegression
    from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
    from sklearn.model_selection import GroupKFold, KFold, cross_val_predict
    from sqlalchemy import create_engine
    from sqlalchemy.exc import OperationalError

    # the six Part B predictors fixed in advance; temperature is never a predictor of itself
    FEATURES = ["canopy_pct", "impervious_pct", "building_pct", "bldg_height_m", "low_income_pct", "population_density"]
    LABELS = {"canopy_pct": "tree canopy", "impervious_pct": "paving (impervious)", "building_pct": "building cover",
              "bldg_height_m": "building height", "low_income_pct": "low-income share",
              "population_density": "population density", "park_pct": "park cover",
              "dist_lake_m": "distance to the lake", "bldg_volume_m": "built volume", "tall_pct": "tall-building share",
              "shadow_pct": "building shadow", "median_income": "median household income",
              "industrial_pct": "industrial land", "dist_expressway_m": "distance to an expressway"}
    TARGET = "heat_anomaly_c"
    SEED = 381
    N_BLOCKS = 7  # spatial blocks for CV
    # candidates for the stepwise comparison: every neighbourhood measure in analysis_table, leaving out the target
    # (heat_anomaly_c, mean_lst_c), n_passes (a cloud artefact) and population (a raw count; density covers it)
    CANDIDATES = FEATURES + ["park_pct", "dist_lake_m", "bldg_volume_m", "tall_pct", "shadow_pct", "median_income",
                                  "industrial_pct", "dist_expressway_m"]
    STEPWISE = f"stepwise linear regression ({len(CANDIDATES)} candidates)"  # row label and lookup key


@app.cell(hide_code=True)
def _():
    repo = mo.notebook_dir().parent
    tables_dir = repo / "data" / "derived"
    try:
        _engine = create_engine(f"postgresql+psycopg2:///{os.environ.get('PGDATABASE', 'ggr381_project')}")
        hoods = gpd.read_postgis("SELECT * FROM analysis_table ORDER BY neighbourhood_id", _engine, geom_col="geom")
        _c = hoods.to_crs(32617).centroid
        centroids = np.c_[_c.x, _c.y]
        hoods["block"] = KMeans(N_BLOCKS, random_state=SEED, n_init=10).fit_predict(centroids)
        # saved once so the notebook also runs from the CSVs, without the database
        if not (tables_dir / "spatial_blocks.csv").exists():
            hoods[["neighbourhood_id", "block"]].to_csv(tables_dir / "spatial_blocks.csv", index=False)
        source = "the `analysis_table` view"
    except OperationalError:  # can't connect: same numbers from the exported CSVs, no maps
        centroids = None
        hoods = pd.read_csv(tables_dir / "analysis_table.csv").merge(
            pd.read_csv(tables_dir / "spatial_blocks.csv"), on="neighbourhood_id")
        source = "`data/derived/analysis_table.csv` (no database found, so no maps)"
    assert len(hoods) == 158 and hoods[FEATURES + [TARGET]].notna().all().all()
    X, y, blocks = hoods[FEATURES], hoods[TARGET], hoods["block"].to_numpy()
    return X, blocks, centroids, hoods, source, y


@app.cell(hide_code=True)
def _(source):
    mo.md(f"""
    # Can income and the built environment predict summer surface heat?

    GGR381 group project, Part B (extension) · Toronto's 158 neighbourhoods · data from {source}

    Part A asked whether lower-income neighbourhoods have hotter surfaces. This part asks a different question:
    **if we know a neighbourhood's tree cover, paving, buildings, income and density, how well can we predict its
    summer surface heat, and which of those features carry the prediction?**

    The target is the same as Part A: each neighbourhood's average summer surface temperature compared with a
    typical neighbourhood, over 31 clear Landsat passes (°C). The six features are the ones the group fixed in
    advance: tree canopy, paving (impervious), building cover, average building height,
    low-income share and population density.

    We compare two models: **linear regression** (a straight-line effect for each feature) and a **random forest**
    (many decision trees averaged, which can pick up curves and interactions). Then we use **SHAP** to see how much
    each feature moves each prediction, and a **drop-a-feature test** to see which ones the model actually needs.
    """)
    return


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 1. Testing fairly: random and spatial hold-outs

    A model is only as good as its predictions for neighbourhoods it hasn't seen. The usual check, **random
    cross-validation**, hides a random fifth of the neighbourhoods, trains on the rest, predicts the hidden ones,
    and repeats five times. But neighbouring neighbourhoods are alike (Part A: Moran's I 0.44 for heat), so a hidden
    neighbourhood usually has a near-twin next door in the training set, and the score comes out too good.

    So we also use **spatial cross-validation**: the city is cut into contiguous blocks of neighbourhoods (k-means on
    their centres), and each block is hidden in turn. The model then has to predict a whole part of the city it has
    never seen. This is the honest score, and it's the one we report first.
    """)
    return


@app.cell(hide_code=True)
def _(hoods):
    if isinstance(hoods, gpd.GeoDataFrame):
        _fig, _ax = plt.subplots(figsize=(9, 5))
        _m = hoods.to_crs(32617)
        _m.plot(column="block", categorical=True, cmap="tab10", ax=_ax, edgecolor="white", linewidth=0.3)
        for _b, _g in _m.groupby("block"):
            _p = _g.dissolve().representative_point().iloc[0]
            _ax.annotate(f"block {_b}\n{len(_g)} hoods", (_p.x, _p.y), ha="center", fontsize=8, fontweight="bold")
        _ax.set_title(f"The {N_BLOCKS} spatial blocks used for spatial cross-validation")
        _ax.set_axis_off()
        _out = _fig
    else:
        _out = mo.callout(mo.md("Block map needs the database (the blocks themselves come from `spatial_blocks.csv`)."))
    _out
    return


@app.function(hide_code=True)
def make_model(name, **rf):
    """Fresh, unfitted model. RF uses scikit-learn's defaults (no tuning on 158 rows); see the settings check."""
    if name == "linear regression":
        return LinearRegression()
    return RandomForestRegressor(n_estimators=500, random_state=rf.pop("random_state", SEED), n_jobs=-1, **rf)


@app.function(hide_code=True)
def cv_predict(model, X, y, blocks, how):
    """Out-of-fold predictions: 'random' = 5-fold shuffled, 'spatial' = one block held out at a time."""
    if how == "random":
        return cross_val_predict(model, X, y, cv=KFold(5, shuffle=True, random_state=SEED))
    return cross_val_predict(model, X, y, cv=GroupKFold(len(np.unique(blocks))), groups=blocks)


@app.function(hide_code=True)
def scores(y, pred):
    return {"MAE (°C)": mean_absolute_error(y, pred), "RMSE (°C)": root_mean_squared_error(y, pred),
            "R²": r2_score(y, pred)}


@app.cell(hide_code=True)
def _(X, blocks, y):
    cv_scores = pd.DataFrame([
        {"model": _m, "validation": _how, **scores(y, cv_predict(make_model(_m), X, y, blocks, _how))}
        for _m in ["linear regression", "random forest"] for _how in ["spatial", "random"]
    ]).set_index(["model", "validation"])
    return (cv_scores,)


@app.cell(hide_code=True)
def _(cv_scores, y):
    _s = cv_scores
    _lr, _rf = _s.loc[("linear regression", "spatial")], _s.loc[("random forest", "spatial")]
    _best = "linear regression" if _lr["RMSE (°C)"] <= _rf["RMSE (°C)"] else "random forest"
    mo.vstack([
        mo.ui.table(_s.round(3).reset_index(), selection=None),
        mo.md(f"""
        **What this means.** Neighbourhood heat varies with a standard deviation of {y.std():.2f} °C. On neighbourhoods
        in a part of the city it never saw, linear regression is off by {_lr['MAE (°C)']:.2f} °C on average
        (R² {_lr['R²']:.2f}) and the random forest by {_rf['MAE (°C)']:.2f} °C (R² {_rf['R²']:.2f}). So these six
        features predict most of the heat differences between neighbourhoods, and the **{_best}** does at least as well
        as the other (the forest adds nothing).
        Random cross-validation looks better for both models (R² {_s.loc[('linear regression', 'random'), 'R²']:.2f}
        and {_s.loc[('random forest', 'random'), 'R²']:.2f}). That gap is what spatial clustering adds when it isn't
        accounted for, the same pattern as Li et al. (2026) and Rakowska & Adams (2024).

        The forest not beating a straight line tells us something too: with 158 neighbourhoods, the relationships are
        close to straight lines, and the extra flexibility mostly fits noise.
        """),
    ])
    return


@app.cell(hide_code=True)
def _(X, blocks, centroids, y):
    # sensitivity: block count, and RF settings (leaf size, share of features tried at each split)
    _rows = []
    if centroids is not None:
        for _k in (6, 8):
            _b = KMeans(_k, random_state=SEED, n_init=10).fit_predict(centroids)
            for _m in ["linear regression", "random forest"]:
                _rows.append({"check": f"{_k} blocks instead of {N_BLOCKS}", "model": _m,
                              **scores(y, cv_predict(make_model(_m), X, y, _b, "spatial"))})
    for _leaf, _mf in [(3, 1.0), (1, 0.5), (5, 0.5)]:
        _rows.append({"check": f"RF min_samples_leaf={_leaf}, max_features={_mf}", "model": "random forest",
                      **scores(y, cv_predict(make_model("rf", min_samples_leaf=_leaf, max_features=_mf), X, y, blocks,
                                             "spatial"))})
    cv_checks = pd.DataFrame(_rows)
    mo.accordion({"Details: does the comparison depend on the number of blocks or the forest's settings?": mo.vstack([
        mo.md(f"Spatial cross-validation only. The main table uses {N_BLOCKS} blocks and scikit-learn's default forest "
              "(500 trees, leaves of 1, every feature tried at each split), not tuned: with 158 neighbourhoods, tuning would "
              "fit the test blocks. The rows below show no setting beats linear regression. Block sizes: "
              + ", ".join(str(n) for n in np.bincount(blocks)) + " neighbourhoods."),
        mo.ui.table(cv_checks.round(3), selection=None),
    ])})
    return


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 2. Which features move the prediction? (SHAP)

    **SHAP** splits each neighbourhood's prediction into one contribution per feature: how many °C that feature
    pushes this neighbourhood above or below the average prediction. Averaging the size of those contributions over
    all neighbourhoods ranks the features by how much they move the predictions.

    To keep it honest we compute SHAP **out of sample**: for each spatial block, the model is trained without that
    block and explains only that block's neighbourhoods. We do this for the random forest (repeated with 5 different
    random seeds) and for the linear regression, where SHAP is simply the slope times how far the neighbourhood is
    from the training average.
    """)
    return


@app.cell(hide_code=True)
def _(X, blocks, y):
    _rf_runs, _lr = [], np.zeros(X.shape)
    for _seed in range(SEED, SEED + 5):
        _sv = np.zeros(X.shape)
        for _tr, _te in GroupKFold(N_BLOCKS).split(X, y, blocks):
            _m = make_model("rf", random_state=_seed).fit(X.iloc[_tr], y.iloc[_tr])
            # interventional SHAP with the training block as background (features treated as independent)
            _mask = shap.maskers.Independent(X.iloc[_tr], max_samples=len(_tr))
            _sv[_te] = shap.TreeExplainer(_m, _mask)(X.iloc[_te], check_additivity=False).values
            if _seed == SEED:
                _l = make_model("linear regression").fit(X.iloc[_tr], y.iloc[_tr])
                _lr[_te] = _l.coef_ * (X.iloc[_te] - X.iloc[_tr].mean()).to_numpy()  # exact linear SHAP
        _rf_runs.append(np.abs(_sv).mean(0))
    _rf_runs = np.array(_rf_runs)
    shap_rank = pd.DataFrame({
        "random forest: mean |SHAP| (°C)": _rf_runs.mean(0),
        "forest, lowest–highest of 5 seeds": [f"{a:.2f}–{b:.2f}" for a, b in zip(_rf_runs.min(0), _rf_runs.max(0))],
        "forest rank in each seed": [" ".join(str(int(r)) for r in col)
                                     for col in (-_rf_runs).argsort(1).argsort(1).T + 1],
        "linear regression: mean |SHAP| (°C)": np.abs(_lr).mean(0),
    }, index=[LABELS[f] for f in FEATURES]).sort_values("random forest: mean |SHAP| (°C)", ascending=False)
    return (shap_rank,)


@app.cell(hide_code=True)
def _(shap_rank):
    _fig, _ax = plt.subplots(figsize=(9, 3.6))
    _d = shap_rank.iloc[::-1]
    _y = np.arange(len(_d))
    _ax.barh(_y + 0.2, _d["random forest: mean |SHAP| (°C)"], height=0.4, color="#2a9d8f", label="random forest")
    _ax.barh(_y - 0.2, _d["linear regression: mean |SHAP| (°C)"], height=0.4, color="#9aa5b1",
             label="linear regression")
    _ax.set_yticks(_y, _d.index)
    _ax.set_xlabel("Average size of the feature's push on a neighbourhood's predicted heat (°C), out of sample")
    _ax.legend(frameon=False, loc="lower right")
    _ax.spines[["top", "right"]].set_visible(False)
    _fig.tight_layout()
    mo.vstack([_fig, mo.ui.table(shap_rank.round(3).reset_index(names="feature"), selection=None)])
    return


@app.cell(hide_code=True)
def _(X, y):
    # one forest on all 158 neighbourhoods, for the pictures only (the ranking above is out of sample)
    _m = make_model("rf").fit(X, y)
    full_shap = shap.TreeExplainer(_m, shap.maskers.Independent(X, max_samples=len(X)))(X, check_additivity=False)
    full_shap.feature_names = [LABELS[f] for f in FEATURES]
    return (full_shap,)


@app.cell(hide_code=True)
def _(full_shap):
    shap.plots.beeswarm(full_shap, show=False, plot_size=(9, 4.2))
    _fig = plt.gcf()
    _fig.axes[0].set_xlabel("SHAP value: push on predicted surface heat (°C)")
    _fig.tight_layout()
    mo.vstack([
        mo.md("Each dot is a neighbourhood; its colour is that feature's value (red high, blue low), and its position "
              "is how much that feature pushed the neighbourhood's predicted heat. Random forest fitted on all 158 "
              "neighbourhoods."),
        _fig,
    ])
    return


@app.cell(hide_code=True)
def _(full_shap):
    _fig, _axes = plt.subplots(1, 2, figsize=(12, 4))
    shap.plots.scatter(full_shap[:, "low-income share"], color=full_shap[:, "building height"], ax=_axes[0], show=False)
    shap.plots.scatter(full_shap[:, "building height"], color=full_shap[:, "building cover"], ax=_axes[1], show=False)
    for _ax in _axes:
        _ax.set_ylabel("SHAP value (°C)")
    _fig.tight_layout()
    _h = full_shap[:, "building height"]
    _low, _tall = _h.values[_h.data < 10].mean(), _h.values[_h.data > 30].mean()
    mo.vstack([
        mo.md(f"""
        **Low-income share and building height.** Left: low-income share never pushes a prediction by more than
        {np.abs(full_shap[:, "low-income share"].values).max():.2f} °C, and the tall neighbourhoods (colour) sit at the
        high low-income shares: the downtown towers from Part A. Right: average building height pushes predicted heat
        by {_low:+.2f} °C on average where it is under 10 m and by {_tall:+.1f} °C where it is over 30 m.
        """),
        _fig,
    ])
    return


@app.cell(hide_code=True)
def _(X):
    mo.accordion({"Details: why SHAP can't fully separate tree canopy, paving and building cover": mo.vstack([
        mo.md("These features move together (correlations below). When two features carry the same information, SHAP "
              "splits the credit between them somewhat arbitrarily, so the *order* within a correlated group (canopy "
              "vs paving especially, r ≈ −0.8) is less certain than the order between groups. Paving also contains "
              "building roofs (land-cover class 5), which is why Part A's main model leaves it out next to building "
              "cover. The drop-a-feature test below handles this by also removing groups."),
        mo.ui.table(X.rename(columns=LABELS).corr().round(2).reset_index(names="feature"), selection=None),
    ])})
    return


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## 3. Which features does the model actually need? (drop a feature)

    SHAP shows what the model *uses*; it doesn't show what it *needs*. If two features carry the same information,
    the model can lose one and lean on the other. So we refit without each feature, and without each group of
    related features, and see how much worse the spatial cross-validation error gets. A big increase means that
    information can't be replaced by the rest.
    """)
    return


@app.cell(hide_code=True)
def _(X, blocks, y):
    _groups = {LABELS[f]: [f] for f in FEATURES} | {
        "surface cover group (canopy + paving)": ["canopy_pct", "impervious_pct"],
        "buildings group (cover + height)": ["building_pct", "bldg_height_m"],
        "people group (low income + density)": ["low_income_pct", "population_density"],
    }
    _rows = []
    for _m in ["linear regression", "random forest"]:
        _base = root_mean_squared_error(y, cv_predict(make_model(_m), X, y, blocks, "spatial"))
        for _name, _cols in _groups.items():
            _p = cv_predict(make_model(_m), X.drop(columns=_cols), y, blocks, "spatial")
            _rows.append({"removed": _name, "model": _m, "RMSE increase (°C)": root_mean_squared_error(y, _p) - _base})
    drop_test = pd.DataFrame(_rows).pivot(index="removed", columns="model", values="RMSE increase (°C)")
    drop_test = drop_test.loc[list(_groups)]
    return (drop_test,)


@app.cell(hide_code=True)
def _(drop_test):
    _fig, _ax = plt.subplots(figsize=(9, 4))
    _d = drop_test.iloc[::-1]
    _y = np.arange(len(_d))
    _ax.barh(_y + 0.2, _d["random forest"], height=0.4, color="#2a9d8f", label="random forest")
    _ax.barh(_y - 0.2, _d["linear regression"], height=0.4, color="#9aa5b1", label="linear regression")
    _ax.axvline(0, color="black", linewidth=0.8)
    _ax.set_yticks(_y, _d.index)
    _ax.set_xlabel("How much worse spatial CV error gets without it (RMSE, °C); below 0 = better without")
    _ax.legend(frameon=False, loc="lower right")
    _ax.spines[["top", "right"]].set_visible(False)
    _fig.tight_layout()
    mo.vstack([_fig, mo.ui.table(drop_test.round(3).reset_index(), selection=None)])
    return


@app.cell(hide_code=True)
def _(X, blocks, cv_scores, y):
    # the three built-form features on their own: does the model need the other three at all?
    core_scores = scores(y, cv_predict(make_model("linear regression"), X[["canopy_pct", "building_pct", "bldg_height_m"]],
                                       y, blocks, "spatial"))
    _six = cv_scores.loc[("linear regression", "spatial")]
    mo.md(f"""
    **Three features do the work.** Linear regression on tree canopy, building cover and building height alone scores
    spatial R² {core_scores['R²']:.2f} (MAE {core_scores['MAE (°C)']:.2f} °C), against {_six['R²']:.2f}
    ({_six['MAE (°C)']:.2f} °C) for all six. Once the model knows those three, paving, low-income share and density
    add nothing to the prediction.
    """)
    return (core_scores,)


@app.cell(hide_code=True)
def _():
    mo.md(f"""
    ## 4. Letting the data choose: stepwise selection, as in Rakowska & Adams (2024)

    The six features above were chosen in advance, from the question. Rakowska & Adams (2024), modelling summer air
    temperature in Mississauga, let the data choose instead. Their rule (§2.6): fit each candidate on its own and rank
    them by R²; start from the best; then try the rest from highest to lowest R², keeping one only if it raises the
    model's adjusted R² by 1% (read here as 0.01) and is significant (p < 0.05).

    We apply the same rule to the {len(CANDIDATES)} neighbourhood measures in our table (the six above, plus park cover, distance to
    the lake, built volume, the share of tall buildings, building shadow, median household income, industrial land and
    distance to an expressway). To score it
    honestly, the selection is **redone inside every cross-validation fold**, using only that fold's training
    neighbourhoods, so the score includes the cost of choosing. Choosing on all 158 and then cross-validating would
    flatter it.
    """)
    return


@app.function(hide_code=True)
def stepwise(X, y):
    """Rakowska & Adams (2024) forward stepwise: add candidates in order of their own R², keep one only if adjusted
    R² rises by >= 0.01 and its p < 0.05."""
    _fit = lambda cols: sm.OLS(y, sm.add_constant(X[cols])).fit()
    order = sorted(X.columns, key=lambda c: _fit([c]).rsquared, reverse=True)
    chosen, best = [order[0]], _fit([order[0]]).rsquared_adj
    for c in order[1:]:
        m = _fit(chosen + [c])
        if m.rsquared_adj - best >= 0.01 and m.pvalues[c] < 0.05:
            chosen, best = chosen + [c], m.rsquared_adj
    return chosen


@app.cell(hide_code=True)
def _(blocks, cv_scores, hoods, y):
    _Xc = hoods[CANDIDATES]
    _rows, _picks = [], []
    for _how, _cv, _g in [("spatial", GroupKFold(N_BLOCKS), blocks), ("random", KFold(5, shuffle=True, random_state=SEED), None)]:
        _pred = np.zeros(len(y))
        for _tr, _te in _cv.split(_Xc, y, _g):
            _cols = stepwise(_Xc.iloc[_tr], y.iloc[_tr])
            _pred[_te] = LinearRegression().fit(_Xc.iloc[_tr][_cols], y.iloc[_tr]).predict(_Xc.iloc[_te][_cols])
            if _how == "spatial":
                _picks += _cols
        _rows.append({"model": STEPWISE, "validation": _how, **scores(y, _pred)})
    stepwise_scores = pd.concat([cv_scores.loc[["linear regression"]].reset_index(),
                                 pd.DataFrame(_rows)]).set_index(["model", "validation"])
    stepwise_picks = (pd.Series(_picks).value_counts().reindex(CANDIDATES, fill_value=0)
                      .rename(index=lambda c: LABELS.get(c, c.replace("_", " "))).sort_values(ascending=False))
    stepwise_full = stepwise(_Xc, y)
    # where the gain comes from: the six plus what stepwise adds, and stepwise's picks without those additions
    _rest = [c for c in stepwise_full if c not in ("park_pct", "dist_lake_m")]
    for _name, _cols in [("our six + distance to the lake (attribution only)", FEATURES + ["dist_lake_m"]),
                         ("our six + park cover", FEATURES + ["park_pct"]),
                         ("our six + park cover + distance to the lake", FEATURES + ["park_pct", "dist_lake_m"]),
                         ("stepwise's picks without park and lake (" + ", ".join(LABELS[c] for c in _rest) + ")", _rest)]:
        stepwise_scores.loc[(_name, "spatial"), :] = pd.Series(scores(y, cv_predict(LinearRegression(), _Xc[_cols], y, blocks,
                                                                              "spatial")))
    return stepwise_full, stepwise_picks, stepwise_scores


@app.cell(hide_code=True)
def _(stepwise_full, stepwise_picks, stepwise_scores):
    _s = stepwise_scores
    _fix, _sw = _s.loc[("linear regression", "spatial")], _s.loc[(STEPWISE, "spatial")]
    _always = list(stepwise_picks[stepwise_picks == N_BLOCKS].index)
    _never = list(stepwise_picks[stepwise_picks == 0].index)
    _name = lambda c: LABELS.get(c, c.replace("_", " "))
    mo.vstack([
        mo.ui.table(_s.round(3).reset_index(), selection=None),
        mo.md(f"""
        **What this means.** On parts of the city it never saw, the stepwise model scores R² {_sw['R²']:.2f}
        (MAE {_sw['MAE (°C)']:.2f} °C), against {_fix['R²']:.2f} (MAE {_fix['MAE (°C)']:.2f} °C) for our six fixed
        features. Run on all 158 neighbourhoods, the rule picks {len(stepwise_full)}:
        {', '.join(_name(c) for c in stepwise_full)}.

        Across the {N_BLOCKS} spatial folds, the rule picked {', '.join(_always) or 'no feature'} every time, and
        never picked {', '.join(_never) or 'any feature'}.

        **Where the gain comes from: distance to the lake.** Adding it to our six gives spatial R²
        {_s.loc[('our six + distance to the lake (attribution only)', 'spatial'), 'R²']:.2f}; adding park cover instead gives only
        {_s.loc[('our six + park cover', 'spatial'), 'R²']:.2f}; and stepwise's own picks without park and lake score
        {_s.iloc[-1]['R²']:.2f}, below our six. So the gain is new information, not a leaner model. These last four rows
        were chosen *after* seeing the stepwise picks, so they show where the gain comes from but are not scores to
        report: the fair data-driven score is the stepwise model's {_sw['R²']:.2f}, with the choosing redone in each fold. This is a
        *surface* result: at about noon, neighbourhoods near the lake have cooler surfaces. It doesn't mean they have
        cooler air: in Li et al.'s (2026) Toronto sensor network, near-lake air is *warmer*, because downtown sits on
        the shore.

        (Random cross-validation is a single 5-fold shuffle, so its score and the spatial one are close enough to swap
        order; that's why stepwise scores slightly higher on spatial than on random.) How often each candidate was
        picked is below: a feature picked in some folds and not others is one the data can't firmly decide on.
        """),
        mo.ui.table(stepwise_picks.rename(f"picked in how many of {N_BLOCKS} spatial folds").rename_axis("candidate")
                    .reset_index(), selection=None),
    ])
    return


@app.cell(hide_code=True)
def _(X, blocks, centroids, hoods, y):
    # why lake distance helps: under spatial CV the six are off by whole blocks, too hot near the lake, too cool inland
    _km = hoods["dist_lake_m"] / 1000
    _err = pd.DataFrame({"block": blocks, "lake_km": _km,
                         "six": cv_predict(LinearRegression(), X, y, blocks, "spatial") - y,
                         "six + lake": cv_predict(LinearRegression(), X.assign(lake_km=_km), y, blocks, "spatial") - y})
    _b = _err.groupby("block").agg(neighbourhoods=("six", "size"), mean_km_from_lake=("lake_km", "mean"),
                                   six=("six", "mean"), six_plus_lake=("six + lake", "mean"))
    _near = _b["mean_km_from_lake"] < _b["mean_km_from_lake"].agg(["min", "max"]).mean()
    assert (_b.loc[_near, "six"] > 0).all() and (_b.loc[~_near, "six"] < 0).all(), "block bias claim is stale"
    _share = (_b["neighbourhoods"] * _b["six"] ** 2).sum() / (_err["six"] ** 2).sum()
    _bands = (_err.groupby(pd.cut(_err["lake_km"], [0, 1, 2, 4, 6, 9, 12, 17], include_lowest=True), observed=True)["six"]
              .agg(neighbourhoods="size", mean_error="mean").rename_axis("km from the lake").reset_index().astype({"km from the lake": str}))
    _coords = ""
    if centroids is not None:  # needs the geometry, so only with the database
        _xy = scores(y, cv_predict(LinearRegression(), X.assign(east=centroids[:, 0], north=centroids[:, 1]), y, blocks,
                                   "spatial"))["R²"]
        _coords = f" And swapping lake distance for plain east and north coordinates does nearly as well (spatial R² {_xy:.2f})."
    mo.vstack([
        mo.md(f"""
        **Why the lake helps: the six are off by whole parts of the city.** Under spatial cross-validation the six-feature
        model predicts every block near the lake too hot (by {_b.loc[_near, 'six'].min():.1f} to
        {_b.loc[_near, 'six'].max():.1f} °C on average) and every inland block too cool (by
        {-_b.loc[~_near, 'six'].max():.1f} to {-_b.loc[~_near, 'six'].min():.1f} °C). Those block-level offsets are
        {_share:.0%} of its squared error. With distance to the lake added, no block is off by more than
        {_b['six_plus_lake'].abs().max():.1f} °C. So what the six miss is one gradient, running inland from the lake.

        **Is it really the lake?** The data can't say. The error falls steadily with distance, from too hot at the shore
        to too cool far inland, over many kilometres (second table). That is much farther than water directly cools the
        land beside it (about 800 m in Wu & Zhang 2019).{_coords}
        So "distance to the lake" here stands for position in the city: the lake breeze, but also anything else that
        changes steadily from the shore inland.
        """),
        mo.md("Mean error (predicted minus observed, °C) per held-out block:"),
        mo.ui.table(_b.round(2).reset_index(), selection=None),
        mo.md("Mean error of the six by distance from the lake:"),
        mo.ui.table(_bands.round(2), selection=None),
    ])
    return


@app.cell(hide_code=True)
def _(core_scores, cv_scores, drop_test, shap_rank, stepwise_picks, stepwise_scores):
    _top = shap_rank.index[:2]
    _d = drop_test
    _lr = cv_scores.loc[("linear regression", "spatial")]
    _c, _b, _p = ("surface cover group (canopy + paving)", "buildings group (cover + height)",
                  "people group (low income + density)")
    _sw = stepwise_scores.loc[(STEPWISE, "spatial")]
    _always = " and ".join(", ".join(stepwise_picks[stepwise_picks == N_BLOCKS].index).rsplit(", ", 1))
    _income = stepwise_picks["low-income share"]
    mo.md(f"""
    ## 5. Conclusion

    **Yes, largely.** Six features (tree canopy, paving, building cover, building height, low-income share and
    density) predict a neighbourhood's summer surface heat in parts of the city the model has never seen to within
    about {_lr['MAE (°C)']:.1f} °C on average (spatial R² {_lr['R²']:.2f}). A straight-line model does at least as
    well as a random forest.

    **Which features are most useful:**

    1. **Surface cover: tree canopy and paving.** In the forest they move the predictions most ({_top[0]} and
       {_top[1]}, same order in all 5 seeds). They carry overlapping information, so either one can stand in for the
       other, but taking both away costs the most of any group: +{_d.loc[_c, 'linear regression']:.2f} °C RMSE for
       linear regression, +{_d.loc[_c, 'random forest']:.2f} °C for the forest.
    2. **Building height**, the one single feature nothing else can replace (+{_d.loc['building height',
       'linear regression']:.2f} °C without it for linear regression, +{_d.loc['building height', 'random forest']:.2f} °C
       for the forest). That is Part A's finding again: tall buildings make the surface read cooler, and no other
       feature knows where the towers are. Building cover adds to it as a group (+{_d.loc[_b, 'linear regression']:.2f}
       / +{_d.loc[_b, 'random forest']:.2f} °C for cover and height together).
    3. **Low-income share and density: not useful for prediction.** Their SHAP values are the smallest in both models,
       and without them the forest is unchanged ({_d.loc[_p, 'random forest']:+.2f} °C) and the linear regression is
       slightly *better* ({_d.loc[_p, 'linear regression']:+.2f} °C). This doesn't contradict Part A. Income matters
       for heat mostly *through* trees, paving and buildings, so once the model knows those, income has little left to
       add; and its small direct effect (Part A: about +0.25 °C per 10 points in the spatial model) is too small to
       help predict. Tree canopy, building cover and building height on their own score spatial R²
       {core_scores['R²']:.2f}, against {_lr['R²']:.2f} for all six.
    4. **A data-driven pick predicts better still.** With Rakowska & Adams's (2024) stepwise rule choosing from {len(CANDIDATES)}
       candidates, redone inside each fold, the spatial R² is {_sw['R²']:.2f} (MAE {_sw['MAE (°C)']:.2f} °C), against
       {_lr['R²']:.2f} for our six. The rule picked {_always} in every fold, and low-income share in
       {_income} of the {N_BLOCKS} folds. Almost all of the gain is distance to the lake: our six plus that one feature
       reach {stepwise_scores.loc[('our six + distance to the lake (attribution only)', 'spatial'), 'R²']:.2f} (a check chosen
       after seeing the picks, not a score to report; {_sw['R²']:.2f} is the fair one). So for *prediction*,
       the lake (a surface effect at noon, not cooler air) carries information our six leave out, and income still
       adds nothing. The six predict blocks near the lake too hot and inland blocks too cool; lake distance fixes that,
       though it may stand for position in the city as much as for the lake itself (section 4). Our six stay the main model because they follow the
       question (Part A's pathway) and were fixed before seeing the data; the stepwise model shows what a purely
       predictive choice would add.

    **Read the order within a group with care.** The linear regression credits building cover and canopy most and
    paving little, the forest the reverse, because paving contains building roofs and runs opposite to canopy
    (r ≈ −0.8): correlated features share credit differently in each model. The same overlap is why the linear model
    predicts slightly better without some single features (negative bars), so single-feature drops say little about
    the correlated features. The group drop test ranks the groups the same way in both models (surface cover, then
    buildings, then people), and income and density are last in both SHAP rankings too.

    **Limits.** SHAP and the drop test describe the model, not cause and effect. Correlated features share credit
    (see the details box), and everything inherits Part A's limits: surface temperature at about local noon, not the
    air people feel; 158 neighbourhoods; and neighbourhood averages.
    """)
    return


if __name__ == "__main__":
    app.run()
