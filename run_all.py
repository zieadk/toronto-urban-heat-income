#!/usr/bin/env python3
"""Build the analysis database from the packaged data, through to analysis_table.

Run from this folder. The kept Landsat rasters and the shadow table are already in the package.
The rasters are masked to reduce file size (our surface temperature and QA band, cut to the 30 m grid,
not the full scenes); --rebuild-landsat redoes them from the archives.
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)

TOOLS = ["psql", "createdb", "dropdb", "ogr2ogr", "gdal_rasterize", "raster2pgsql"]
RAW_INPUTS = [
    "data/raw/neighbourhoods/neighbourhoods-4326.geojson",
    "data/raw/neighbourhood-profiles/nbhd_2021_census_profile_full_158model.xlsx",
    "data/raw/green-spaces/green-spaces-4326.geojson",
    "data/raw/building-outlines/building-outlines-4326.gpkg",
    "data/raw/forest-land-cover/LandCover2018.gdb",
    "data/raw/ontario-hydro-network/lake-ontario-4326.geojson",
    "data/raw/3d-massing/3DMassingShapefile_2025_WGS84.shp",
    "data/raw/zoning/zoning-area-2952.gpkg",
    "data/raw/centreline/centreline-version-2-2952.gpkg",
    "data/raw/edge-of-road/edge-of-roadway-4326.gpkg",
    "data/raw/sidewalks/sidewalks-4326.gpkg",
    "data/raw/parking-lots/parking-lot-4326.gpkg",
    "data/derived/building_shadow_pass_hood.csv",
]
LST_TIF_GLOB = "data/interim/landsat/lst_qa_*.tif"

args = None
DB = None
PY = None


def stage(title):
    print(f"\n=== {title}", flush=True)


def run(cmd, **kw):
    print("  $", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, check=True, **kw)


def psql_file(path):
    run(["psql", "-d", DB, "-v", "ON_ERROR_STOP=1", "-f", path])


def psql_cmd(sql):
    run(["psql", "-d", DB, "-v", "ON_ERROR_STOP=1", "-c", sql])


def ogr(src, *extra):
    run(["ogr2ogr", "-f", "PostgreSQL", f"PG:dbname={DB}", src, *extra])


def py(script):
    run([PY, script])


def preflight():
    missing = [t for t in TOOLS if not shutil.which(t)]
    if missing:
        sys.exit("Missing from PATH: " + ", ".join(missing) +
                 "\nInstall PostgreSQL 17 with PostGIS (incl. raster) and GDAL, then re-run:"
                 "\n  macOS:   Postgres.app (psql, raster2pgsql) + brew install gdal (ogr2ogr)"
                 "\n  Windows: PostGIS bundle from Stack Builder + OSGeo4W Shell (ogr2ogr); run this script from that shell"
                 "\n  Linux:   apt install postgresql postgis gdal-bin")
    absent = [p for p in RAW_INPUTS if not Path(p).exists()]
    if absent:
        sys.exit("Missing package files (unzip the package at this folder):\n  " + "\n  ".join(absent))
    if not glob.glob(LST_TIF_GLOB):
        sys.exit(f"No masked Landsat rasters found at {LST_TIF_GLOB}")


def setup_python():
    global PY
    venv = ROOT / ".venv"
    PY = str(venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
    if not Path(PY).exists():
        run([sys.executable, "-m", "venv", str(venv)])
    run([PY, "-m", "pip", "install", "-q", "-r", "requirements.txt"])


def make_database():
    stage("1. Database and extensions")
    if args.reset:
        run(["dropdb", "--if-exists", DB])
    exists = subprocess.run(["psql", "-d", "postgres", "-tAc",
                             f"SELECT 1 FROM pg_database WHERE datname = '{DB}'"],
                            capture_output=True, text=True, check=True).stdout.strip()
    if not exists:
        run(["createdb", DB])
    psql_cmd("CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS postgis_raster;")


def schema_and_neighbourhoods():
    stage("2. Schema (tables, keys, spatial indexes) and the 158 neighbourhoods")
    psql_file("sql/01_schema.sql")
    ogr("data/raw/neighbourhoods/neighbourhoods-4326.geojson", "-nln", "staging_neighbourhoods", "-overwrite",
        "-lco", "GEOMETRY_NAME=geom", "-nlt", "MULTIPOLYGON", "-t_srs", "EPSG:4326")
    psql_file("sql/02_load.sql")


def demographics():
    stage("3. 2021 Census demographics (XLSX to CSV, then attribute join)")
    py("scripts/load_demographics.py")
    psql_file("sql/02b_load_demographics.sql")


def parks_buildings():
    stage("4. Parks and building footprints")
    ogr("data/raw/green-spaces/green-spaces-4326.geojson", "-nln", "staging_green_spaces", "-overwrite",
        "-lco", "GEOMETRY_NAME=geom", "-nlt", "MULTIPOLYGON", "-t_srs", "EPSG:4326")
    ogr("data/raw/building-outlines/building-outlines-4326.gpkg", "-nln", "staging_buildings", "-overwrite",
        "-gt", "65536", "-lco", "GEOMETRY_NAME=geom", "-nlt", "MULTIPOLYGON", "-t_srs", "EPSG:4326")
    psql_file("sql/02c_load_park_building.sql")


def land_cover_staging():
    ogr("data/raw/forest-land-cover/LandCover2018.gdb", "LandCover2018", "--config", "OGR_ORGANIZE_POLYGONS", "SKIP",
        "-nln", "staging_land_cover", "-overwrite", "-nlt", "NONE", "-select", "gridcode,HoodNo,Shape_Area")


def environment_features():
    stage("5. Park, building, canopy, impervious cover and distance to Lake Ontario")
    land_cover_staging()
    ogr("data/raw/ontario-hydro-network/lake-ontario-4326.geojson", "-nln", "staging_lake", "-overwrite",
        "-lco", "GEOMETRY_NAME=geom", "-nlt", "MULTIPOLYGON", "-t_srs", "EPSG:4326")
    psql_file("sql/03_features_environment.sql")


def validate_coverage():
    stage("6. Check of land cover against the City's road, sidewalk and parking layers (read-only)")
    land_cover_staging()
    for path, name in [("edge-of-road/edge-of-roadway", "staging_road"), ("sidewalks/sidewalks", "staging_sidewalk"),
                       ("parking-lots/parking-lot", "staging_parking")]:
        ogr(f"data/raw/{path}-4326.gpkg", "-nln", name, "-overwrite", "-gt", "65536",
            "-lco", "GEOMETRY_NAME=geom", "-nlt", "MULTIPOLYGON", "-t_srs", "EPSG:4326", "-select", "SUBTYPE_DESC")
    psql_file("sql/03b_validate_coverage.sql")


def industrial_expressway():
    stage("7. Industrial land and distance to the nearest expressway")
    ogr("data/raw/zoning/zoning-area-2952.gpkg", "Zoning Area - 2952", "-nln", "staging_zoning", "-overwrite",
        "-gt", "65536", "-lco", "GEOMETRY_NAME=geom", "-nlt", "MULTIPOLYGON", "-dim", "XY", "-makevalid")
    ogr("data/raw/centreline/centreline-version-2-2952.gpkg", "-nln", "staging_centreline", "-overwrite",
        "-gt", "65536", "-lco", "GEOMETRY_NAME=geom", "-nlt", "MULTILINESTRING", "-dim", "XY",
        "-where", "FEATURE_CODE_DESC IN ('Expressway','Expressway Ramp')")
    psql_file("sql/03d_industrial_expressway.sql")


def building_form():
    stage("8. Building height, volume and shadow")
    ogr("data/raw/3d-massing/3DMassingShapefile_2025_WGS84.shp", "-nln", "staging_massing", "-overwrite",
        "-gt", "65536", "-lco", "GEOMETRY_NAME=geom", "-nlt", "MULTIPOLYGON", "-dim", "XY", "-t_srs", "EPSG:4326")
    py("scripts/building_height.py")
    if args.rebuild_landsat:
        py("scripts/building_shadow.py")        # network: sun angles per pass from the USGS archive
    psql_file("sql/03c_building_height.sql")


def load_landsat_rasters():
    psql_cmd("CREATE EXTENSION IF NOT EXISTS postgis_raster;")
    flags = ["-d", "-I", "-C"]                  # first file creates the table, index and constraints; the rest append
    for tif in sorted(glob.glob(LST_TIF_GLOB)):
        print(f"  raster2pgsql {tif}", flush=True)
        r2p = subprocess.Popen(["raster2pgsql", "-s", "32617", "-t", "256x256", "-F", *flags, tif,
                                "public.landsat_pass_raster"], stdout=subprocess.PIPE)
        subprocess.run(["psql", "-q", "-d", DB, "-v", "ON_ERROR_STOP=1"], stdin=r2p.stdout, check=True)
        r2p.stdout.close()
        if r2p.wait() != 0:
            sys.exit(f"raster2pgsql failed on {tif}")
        flags = ["-a"]
    psql_cmd("VACUUM ANALYZE landsat_pass_raster;")
    ogr("data/raw/ontario-hydro-network/lake-ontario-4326.geojson", "-nln", "staging_lake", "-overwrite",
        "-lco", "GEOMETRY_NAME=geom", "-nlt", "PROMOTE_TO_MULTI", "-t_srs", "EPSG:4326")


def heat():
    stage("9. Heat target: Landsat rasters in PostGIS, zonal statistics (about 15 min), per-pass anomaly")
    if args.rebuild_landsat:
        py("scripts/landsat_shortlist.py")      # network: scores every summer pass, keeps the clear ones
        py("scripts/landsat_zonal.py")          # network: our own LST per kept pass, cut to the grid
    load_landsat_rasters()
    psql_file("sql/04a_zonal_stats_raster.sql")
    psql_file("sql/04_features_heat.sql")


def analysis_table():
    stage("10. Analysis table (one row per neighbourhood) and CSV export")
    psql_file("sql/05_analysis_table.sql")
    n = sum(1 for _ in open("data/derived/analysis_table.csv", encoding="utf-8"))
    print(f"\nDone: data/derived/analysis_table.csv has {n} lines (expect 159: header + 158 neighbourhoods).")


def main():
    global args, DB
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("PGDATABASE", "ggr381_project"))
    ap.add_argument("--reset", action="store_true", help="drop the database first")
    ap.add_argument("--rebuild-landsat", action="store_true", help="redo Landsat steps from the archives (network)")
    args = ap.parse_args()
    DB = args.db
    os.environ["PGDATABASE"] = DB               # the Python scripts and psql read this
    preflight()
    Path("data/derived").mkdir(parents=True, exist_ok=True)
    Path("data/interim").mkdir(parents=True, exist_ok=True)
    stage("0. Python packages")
    setup_python()
    make_database()
    schema_and_neighbourhoods()
    demographics()
    parks_buildings()
    environment_features()
    validate_coverage()
    industrial_expressway()
    building_form()
    heat()
    analysis_table()


if __name__ == "__main__":
    main()
