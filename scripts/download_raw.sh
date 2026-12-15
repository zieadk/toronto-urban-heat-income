#!/usr/bin/env bash
# Pull every data/raw/ source used by this project, straight from Toronto Open Data's CKAN.
# data/raw/ is gitignored (see data/raw/README.md) — this script is how a peer reproduces it.
# See data/README.md for what each dataset is used for.
set -euo pipefail
cd "$(dirname "$0")/.."

mkdir -p data/raw/neighbourhoods data/raw/neighbourhood-profiles data/raw/green-spaces \
         data/raw/building-outlines data/raw/forest-land-cover data/raw/parks-and-recreation-facilities \
         data/raw/ontario-hydro-network data/raw/3d-massing data/raw/zoning data/raw/centreline

# Neighbourhoods (study area polygons)
curl -L "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/fc443770-ef0a-4025-9c2c-2cb558bfab00/resource/0719053b-28b7-48ea-b863-068823a93aaa/download/neighbourhoods-4326.geojson" \
    -o data/raw/neighbourhoods/neighbourhoods-4326.geojson

# 2021 Census Neighbourhood Profiles (158-model) — income, population, demographics
curl -L "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/6e19a90f-971c-46b3-852c-0c48c436d1fc/resource/19d4a806-7385-4889-acf2-256f1e079060/download/nbhd_2021_census_profile_full_158model.xlsx" \
    -o data/raw/neighbourhood-profiles/nbhd_2021_census_profile_full_158model.xlsx

# Green Spaces — polygon source for park_pct (parks + broader green space, has AREA_CLASS field)
curl -L "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/9a284a84-b9ff-484b-9e30-82f22c1780b9/resource/7a26629c-b642-4093-b33c-a5a21e4f3d22/download/green-spaces-4326.geojson" \
    -o data/raw/green-spaces/green-spaces-4326.geojson

# Topographic Mapping - Building Outlines — building_pct source (gpkg: smallest WGS84 format)
curl -L "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/09a930cc-2a52-49b2-866d-52ac7f769a73/resource/0441f3a6-b23e-40c9-b56c-6b459db565d8/download/building-outlines-4326.gpkg" \
    -o data/raw/building-outlines/building-outlines-4326.gpkg

# Forest and Land Cover (2018 Tree Canopy Study) — canopy_pct / impervious_pct source
curl -L "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/61642048-56bb-4050-b7c3-f569fcf94527/resource/69419e11-2dfa-4bcc-bed0-43a9dd2d0973/download/landcover2018_gdb.zip" \
    -o data/raw/forest-land-cover/landcover2018_gdb.zip
unzip -oq data/raw/forest-land-cover/landcover2018_gdb.zip -d data/raw/forest-land-cover/
curl -L "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/61642048-56bb-4050-b7c3-f569fcf94527/resource/0b1a8fa1-3a3a-4dd2-a10c-2a1022207de2/download/2018-land-cover-documentation.docx" \
    -o data/raw/forest-land-cover/2018-land-cover-documentation.docx

# Parks and Recreation Facilities — points only, NOT used for park_pct.
# Pulled for completeness / possible facility-density predictor later.
curl -L "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/cbea3a67-9168-4c6d-8186-16ac1a795b5b/resource/f6cdcd50-da7b-4ede-8e60-c3cdba70b559/download/parks-and-recreation-facilities-4326.geojson" \
    -o data/raw/parks-and-recreation-facilities/parks-and-recreation-facilities-4326.geojson

# Ontario Hydro Network - Shoreline, clipped to Toronto via ArcGIS REST bbox query
# (the province-wide shapefile/gdb is 1.28GB, not worth it for a coastline).
# distance-to-water predictor.
curl -sL "https://ws.lioservices.lrc.gov.on.ca/arcgis2/rest/services/LIO_OPEN_DATA/LIO_Open01/MapServer/14/query?geometry=-79.65,43.57,-79.10,43.86&geometryType=esriGeometryEnvelope&inSR=4326&outSR=4326&spatialRel=esriSpatialRelIntersects&outFields=*&f=geojson" \
    -o data/raw/ontario-hydro-network/shoreline-toronto-bbox-4326.geojson

# Ontario Hydro Network - Waterbody, Lake Ontario only (11 tiled polygons, Canadian side) —
# dist_lake_m source. The shoreline layer above covers every creek/pond bank, so it can't
# isolate lake cooling.
curl -sL "https://ws.lioservices.lrc.gov.on.ca/arcgis2/rest/services/LIO_OPEN_DATA/LIO_Open01/MapServer/25/query?where=OFFICIAL_NAME_LABEL%3D%27Lake%20Ontario%20(lac%20Ontario)%27&outFields=OGF_ID,OFFICIAL_NAME_LABEL,WATERBODY_TYPE&outSR=4326&f=geojson" \
    -o data/raw/ontario-hydro-network/lake-ontario-4326.geojson

# Topographic Mapping - Edge of Road / Sidewalks / Parking Lots (Feb 2026) — VALIDATION ONLY,
# not predictors: sql/03b_validate_coverage.sql checks the 2018 land cover road/other classes
# against them.
mkdir -p data/raw/edge-of-road data/raw/sidewalks data/raw/parking-lots
curl -L "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/21545630-0c50-4235-bcd4-276910a0643f/resource/d746d645-f092-479d-a8f8-e9abbb0b7e48/download/edge-of-roadway-4326.gpkg" \
    -o data/raw/edge-of-road/edge-of-roadway-4326.gpkg
curl -L "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/02e9d0b9-a7c8-45e6-9200-ba17decf65c6/resource/be4e2b2c-b73a-4bfb-b68e-96f0001328f6/download/sidewalks-4326.gpkg" \
    -o data/raw/sidewalks/sidewalks-4326.gpkg
curl -L "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/bb408f36-6824-4158-8a12-d4efe6465959/resource/df5c830d-41de-4b49-8b83-ce7b104e3ac5/download/parking-lot-4326.gpkg" \
    -o data/raw/parking-lots/parking-lot-4326.gpkg

# 3D Massing (2025) — building heights for bldg_volume_m / bldg_height_m / tall_pct (sql/03c_building_height.sql)
curl -L "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/387b2e3b-2a76-4199-8b3b-0b7d22e2ec10/resource/667237d6-4d3c-4cf3-8cb7-e91c48d59375/download/3dmassingshapefile_2025_wgs84.zip" \
    -o data/raw/3d-massing/3dmassingshapefile_2025_wgs84.zip
unzip -oq data/raw/3d-massing/3dmassingshapefile_2025_wgs84.zip -d data/raw/3d-massing/

# Zoning By-law 569-2013 Zoning Area (industrial_pct source) and Toronto Centreline (dist_expressway_m
# source) — sql/03d_industrial_expressway.sql. Use the package-id URLs: the name-based dataset URLs return
# an error page instead of the file.
curl -L --fail "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/34927e44-fc11-4336-a8aa-a0dfb27658b7/resource/04c66c8d-1e51-4c1b-b50c-19e44f955f78/download/zoning-area-2952.gpkg" \
    -o data/raw/zoning/zoning-area-2952.gpkg
curl -L --fail "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/34927e44-fc11-4336-a8aa-a0dfb27658b7/resource/aa11a6f1-17fd-49b7-bbe4-f381bbc36f94/download/zoning_readme.txt" \
    -o data/raw/zoning/zoning_readme.txt
curl -L --fail "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/1d079757-377b-4564-82df-eb5638583bfb/resource/07b7d034-98a8-4666-be76-8450d6395c53/download/centreline-version-2-2952.gpkg" \
    -o data/raw/centreline/centreline-version-2-2952.gpkg

echo "Done."
