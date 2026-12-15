# sql

PostgreSQL 17 + PostGIS. `python3 run_all.py` runs these in order.

1. `01_schema.sql` — tables, keys, and spatial indexes.
2. `02_load.sql` — neighbourhood boundaries.
3. `02b_load_demographics.sql` — 2021 Census.
4. `02c_load_park_building.sql` — parks and building footprints.
5. `03_features_environment.sql` — cover and distance to the lake.
6. `03b_validate_coverage.sql` — land cover against newer City layers. Read-only.
7. `03c_building_height.sql` — height, volume, and shadow.
8. `03d_industrial_expressway.sql` — industrial land and expressway distance.
9. `04a_zonal_stats_raster.sql` — LST by neighbourhood from the rasters.
10. `04_features_heat.sql` — the per-pass anomaly.
11. `05_analysis_table.sql` — one row per neighbourhood.

The kept Landsat passes sit in `landsat_pass_raster`. `04a` clips each one to the neighbourhood, drops cloud and lake, and writes the table that `04` turns into the heat target.
