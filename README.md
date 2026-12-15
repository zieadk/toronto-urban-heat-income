# Are Lower-Income Neighbourhoods in Toronto Hotter in Summer?

**[Interactive project page](https://zieadkaddoura.dev/projects/toronto-heat/)** · [zieadkaddoura.dev](https://zieadkaddoura.dev)

A spatial regression study of income and satellite surface temperature across Toronto's **158 neighbourhoods**. Income on its own barely tracks surface heat (**r = 0.07**), because two opposite pathways cancel: lower-income areas have fewer trees and more building cover, which warm the surface, but also more towers, which read cool from a satellite.

<p align="center">
  <img src="figures/income_heat_maps.png" width="820" alt="Two maps of Toronto neighbourhoods: low-income share from the 2021 Census, and mean summer surface heat anomaly from 31 Landsat passes">
  <br><sub>Low-income share (2021 Census) and summer surface heat (mean anomaly over 31 Landsat passes, 2023–2026).</sub>
</p>

## Research

**Question.** Are lower-income neighbourhoods in Toronto hotter in summer, and can income and built form predict that heat?

**Why it is open.** Lower-income areas were hotter in 72% of 25 world cities ([Chakraborty et al. 2019](https://doi.org/10.1088/1748-9326/ab3b99)) and in nearly all of 175 US urban areas ([Hsu et al. 2021](https://doi.org/10.1038/s41467-021-22799-5)). Local evidence is mixed: a Toronto thesis links surface heat to marginalization (Ma 2024), while air temperatures in Mississauga showed no income-like gradient ([Rakowska & Adams 2024](https://doi.org/10.1016/j.uclim.2024.102136)).

| What the literature shows | What it decided here |
|---|---|
| Canopy and paving interact, and cooling is non-linear ([Ziter et al. 2019](https://doi.org/10.1073/pnas.1817561116)) | Both are predictors, with a random forest beside the linear model |
| Building density warms surfaces, height can cool them ([Li et al. 2021](https://doi.org/10.1016/j.buildenv.2021.108132)) | Building cover and height are separate predictors |
| Neighbouring areas are alike, so random folds overstate accuracy (Rakowska & Adams 2024) | Spatially blocked cross-validation |

The full review, with notes on each paper, is in [`docs/literature.md`](docs/literature.md).

## Data

Land surface temperature comes from 31 clear Landsat 8/9 summer passes, chosen from 93. Income comes from the 2021 Census. Tree canopy, paving, building footprints and building heights come from Toronto Open Data. Everything is open; sources are in [`data/README.md`](data/README.md). A PostGIS database turns the layers into one row per neighbourhood ([schema](figures/erd.svg), [pipeline](figures/architecture.svg)).

## Methods

- **Heat measure.** Each pass is an anomaly from 102 neighbourhoods that were clear in every pass, then averaged, so no single day's weather drives the result.
- **Why OLS was not enough.** OLS residuals were strongly clustered (Moran's I = 0.59), so its p-values overstate certainty. A spatial error model with queen-contiguity weights brought Moran's I to −0.05 on the filtered residuals and lowered AIC from 375.5 to 255.1.
- **Why blocked cross-validation.** Random folds leave a near-twin of each test neighbourhood in the training set. Holding out whole contiguous blocks tests prediction in a part of the city the model never saw.

## Results

| Income effect, per 10 points of low-income share | Estimate | p |
|---|---|---|
| OLS (HC3 errors), holding canopy, building cover and height equal | +0.46 °C | 0.021 |
| **Spatial error model, same predictors** | **+0.25 °C** | **0.030** |
| Spatial error model, adding impervious surface | +0.14 °C | 0.15 |

Modelling the spatial structure roughly halves the income estimate.

| Six-predictor model | Random CV R² | **Spatially blocked CV R²** |
|---|---|---|
| Linear regression | 0.84 | **0.70** |
| Random forest | 0.77 | **0.66** |

<p align="center">
  <img src="figures/cv_random_vs_spatial.png" width="640" alt="Maps of random and spatially blocked folds above scatter plots of predicted against measured heat: R squared falls from 0.84 to 0.70">
  <br><sub>Same model and data. Only the way neighbourhoods are held out changes.</sub>
</p>

Out-of-fold SHAP values rank impervious surface and tree canopy first; income and density add almost nothing once land cover is known ([figure](figures/shap_ranking.png)).

## Limitations

- The income effect is small and does not survive every specification (see the last row of the first table). It also depends on how neighbours are defined.
- The satellite measures roofs, roads and treetops at about noon, not the air people feel. Dense towers look cool from above, so these results are **not** evidence that their residents are less exposed. Checks: [ECOSTRESS afternoon scenes](docs/ecostress_afternoon_check.md), [mobile air temperature](docs/aces_air_check.md).
- The data are cross-sectional, from different years (canopy 2018, income 2021, heat 2023–2026), and neighbourhood averages hide variation inside them.

## Team and contributions

Hamza Alkhatib, Ziead Kaddoura and Hyeonwoo Kang. GGR381 Spatial Database, University of Toronto Mississauga, Fall 2026.

**My contribution (Ziead Kaddoura):**
- Led the literature review and used it to justify the spatial error model and the blocked cross-validation.
- Built the PostGIS database and the 31-pass surface temperature measure.
- Ran the spatial regression, cross-validation and SHAP analysis.

This is a cleaned snapshot of a private group repository. Claude (Anthropic) helped write and revise code and documentation; the authors chose the question, data and methods, and checked the outputs.

## Reproduce

With [uv](https://docs.astral.sh/uv/) installed, one command reproduces both tables above from the committed data, without a database:

```bash
uv run scripts/headline_models.py
```

Full rebuild, which needs PostgreSQL 17 with PostGIS, and GDAL:

```bash
bash scripts/download_raw.sh            # raw layers into data/raw/
python3 run_all.py --rebuild-landsat    # sql/01 to sql/05, writes data/derived/analysis_table.csv
uvx marimo@latest edit notebooks/02_part_a_stats.py --sandbox
```
