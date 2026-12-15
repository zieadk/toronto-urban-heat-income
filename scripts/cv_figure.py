# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "pandas", "geopandas", "matplotlib", "scikit-learn"]
# ///
"""Random vs spatially blocked CV for the six-predictor linear model (same setup as notebooks/03_part_b_ml.py)."""
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupKFold, KFold, cross_val_predict

ROOT = Path(__file__).resolve().parents[1]
FEATURES = ["canopy_pct", "impervious_pct", "building_pct", "bldg_height_m", "low_income_pct", "population_density"]
SEED = 381

df = pd.read_csv(ROOT / "data/derived/analysis_table.csv").merge(
    pd.read_csv(ROOT / "data/derived/spatial_blocks.csv"), on="neighbourhood_id")
X, y, blocks = df[FEATURES], df["heat_anomaly_c"], df["block"].to_numpy()
pred = {
    "random": cross_val_predict(LinearRegression(), X, y, cv=KFold(5, shuffle=True, random_state=SEED)),
    "spatial": cross_val_predict(LinearRegression(), X, y, cv=GroupKFold(7), groups=blocks),
}
r2 = {k: r2_score(y, p) for k, p in pred.items()}
mae = {k: mean_absolute_error(y, p) for k, p in pred.items()}
assert round(r2["random"], 2) == 0.84 and round(r2["spatial"], 2) == 0.70, r2

hoods = gpd.read_file(ROOT / "data/raw/neighbourhoods/neighbourhoods-4326.geojson").to_crs(32617)
hoods["neighbourhood_id"] = hoods["AREA_SHORT_CODE"].astype(int)
hoods = hoods.merge(df[["neighbourhood_id", "block"]], on="neighbourhood_id")
# random folds as the notebook draws them, for the left map
fold = np.empty(len(df), int)
for i, (_, te) in enumerate(KFold(5, shuffle=True, random_state=SEED).split(X)):
    fold[te] = i
df["fold"] = fold
hoods = hoods.merge(df[["neighbourhood_id", "fold"]], on="neighbourhood_id")

COL = ["#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948", "#b07aa1"]
plt.rcParams.update({"font.family": "Helvetica Neue", "font.size": 12})
fig, ax = plt.subplots(2, 2, figsize=(12, 11.5), gridspec_kw={"height_ratios": [0.8, 1]})
lo, hi = min(y.min(), *[p.min() for p in pred.values()]) - 0.3, max(y.max(), *[p.max() for p in pred.values()]) + 0.3

for c, (key, col, title) in enumerate([
        ("random", "fold", "Random 5-fold CV\ntest neighbourhoods scattered across the city"),
        ("spatial", "block", "Spatially blocked CV (7 blocks)\na whole part of the city held out at a time")]):
    m = ax[0, c]
    hoods.plot(color=[COL[v] for v in hoods[col]], edgecolor="white", linewidth=0.4, ax=m)
    m.set_title(title, fontsize=13, loc="left")
    m.set_axis_off()

    s = ax[1, c]
    s.plot([lo, hi], [lo, hi], color="#888", lw=1, ls="--", zorder=1)
    s.scatter(y, pred[key], c=[COL[v] for v in df[col]], s=28, edgecolor="white", linewidth=0.5, zorder=2)
    s.set(xlim=(lo, hi), ylim=(lo, hi), aspect="equal",
          xlabel="Measured heat anomaly (°C)", ylabel="Predicted, for neighbourhoods not in training (°C)" if c == 0 else "")
    s.text(0.04, 0.96, f"R² = {r2[key]:.2f}\nMAE = {mae[key]:.2f} °C", transform=s.transAxes, va="top",
           fontsize=15, fontweight="bold")
    s.spines[["top", "right"]].set_visible(False)

fig.suptitle("Same model, same data: how you split it changes the score", fontsize=17, fontweight="bold",
             x=0.06, ha="left")
fig.text(0.06, 0.015, "Linear regression on six predictors (tree canopy, paving, building cover, building height, "
         "low-income share, population density).\n158 Toronto neighbourhoods; heat = Landsat surface temperature "
         "anomaly, mean of 31 clear summer passes, 2023–2026. Colours = CV fold.", fontsize=9.5, color="#555")
fig.tight_layout(rect=(0, 0.04, 1, 0.97))
out = ROOT / "figures/cv_random_vs_spatial.png"
fig.savefig(out, dpi=200, facecolor="white")
print(out, r2, mae)
