# ECOSTRESS afternoon check: do tall downtown neighbourhoods stay cool after Landsat's overpass?

2026-10-15. Sensitivity check for the Discussion. It does not change the analysis target or any decision.

**Question.** Part A found that tall downtown neighbourhoods (often lower-income) are *cool* in our Landsat LST. Mean building height cools by −0.18 °C per m. Li et al. (2026), using 114 air-temperature sensors, put the downtown core hottest in air and heat-stress terms. Landsat passes at ~16:00 UTC, which is about 12:00 EDT or 10:40 local solar time, when tower shadows are still long. Is downtown-cool only a late-morning effect?

**Answer: not as a group.** The overall pattern holds through the afternoon: r = 0.85–0.98 against our Landsat composite. As a group, the tall neighbourhoods do not move up the ranking after Landsat's overpass.

- In all three late-afternoon scenes (solar 14:30–16:00), their median rank is cooler than in the Landsat composite: 102, 117 and 138, against 92.
- Two of those three fall inside the spread of single Landsat passes (median rank 60–127).
- The strongest cooling comes from one scene that may be hazy. Without it, the waterfront towers (Harbourfront-CityPlace, Wellington Place) rank *hotter* in the late afternoon, while the Yonge / Church / St. James Town towers rank cooler.
- Same-day and next-day pairs at noon and early afternoon tend to put the towers somewhat hotter in ECOSTRESS than in Landsat (3 of 4 pairs). The sensor difference is therefore not zero.

## Data and method

- **ECOSTRESS** L2T LSTE V002 (70 m, NASA LP DAAC), tile 17TPJ, which covers all of Toronto. `scripts/ecostress_afternoon.py candidates` lists every June–August 2023–2026 scene from 13:00 to 18:00 EDT: 39 orbits, in `data/derived/ecostress_candidates.csv`.
  - Coverage comes from the public browse images, so no login is needed.
  - The candidate table's cloud % is **not** a cloud screen (see caveats). Use the per-scene table below.
- **Thirteen scenes** had ≥ 140 neighbourhoods covered (or a same-day Landsat pair) and were downloaded (`compare`, needs an Earthdata login in `~/.netrc`). For each scene:
  - Resample to the Landsat project grid (nearest) and keep land pixels. Drop pixels that are water (ECOSTRESS water mask), cloud (ECOSTRESS cloud mask), or **colder than the Toronto City air temperature at the pass, plus 60 m around them**.
  - A neighbourhood is scored if ≥ 50% of its land is clear.
  - **Anomaly** = neighbourhood mean − mean of the 102 reference neighbourhoods. This is the same as `sql/04_features_heat.sql`.
  - The reference does not affect r or the ranks, since it subtracts one constant per scene.
- **Comparison** is against `heat_anomaly_c`. That is recomputed here from the 31 Landsat rasters in numpy (r = 1.0000 against `analysis_table.csv`), so the same masks can be applied to both.
  - "Inland" drops land within 120 m of Lake Ontario in both datasets. A 70 m pixel at the shore can include cold lake water, which would make waterfront towers look cool for a resolution reason.
- **Tall neighbourhoods** = the top 10 by `tall_pct`.
- **Ranks:** 1 = hottest of 158.
- **Solar time:** Toronto solar noon is ~13:20 EDT, so scenes at 13:00–13:45 EDT are really noon, not afternoon. Scenes are binned by local solar time.

Per-neighbourhood anomalies: `data/derived/ecostress_hood.csv` (orbit × mask × neighbourhood).

## Per scene (all land)

| Date | EDT | Solar | Hoods | Cold land % | Ref LST − air °C | r vs Landsat composite | Median tall rank | Tall mean anomaly °C |
|---|---|---|---|---|---|---|---|---|
| Landsat composite (31 passes) | ~12:00 | ~10:40 | 158 | | | 1 | 92 | −0.77 |
| 2023-08-19 | 13:04 | 11:42 | 158 | 0.6 | +10.5 | 0.88 | 86 | −0.40 |
| 2025-08-15 | 13:14 | 11:52 | 158 | 0.0 | +15.1 | 0.94 | 120 | −1.49 |
| 2023-06-19 | 13:13 | 11:54 | 158 | 0.9 | +13.0 | 0.90 | 73 | +0.09 |
| 2024-08-15 | 13:37 | 12:15 | 158 | 1.3 | +11.5 | 0.95 | 102 | −1.09 |
| 2024-06-15 | 13:39 | 12:21 | 158 | 0.5 | +14.3 | 0.95 | 109 | −1.07 |
| 2026-06-12 | 14:14 | 12:57 | 117 | **27.6** | +10.5 | **0.38** | 32 | +1.47 |
| 2024-08-14 | 14:26 | 13:04 | 122 | 0.2 | +15.0 | 0.92 | 55 | +0.33 |
| 2025-06-12 | 14:31 | 13:14 | 158 | 0.9 | +14.1 | 0.91 | 106 | −0.80 |
| 2025-08-11 | 14:52 | 13:29 | 158 | 0.4 | +11.8 | 0.74 | 122 | −0.98 |
| 2025-07-28 | 14:55 | 13:30 | 158 | 1.1 | +11.3 | 0.90 | 114 | −1.05 |
| 2026-06-08 | 15:48 | 14:32 | 156 | 3.5 | +9.4 | 0.60 | 138 | −2.45 |
| 2026-08-03 | 17:09 | 15:45 | 157 | 6.2 | +5.8 | 0.79 | 117 | −0.91 |
| 2025-07-21 | 17:20 | 15:56 | 153 | 3.0 | +8.4 | 0.77 | 102 | −0.44 |

- **2026-06-12** is covered in popcorn cumulus (checked visually). The cold screen removes 28% of the land, and what is left still correlates at only 0.38. It is excluded from the bins below.
- **2024-08-14** has only 122 neighbourhoods: the swath edge cuts off north Toronto.

## Tall neighbourhoods: rank at Landsat time vs ECOSTRESS by time of day

Each bin is the mean anomaly over its scenes, then ranked (1 = hottest of 158). The inland mask in brackets.

| Neighbourhood | tall_pct | Landsat composite (~10:40 solar) | ECOSTRESS noon, 11:40–12:20 solar (5 scenes) | Early afternoon, 13:00–13:30 solar (4) | Late afternoon, 14:30–16:00 solar (3) |
|---|---|---|---|---|---|
| Yonge-Bay Corridor | 30.9 | 120 (123) | 108 (110) | 110 (110) | 136 (137) |
| Downtown Yonge East | 20.0 | 76 (76) | 83 (85) | 94 (94) | 135 (136) |
| Wellington Place | 19.3 | 89 (90) | 63 (64) | 82 (82) | 107 (107) |
| Bay-Cloverhill | 14.9 | 129 (132) | 115 (116) | 121 (123) | 142 (142) |
| Church-Wellesley | 14.6 | 81 (81) | 82 (84) | 99 (99) | 140 (140) |
| Yonge-Doris | 12.8 | 87 (88) | 99 (103) | 73 (73) | 59 (59) |
| Harbourfront-CityPlace | 12.7 | 131 (127) | 133 (127) | 137 (132) | 134 (133) |
| North St.James Town | 10.8 | 112 (115) | 123 (124) | 119 (121) | 151 (150) |
| North Toronto | 10.0 | 90 (91) | 101 (105) | 92 (92) | 96 (96) |
| South Eglinton-Davisville | 6.3 | 93 (94) | 88 (90) | 105 (105) | 99 (99) |
| **Median of these 10 ranks** | | 92 | 100 | | 134.5 |
| **r vs Landsat composite (158 hoods)** | | 1 | **0.98** (0.98) | **0.92** (0.91) | **0.85** (0.85) |

Late-afternoon sensitivity (all land):

| Neighbourhood | Late, without 2026-06-08 (2 scenes) | Late, no cold-pixel screen (3 scenes) |
|---|---|---|
| Yonge-Bay Corridor | 114 | 129 |
| Downtown Yonge East | 118 | 128 |
| Wellington Place | 66 | 105 |
| Bay-Cloverhill | 111 | 135 |
| Church-Wellesley | 122 | 133 |
| Yonge-Doris | 79 | 56 |
| Harbourfront-CityPlace | 80 | 132 |
| North St.James Town | 140 | 144 |
| North Toronto | 109 | 94 |
| South Eglinton-Davisville | 90 | 97 |
| Median | 110 | 130.5 |

**Noise floor.** A single Landsat pass on its own puts the median tall rank anywhere from 60 to 127 (SD 15 over the 31 passes, all land). Inland, the range is 62–130 (SD 16). Single-scene and 2–3-scene ECOSTRESS values should be read against that spread, not against the composite alone.

## Same-day and next-day pairs (all land)

These separate time of day from day-to-day weather. Each row shows r between the ECOSTRESS scene and that Landsat pass, and the median tall rank in each, over the neighbourhoods valid in both.

| ECOSTRESS | Landsat pass | r | Median tall rank, Landsat → ECOSTRESS |
|---|---|---|---|
| 2023-06-19 13:13 EDT (noon) | 2023-06-18 | 0.87 | 76 → 66 |
| 2023-08-19 13:04 EDT (noon) | 2023-08-20 | 0.79 | 108 → 82 |
| 2024-08-15 13:37 EDT (noon) | 2024-08-15, same day | 0.93 | 91 → 102 |
| 2024-08-14 14:26 EDT (13:04 solar) | 2024-08-14, same day | 0.90 | 79 → 55 (122 hoods, north Toronto missing) |
| 2025-08-11 14:52 EDT (13:29 solar) | 2025-08-10 (the likely-haze pass) | 0.54 | 74 → 119 |

## Reading it

1. **The sensor difference is small at group level but not zero.**
   - The 5 noon ECOSTRESS scenes, averaged, correlate with our 31-pass Landsat composite at r = 0.98. Their median tall rank is 100, against 92 in the composite.
   - Pair by pair, though, ECOSTRESS ranks the towers hotter than same-day or next-day Landsat in 3 of the 4 noon / early-afternoon pairs (76 → 66, 108 → 82, 79 → 55). The fourth goes the other way (91 → 102).
   - The 2024-08-14 pair is the cleanest test: same day, about 2.5 h apart, ranks over the same 122 neighbourhoods. It is one of the three.
   - So part of any "towers hotter in ECOSTRESS" is sensor, not time of day: temperature-emissivity separation, 70 m pixels and off-nadir views that see walls.
2. **Late afternoon** (3 scenes, 14:30–16:00 solar): no sign that the towers as a group move up.
   - All three scenes put their median rank cooler than the composite (102, 117, 138 vs 92). That holds even though the same sensor ranks them slightly hotter at noon.
   - The bin mean ranks most of them much cooler: Yonge-Bay 120 → 136, Downtown Yonge East 76 → 135, Church-Wellesley 81 → 140, North St. James Town 112 → 151.
   - But that is driven by 2026-06-08, a scene with r = 0.60 and dark, possibly hazy patches in the north.
   - Without 2026-06-08, the median is 110, inside the single-pass Landsat range. The split is then geographic:
     - The Yonge / Church / St. James Town towers stay cooler than at Landsat time.
     - The waterfront towers move up: Harbourfront-CityPlace 131 → 80, Wellington Place 89 → 66.
     - Yonge-Doris (North York Centre) moves up in every late version: 87 → 59 / 79.
3. **Early afternoon** (4 scenes, 13:00–13:30 solar) is close to Landsat (r = 0.92), with no consistent shift in the tall ranks.
4. **The masks don't drive the result.**
   - The lake-edge mask moves ranks by only a few places. Harbourfront-CityPlace being cool at noon is therefore not a 70 m shoreline artefact.
   - The cold-pixel cloud screen moved the late-bin ranks 5–7 places cooler. Without it the towers were already cooler than the composite (median 130.5 vs 92), so the screen did not create the result.

**For the Discussion.**
- Downtown towers being cool in *surface* temperature is not simply an artefact of Landsat's late-morning overpass. In the few clear afternoon ECOSTRESS scenes, the tall neighbourhoods as a group do not become hot. The core (Yonge-Bay, Bay-Cloverhill, Church-Wellesley, North St. James Town) stays among the coolest third.
- The evidence is thin: 3 late scenes, one of them doubtful. And the waterfront towers may warm relative to the city later in the day. Call it "no evidence that overpass time explains downtown-cool", not "proven to hold all day".
- That leaves the difference between LST and air temperature as the more likely way to reconcile our result with Li et al. (2026). LST over a tower district is a mix of shaded streets, roofs and walls. Air temperature and heat stress downtown come from things LST can't see: trapped longwave radiation, waste heat and slow night-time cooling.
- ECOSTRESS night passes would be the natural next check, but they are outside this task.

## Caveats

- **ECOSTRESS LST is not our LST.**
  - It uses temperature-emissivity separation, not our NDVI-threshold emissivity on Landsat band 10.
  - It is 70 m, resampled here by nearest neighbour onto our 30 m grid.
  - Its view angle varies from scene to scene. An off-nadir view sees more tower walls, which a near-nadir Landsat view does not.
  - The noon control (r = 0.98) suggests these differences matter less than time of day, but they are not zero.
- **Cloud masking differs and is weaker.**
  - The ECOSTRESS V2 cloud mask flags **no** cloud over Toronto land in any of the 13 scenes, even under obvious cumulus.
  - The public browse images therefore overstate clear area, which is why the candidate CSV's `clear_land_pct` ≈ `coverage_pct`.
  - The screen used here (land colder than the air at the pass, plus 60 m) is an ad-hoc substitute, not the Landsat QA_PIXEL mask.
  - Thin cloud, cloud warmer than the air, and haze can remain. 2026-06-08 (r = 0.60) and 2026-08-03 (ref LST only +5.8 °C above air) may carry some, and both are in the late-afternoon bin.
- **Few scenes:**
  - 3 in the late-afternoon bin: one in June (2026-06-08), one in July and one in August.
  - Only 2 truly same-day pairs.
  - These are single-scene snapshots, not 31-pass composites.
- **Air temperature** is Toronto City station only, at the nearest hour (ECCC hourly data in LST, UTC−5).

## Reproduce

```bash
.venv/bin/python scripts/ecostress_afternoon.py candidates
.venv/bin/python scripts/ecostress_afternoon.py compare 28083 29029 33697 34643 40312 34628 39317 40034 40251 44996 44935 39927 45806
```

`compare` needs a NASA Earthdata login in `~/.netrc` (`machine urs.earthdata.nasa.gov login … password …`, chmod 600). The GeoTIFFs (~1.3 MB each) are cached in `data/interim/ecostress/` (gitignored).
