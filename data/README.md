# Data

Raw data is not stored here. All of it is open, and `scripts/download_raw.sh` downloads the City of Toronto and Ontario layers into `data/raw/` (git-ignored). Landsat scenes are read from Microsoft Planetary Computer by `scripts/landsat_shortlist.py` and `scripts/landsat_zonal.py`, with no login.

| Layer | Used for | Source |
|---|---|---|
| Neighbourhoods (158) | Study units | [Toronto Open Data](https://open.toronto.ca/dataset/neighbourhoods/) |
| Neighbourhood Profiles, 2021 Census | Low-income share (LIM-AT), median household income, population | [Toronto Open Data](https://open.toronto.ca/dataset/neighbourhood-profiles/) |
| Landsat 8/9 Collection 2 Level-2, 31 summer passes, 2023–2026 | Surface temperature (target) | [USGS](https://www.usgs.gov/landsat-missions/landsat-collection-2-surface-temperature) |
| Forest and Land Cover, 2018 | Tree canopy, impervious surface | [Toronto Open Data](https://open.toronto.ca/dataset/forest-and-land-cover/) |
| Building Outlines | Building cover | [Toronto Open Data](https://open.toronto.ca/dataset/topographic-mapping-building-outlines/) |
| 3D Massing, 2025 | Building height, volume, shadow | [Toronto Open Data](https://open.toronto.ca/dataset/3d-massing/) |
| Green Spaces | Park cover | [Toronto Open Data](https://open.toronto.ca/dataset/green-spaces/) |
| Zoning By-law 569-2013; Toronto Centreline | Industrial land, expressway distance (stress tests) | [Zoning](https://open.toronto.ca/dataset/zoning-by-law/), [Centreline](https://open.toronto.ca/dataset/toronto-centreline-tcl/) |
| Ontario Hydro Network, Waterbody | Distance to Lake Ontario | [Ontario GeoHub](https://geohub.lio.gov.on.ca/datasets/mnrf::ontario-hydro-network-ohn-waterbody) |
| Toronto City climate station | Air temperature at overpass | [ECCC](https://climate.weather.gc.ca/historical_data/search_historic_data_e.html) |
| ECOSTRESS L2T LSTE V002 | Afternoon check only | [NASA LP DAAC](https://doi.org/10.5067/ECOSTRESS/ECO_L2T_LSTE.002) |
| GTA ACES mobile surveys | Air temperature check only | [2022](https://doi.org/10.18164/e56ea8c3-1267-49a7-863b-8ae00eabf11f), [2023](https://doi.org/10.18164/5b90420e-70dc-482a-9407-394529095a19) |

Contains information licensed under the Open Government Licence – Toronto, the Open Government Licence – Ontario and the Open Government Licence – Canada.

## `derived/`

Small tables computed by the code in this repository. The main ones:

- `analysis_table.csv`: one row per neighbourhood with surface heat and every predictor. This is the input to the models.
- `spatial_blocks.csv`: the seven contiguous cross-validation blocks.
- `queen_neighbours.csv`: pairs of neighbourhoods that share an edge or corner (the spatial weights).
- `heat_pass_hood.csv`: mean surface temperature per neighbourhood and Landsat pass.
- `lst_validation*.csv`, `ecostress_*.csv`, `aces_air_hood.csv`: validation checks.
