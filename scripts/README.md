# scripts

Helpers called by `run_all.py`, plus optional checks.

- `load_demographics.py` — census spreadsheet to one row per neighbourhood.
- `building_height.py` — roof height and built volume on the Landsat grid.
- `building_shadow.py` — shadow at each kept overpass.
- `landsat_shortlist.py` — score summer passes and keep the clear ones.
- `landsat_lst.py` — our surface temperature where USGS leaves ST blank.
- `landsat_zonal.py` — cut kept passes to the Toronto grid and summarise by neighbourhood.
- `compare_zonal_stats.py` — numpy versus PostGIS zonal stats.
- `validate_own_lst.py` — our LST against USGS where USGS has a value.
- `validate_lst_by_height.py` — whether emissivity makes tall pixels look too cool.
- `ecostress_afternoon.py` — afternoon LST check for tall downtown neighbourhoods.
- `aces_air_check.py` — whether hot surfaces also have warmer air.
- `headline_models.py` — the README numbers (main model, Moran's I, cross-validation, SHAP) from the committed tables, no database.
- `cv_figure.py` — random versus spatially blocked cross-validation figure.
- `report_figures.py` — maps and the surface-versus-air scatter.

`download_raw.sh` downloads the raw layers. `run_checks.sh` runs the checks.
