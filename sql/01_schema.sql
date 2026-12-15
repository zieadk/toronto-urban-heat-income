-- Tables, keys, and spatial indexes for the neighbourhood heat database.
-- Raster tables are created by the scripts that load them. The note at the bottom is the reference.

CREATE TABLE IF NOT EXISTS neighbourhood (
    neighbourhood_id  INTEGER PRIMARY KEY,       -- AREA_SHORT_CODE from Toronto Open Data
    name              TEXT NOT NULL,
    area_m2           DOUBLE PRECISION,
    geom              GEOMETRY(MultiPolygon, 4326) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_neighbourhood_geom ON neighbourhood USING GIST (geom);

CREATE TABLE IF NOT EXISTS demographics (
    demographic_id     SERIAL PRIMARY KEY,
    neighbourhood_id   INTEGER NOT NULL REFERENCES neighbourhood(neighbourhood_id),
    census_year        INTEGER NOT NULL,
    population         INTEGER,
    low_income_pct     DOUBLE PRECISION,          -- LIM-AT
    median_income      DOUBLE PRECISION,
    population_density DOUBLE PRECISION,          -- people per km2 of mapped land; set by 03 (D1), not 02b
    UNIQUE (neighbourhood_id, census_year)
);

CREATE TABLE IF NOT EXISTS heat_observation (
    heat_id           SERIAL PRIMARY KEY,
    neighbourhood_id  INTEGER NOT NULL REFERENCES neighbourhood(neighbourhood_id),
    observation_date  DATE NOT NULL,
    mean_lst          DOUBLE PRECISION,           -- degrees C
    max_lst           DOUBLE PRECISION,
    anomaly_c         DOUBLE PRECISION,           -- mean_lst minus that pass's reference, degrees C (04)
    clear_frac        DOUBLE PRECISION            -- clear land pixels / land pixels, 0-1 (04)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_heat_observation_hood_date ON heat_observation (neighbourhood_id, observation_date);

CREATE TABLE IF NOT EXISTS park (
    park_id  SERIAL PRIMARY KEY,
    name     TEXT,
    geom     GEOMETRY(MultiPolygon, 4326) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_park_geom ON park USING GIST (geom);

CREATE TABLE IF NOT EXISTS building (
    building_id  SERIAL PRIMARY KEY,
    geom         GEOMETRY(MultiPolygon, 4326) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_building_geom ON building USING GIST (geom);

CREATE TABLE IF NOT EXISTS environmental_features (
    neighbourhood_id  INTEGER PRIMARY KEY REFERENCES neighbourhood(neighbourhood_id),
    park_pct          DOUBLE PRECISION,
    building_pct      DOUBLE PRECISION,
    canopy_pct        DOUBLE PRECISION,
    impervious_pct    DOUBLE PRECISION,
    mapped_area_m2    DOUBLE PRECISION,          -- land cover mapped area (polygon minus unclassified/open lake), m2; denominator for *_pct and population_density (03)
    dist_lake_m       DOUBLE PRECISION,          -- centroid to Lake Ontario shoreline, metres
    bldg_volume_m     DOUBLE PRECISION,          -- m3 of building per m2 of land (03c)
    bldg_height_m     DOUBLE PRECISION,          -- mean roof height of the built area, metres (03c)
    tall_pct          DOUBLE PRECISION,          -- % of land under building parts >= 30 m (03c)
    shadow_pct        DOUBLE PRECISION,          -- % of land in building shadow at overpass, mean of 31 passes (03c)
    industrial_pct    DOUBLE PRECISION,          -- % of mapped land zoned employment-industrial (03d)
    dist_expressway_m DOUBLE PRECISION           -- centroid to nearest expressway or ramp, metres (03d)
);

-- Raster tables, created by their loaders rather than here.
-- landsat_pass_raster: 31 passes, 256x256 tiles, EPSG:32617, 30 m.
--   band 1 = our LST on the USGS scale, band 2 = QA_PIXEL. Loaded by run_all.py.
-- heat_pass_hood_raster: clear-land mean and max LST per pass and neighbourhood. Built by 04a.
