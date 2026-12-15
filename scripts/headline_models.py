# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "pandas", "matplotlib", "scikit-learn", "statsmodels", "libpysal", "esda", "spreg", "shap"]
# ///
"""Reproduce the headline numbers from the committed tables. No database and no raw data needed.

    uv run scripts/headline_models.py

Prints the main model (OLS with HC3 errors vs. a spatial error model), the residual Moran's I, and random vs.
spatially blocked cross-validation, then draws figures/shap_ranking.png. The full analysis is in notebooks/.
"""
from pathlib import Path

import esda
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
import spreg
import statsmodels.api as sm
from libpysal.weights import W
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupKFold, KFold, cross_val_predict

ROOT = Path(__file__).resolve().parents[1]
SEED = 381
Y = "heat_anomaly_c"
PART_A = ["low_income_pct", "canopy_pct", "building_pct", "bldg_height_m"]
PART_B = ["canopy_pct", "impervious_pct", "building_pct", "bldg_height_m", "low_income_pct", "population_density"]
LABELS = ["tree canopy", "impervious surface", "building cover", "building height", "low-income share", "population density"]

df = pd.read_csv(ROOT / "data/derived/analysis_table.csv").merge(
    pd.read_csv(ROOT / "data/derived/spatial_blocks.csv"), on="neighbourhood_id")
pairs = pd.read_csv(ROOT / "data/derived/queen_neighbours.csv")  # neighbourhoods sharing an edge or corner
w = W(pairs.groupby("neighbourhood_id")["neighbour_id"].apply(list).to_dict(), id_order=df["neighbourhood_id"].tolist(),
      silence_warnings=True)
w.transform = "r"


def moran(v):
    np.random.seed(SEED)
    return esda.Moran(np.asarray(v).ravel(), w, permutations=999)


# --- Part A: income and surface heat -------------------------------------------------------
ols = sm.OLS(df[Y], sm.add_constant(df[PART_A])).fit(cov_type="HC3")
sem = spreg.ML_Error(df[[Y]].to_numpy(), df[PART_A].to_numpy(), w=w, name_y=Y, name_x=PART_A)
table = pd.DataFrame({"OLS coef": ols.params[PART_A], "OLS p (HC3)": ols.pvalues[PART_A],
                      "SEM coef": sem.betas[1:5, 0], "SEM p": [z[1] for z in sem.z_stat[1:5]]}, index=PART_A)
print(table.round(4).to_string())
m_ols, m_sem = moran(ols.resid).I, moran(sem.e_filtered).I
print(f"\nOLS R2 {ols.rsquared:.2f}, AIC {ols.aic:.1f} | SEM pseudo-R2 {sem.pr2:.2f}, AIC {sem.aic:.1f}, lambda {sem.lam:.2f}")
print(f"Moran's I: heat {moran(df[Y]).I:.2f}, OLS residuals {m_ols:.2f}, SEM filtered residuals {m_sem:.2f}")
wide = spreg.ML_Error(df[[Y]].to_numpy(), df[PART_A + ["impervious_pct"]].to_numpy(), w=w)
print(f"SEM income slope per 10 points: {10 * sem.betas[1, 0]:+.2f} (p = {sem.z_stat[1][1]:.3f}); "
      f"with impervious surface added {10 * wide.betas[1, 0]:+.2f} (p = {wide.z_stat[1][1]:.2f})")

# --- Part B: predicting surface heat -------------------------------------------------------
X, y, blocks = df[PART_B], df[Y], df["block"].to_numpy()


def forest(seed=SEED):
    return RandomForestRegressor(n_estimators=500, random_state=seed, n_jobs=-1)


r2 = {}
print()
for name, model in [("linear regression", LinearRegression()), ("random forest", forest())]:
    for how, cv, g in [("random", KFold(5, shuffle=True, random_state=SEED), None), ("spatial", GroupKFold(7), blocks)]:
        p = cross_val_predict(model, X, y, cv=cv, groups=g)
        r2[name, how] = r2_score(y, p)
        print(f"{name:18s} {how:8s} CV: R2 {r2[name, how]:.2f}, MAE {mean_absolute_error(y, p):.2f} C")

# these are the numbers in the README; fail loudly if the data or code drifts
assert (round(m_ols, 2), round(m_sem, 2)) == (0.59, -0.05)
assert (round(r2["linear regression", "random"], 2), round(r2["linear regression", "spatial"], 2)) == (0.84, 0.70)

# SHAP computed out of fold: each block is explained by a model that never saw it
runs = []
for seed in range(SEED, SEED + 5):
    sv = np.zeros(X.shape)
    for tr, te in GroupKFold(7).split(X, y, blocks):
        m = forest(seed).fit(X.iloc[tr], y.iloc[tr])
        background = shap.maskers.Independent(X.iloc[tr], max_samples=len(tr))
        sv[te] = shap.TreeExplainer(m, background)(X.iloc[te], check_additivity=False).values
    runs.append(np.abs(sv).mean(0))
rank = pd.Series(np.mean(runs, 0), index=LABELS).sort_values()
print("\nMean |SHAP| (C), out of fold, forest, 5 seeds:\n" + rank[::-1].round(2).to_string())

plt.rcParams.update({"font.size": 12})
fig, ax = plt.subplots(figsize=(9, 4))
bars = ax.barh(rank.index, rank, color="#2a7f9e", height=0.62)
ax.bar_label(bars, fmt="%.2f", padding=4)
ax.set_xlabel("Mean |SHAP| on held-out blocks (°C)")
ax.set_title("What moves the random forest's heat prediction", loc="left", fontweight="bold")
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(ROOT / "figures/shap_ranking.png", dpi=200, facecolor="white")
