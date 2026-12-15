# Landsat shortlist: summer 2023–2026

Every June–August Landsat 8/9 pass over Toronto from 2023 to 2026 (93 passes), scored by how clear each one is **over Toronto's land**, not the scene-wide cloud % USGS reports. Built by `scripts/landsat_shortlist.py`; full table in `data/derived/landsat_shortlist.csv` (the `recommended` column marks the 31 passes below), and the clear-land fraction for every pass × neighbourhood in `data/derived/landsat_hood_clear.csv`. Generated 2026-09-29; temperatures recomputed 2026-10-09 with our own LST (below). Pipeline diagram: `docs/diagrams/landsat_composite.svg`.

**Design.** The heat target is the average of every clear pass, not one scene. Each pass is first converted to an anomaly (neighbourhood LST minus that pass's reference, see below) so hot days don't dominate, then averaged across passes. The mean in °C is reported alongside so results stay readable. To test whether the urban–green (and income) gap widens on hotter days, plot each pass's neighbourhood spread against that day's air temperature across **all 31 passes**. There are too few heat-flagged passes to analyse on their own, so they're shown as examples.

## How passes were scored

- **Pass = one satellite on one day.** Path 18 rows 29 and 30 come from the same overpass and are mosaicked. Path 17 row 30 is a separate pass the next day; it covers 91–99.7% of Toronto, not all of it.
- **Overpass time:** ~16:00 UTC = 11:00 LST = **noon EDT** for both paths.
- **Land only:** inside the 158 neighbourhoods, minus Lake Ontario (up to 48% of hood 166 is lake).
- **Clear** = QA_PIXEL bits 0–4 all off (no fill, dilated cloud, cirrus, cloud or cloud shadow).
- **`hoods_clear_ge50`** = neighbourhoods (of 158) with at least 50% of their land clear. This is the gate: the per-pass anomaly only works if each pass sees nearly the same neighbourhoods.
- **`lst_minus_air_c`** = city mean LST minus Toronto City air temperature at 11:00 LST. Clear-sky summer passes run +7 to +15 °C. A pass near 0 has cloud or haze the QA mask missed.
- **Heat flag:** part of a run of 2+ consecutive days at Toronto City with max ≥ 31 °C and min ≥ 20 °C, or humidex ≥ 40. These are Environment Canada's heat-warning thresholds for southern Ontario under Ontario's harmonized Heat Warning and Information System (in place since 2016; [City of Toronto](https://www.toronto.ca/community-people/health-wellness-care/health-programs-advice/hot-weather/about-torontos-heat-relief-strategy/), [Can J Public Health 2020](https://doi.org/10.17269/s41997-020-00337-y)), applied here to *observed* rather than forecast weather. ECCC now issues colour-coded, impact-based warnings, so this flag is "met the thresholds", not "a warning was in effect". For example, 2024-06-20 fell inside the June 2024 warning but doesn't meet the thresholds at Toronto City (max 30.5 °C, humidex 39).
- **Temperature is our own LST, not USGS's ST band.** USGS's ST is 0 (no value) over about 27% of the clear land in central Toronto in every pass, same pixels each time, because its emissivity layer is missing there (we checked: ST, ST_QA and EMIS are missing together on 5.67M pixels across the 31 passes, with 42 exceptions; the thermal radiance and atmosphere layers are valid). `scripts/landsat_lst.py` redoes USGS's own inversion from the scene's radiance and atmosphere layers with an NDVI-thresholds emissivity (Skoković et al. 2014 / Sobrino et al. 2008, see `docs/literature.md`). Checked against USGS ST where it exists (`data/derived/lst_validation.csv`, 6 passes): with USGS's own emissivity we reproduce it within 0.2 K; with the NDVI emissivity the bias is −0.6 to −0.8 K and RMSE about 1.1 K, and the bias grows with NDVI (≈ −0.05 K at NDVI < 0.1, −0.8 K at NDVI > 0.5), so vegetated pixels run slightly cool relative to built-up ones. The set of 31 passes does not change: the clear counts use the QA band only. City mean LSTs below are 0.2–0.7 K lower than the USGS-ST values they replace.
- Pixels come from Microsoft Planetary Computer (same USGS Collection 2 files, no login). The scene list comes from USGS's own catalogue, which is how the missing 2026-08-04 pass below was caught.

## Threshold options

Tier 1 only, and passes with `lst_minus_air_c` < 5 dropped:

| Min neighbourhoods clear | Passes | 2023 | 2024 | 2025 | 2026 | Heat-flagged |
|---|---|---|---|---|---|---|
| ≥ 150 of 158 | 27 | 8 | 8 | 5 | 6 | 3 |
| **≥ 140 of 158 (recommended)** | **31** | 9 | 9 | 5 | 8 | 3 |
| ≥ 120 of 158 | 35 | 10 | 9 | 7 | 9 | 4 |
| ≥ 100 of 158 | 38 | 10 | 10 | 8 | 10 | 4 |

**Recommend ≥ 140**, i.e. at least ~89% of neighbourhoods clear on every pass. Loosening it adds passes whose clear area is lopsided (clouds over one side of the city), which biases that pass's city-wide mean and so every anomaly in it. 31 passes is plenty for a stable average, with every year represented.

## Recommended passes (31)

| Date | Path | Satellite | Clear land % | Hoods clear | City mean LST °C | Max air °C | Air at 11:00 °C | Max humidex | Heat flag |
|---|---|---|---|---|---|---|---|---|---|
| 2023-06-01 | 18 | Landsat 9 | 94.3 | 156 | 41.2 | 30.4 | 28.6 | 33 |  |
| 2023-06-17 | 18 | Landsat 9 | 97.7 | 158 | 34.2 | 25.4 | 23.2 | 25 |  |
| 2023-06-18 | 17 | Landsat 8 | 86.3 | 145 | 33.6 | 24.8 | 21.5 | 26 |  |
| 2023-06-25 | 18 | Landsat 8 | 100.0 | 158 | 37.6 | 28.2 | 25.8 | 35 |  |
| 2023-07-04 | 17 | Landsat 8 | 93.0 | 154 | 41.2 | 32.0 | 27.7 | 36 |  |
| 2023-07-11 | 18 | Landsat 8 | 98.7 | 157 | 39.6 | 30.3 | 26.4 | 35 |  |
| 2023-07-20 | 17 | Landsat 8 | 92.9 | 153 | 38.6 | 26.8 | 24.8 | 32 |  |
| 2023-08-20 | 18 | Landsat 9 | 91.7 | 150 | 37.4 | 27.9 | 23.7 | 33 |  |
| 2023-08-29 | 17 | Landsat 9 | 96.6 | 156 | 32.9 | 24.6 | 22.0 | 27 |  |
| 2024-06-20 | 17 | Landsat 8 | 91.5 | 155 | 38.4 | 30.5 | 26.9 | 39 |  |
| 2024-07-13 | 18 | Landsat 8 | 93.5 | 156 | 35.9 | 28.0 | 26.0 | 34 |  |
| 2024-07-14 | 17 | Landsat 9 | 91.5 | 153 | 37.7 | 28.6 | 26.9 | 36 |  |
| 2024-07-22 | 17 | Landsat 8 | 98.4 | 158 | 37.5 | 27.4 | 25.1 | 32 |  |
| 2024-07-29 | 18 | Landsat 8 | 99.1 | 158 | 38.3 | 28.7 | 26.4 | 35 |  |
| 2024-08-07 | 17 | Landsat 8 | 89.8 | 152 | 33.1 | 24.9 | 22.6 | 27 |  |
| 2024-08-14 | 18 | Landsat 8 | 99.4 | 158 | 35.8 | 27.3 | 25.7 | 30 |  |
| 2024-08-15 | 17 | Landsat 9 | 94.9 | 155 | 36.6 | 28.0 | 24.9 | 30 |  |
| 2024-08-30 | 18 | Landsat 8 | 80.5 | 142 | 32.6 | 27.3 | 23.0 | 34 |  |
| 2025-06-14 | 18 | Landsat 8 | 97.8 | 156 | 33.5 | 20.7 | 18.9 | < 25 |  |
| 2025-07-16 | 18 | Landsat 8 | 90.1 | 150 | 40.1 | 33.1 | 29.4 | 39 | **yes** |
| 2025-08-02 | 17 | Landsat 9 | 94.4 | 156 | 36.9 | 26.1 | 23.6 | 27 |  |
| 2025-08-09 | 18 | Landsat 9 | 95.5 | 156 | 41.7 | 32.1 | 27.6 | 38 | **yes** |
| 2025-08-10 | 17 | Landsat 8 | 92.9 | 155 | 34.6 | 32.0 | 27.8 | 39 | **yes** |
| 2026-06-01 | 18 | Landsat 8 | 83.9 | 143 | 31.6 | 19.3 | 16.9 | < 25 |  |
| 2026-07-11 | 18 | Landsat 9 | 90.5 | 149 | 39.8 | 26.1 | 24.7 | 31 |  |
| 2026-07-12 | 17 | Landsat 8 | 93.5 | 154 | 38.5 | 26.8 | 25.8 | 29 |  |
| 2026-07-20 | 17 | Landsat 9 | 97.1 | 158 | 36.2 | 25.5 | 22.2 | 29 |  |
| 2026-07-27 | 18 | Landsat 9 | 94.5 | 154 | 37.7 | 27.4 | 25.7 | 34 |  |
| 2026-08-05 | 17 | Landsat 9 | 97.6 | 158 | 39.8 | 29.6 | 26.3 | 34 |  |
| 2026-08-21 | 17 | Landsat 9 | 89.2 | 151 | 34.0 | 25.4 | 23.2 | 28 |  |
| 2026-08-29 | 17 | Landsat 8 | 94.3 | 156 | 31.3 | 25.8 | 21.2 | 29 |  |

Humidex "< 25" means ECCC reported none that day (it's only reported at 25 or above).

## Worth knowing

- **2026-08-04 (path 18, Landsat 8) is probably the clearest pass of 2026** (USGS scene cloud 0.02% / 0.38%) but isn't on Planetary Computer, so it's unscored. Adding it needs the files from USGS EarthExplorer with a free EROS account. Not heat-flagged (max 27.6 °C).
- **Caught by the LST-vs-air check:** 2024-08-31 (path 17) passes the cloud mask (72% clear, 128 hoods) but its city LST is only 0.0 °C above air temperature (0.6 °C on the old USGS ST), so something the QA band missed (thin cloud or haze) is over the city. Excluded. 2025-07-24 (91 hoods) is the same story: 0.4 °C above air on the old USGS ST; it now has no city mean (too few clear neighbourhoods to compute one).
- **2025-08-10 (path 17) looks hazy.** It's the day after 2025-08-09 with near-identical weather (max 32.0 vs 32.1 °C, 11:00 air 27.8 vs 27.6 °C), yet its city LST is **7.1 °C lower** (34.6 vs 41.7 °C). Every other back-to-back path 18/path 17 pair in the list agrees within ~1.8 °C, and it has the lowest LST-minus-air gap of the 31 (+6.8 °C). Likely haze or smoke the QA band missed. It passes the rules so it's still marked recommended; it stays in because dropping it barely moves the result (see the end of this note).
- **Heat passes are rare: 3 of 31, effectively 2 events.** All are summer 2025 (2025-07-16, and 08-09/08-10 back to back, with 08-10 suspect above). Too few for a separate heat-day analysis, which is why the proposal uses spread-vs-air-temperature across all 31 passes instead. The hottest pass of the period, **2025-06-23** (June 2025 heat dome: max 34.5 °C, humidex 41, city LST 43.6 °C), has 137 hoods clear, just under the bar; it's a good illustrative map even if it stays out of the average.
- **Path 17 is about half the recommended passes (16 of 31), and it keeps missing the same corner.** Its swath ends just short of north Etobicoke, so West Humber-Clairville and Mount Olive-Silverstone-Jamestown are clear in only 3 of the 16 path-17 passes (16–17 of 31 overall); Humber Summit, Rexdale-Kipling and Thistletown-Beaumond Heights get 24. The median neighbourhood is clear in all 31. Two consequences for `sql/04_features_heat.sql`:
  - Precedent: Ma (2024, §2.2.2) subtracts each day's city-wide mean LST and averages over the summer (MODIS). The fixed common reference set is our change to that, not from a paper. See `docs/literature.md`.
  - Don't use each pass's city-wide mean as its reference: on path-17 passes it would leave out the same north-west neighbourhoods every time and shift every anomaly in those passes. Use a **common reference set**: the mean over the **102 neighbourhoods clear in all 31 passes**. Alternative: fit neighbourhood + pass fixed effects, which handles uneven gaps directly.
  - Each neighbourhood's composite is still averaged over the passes where it's clear, so the north-Etobicoke values rest on ~16 passes instead of 31. Report the pass count per neighbourhood with the result.
- No Tier 2 passes were anywhere near the bar, so "Tier 1 only" doesn't cost anything.

## Sensitivity and decisions

1. The heat target is a multi-pass average, not a single scene.
2. Clear threshold: at least 140 of 158 neighbourhoods, with temperatures from our own LST (see "How passes were scored").
3. 2025-08-10 (likely haze) stays in: the composite with and without it correlates at r = 0.9998 (mean change 0.03 K, max 0.19 K, against a spread of 9.4 K).
