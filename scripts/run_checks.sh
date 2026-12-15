#!/usr/bin/env bash
# Optional validation and sensitivity checks. NOT needed to build analysis_table; run after
# run_all.py. Each check is independent: one failing does not stop the rest, and the exit
# status is the number that failed. Not yet run end to end.
#
#   scripts/run_checks.sh
#
# Left out on purpose (need credentials or are not checks):
#   scripts/ecostress_afternoon.py   needs an Earthdata login in ~/.netrc
#   scripts/report_figures.py        draws the report figures: uv run scripts/report_figures.py
set -uo pipefail
cd "$(dirname "$0")/.."

DB="${PGDATABASE:-ggr381_project}"
export PGDATABASE="$DB"
PY="${PYTHON:-.venv/bin/python}"
[ -x "$PY" ] || PY=python3
PG="PG:dbname=$DB"
failed=0
run() { printf '\n== %s\n' "$1"; shift; "$@" || { echo "FAILED: $1" >&2; failed=$((failed + 1)); }; }

# 03b: 2018 land cover vs the City's road / sidewalk / parking layers (read-only on the main tables).
check_03b() {
    set -e
    ogr2ogr --config OGR_ORGANIZE_POLYGONS SKIP -f PostgreSQL "$PG" \
        data/raw/forest-land-cover/LandCover2018.gdb LandCover2018 \
        -nln staging_land_cover -overwrite -nlt NONE -select gridcode,HoodNo,Shape_Area
    for pair in edge-of-road/edge-of-roadway:staging_road sidewalks/sidewalks:staging_sidewalk \
                parking-lots/parking-lot:staging_parking; do
        ogr2ogr -f PostgreSQL "$PG" "data/raw/${pair%%:*}-4326.gpkg" \
            -nln "${pair##*:}" -overwrite -gt 65536 \
            -lco GEOMETRY_NAME=geom -nlt MULTIPOLYGON -t_srs EPSG:4326 -select SUBTYPE_DESC
    done
    psql -d "$DB" -v ON_ERROR_STOP=1 -f sql/03b_validate_coverage.sql
}

run "sql/03b land cover coverage check"       check_03b
run "numpy vs PostGIS zonal stats agree"       "$PY" scripts/compare_zonal_stats.py
run "own LST vs USGS ST (pixel level)"         "$PY" scripts/validate_own_lst.py
run "own LST vs USGS, by building volume"      "$PY" scripts/validate_lst_by_height.py
run "ACES air-temperature check (network)"     "$PY" scripts/aces_air_check.py

echo
echo "$failed check(s) failed."
exit "$failed"
