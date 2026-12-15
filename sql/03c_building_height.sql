-- Load building volume, height, tall share, and mean shadow into environmental_features.
-- The rasters are built in Python. This file reads the neighbourhood tables they write.

\set ON_ERROR_STOP on
BEGIN;

-- A database created from the current 01 already has these; one from an older 01 gets them here.
ALTER TABLE environmental_features ADD COLUMN IF NOT EXISTS bldg_volume_m DOUBLE PRECISION;  -- m3 of building per m2 of land
ALTER TABLE environmental_features ADD COLUMN IF NOT EXISTS bldg_height_m DOUBLE PRECISION;  -- mean roof height of built area, m
ALTER TABLE environmental_features ADD COLUMN IF NOT EXISTS tall_pct      DOUBLE PRECISION;  -- % of land under building parts >= 30 m
ALTER TABLE environmental_features ADD COLUMN IF NOT EXISTS shadow_pct    DOUBLE PRECISION;  -- % of land in building shadow at overpass, mean of 31 passes

CREATE TEMP TABLE staging_building_height (
    neighbourhood_id    INTEGER,
    bldg_volume_m       DOUBLE PRECISION,
    bldg_height_m       DOUBLE PRECISION,
    tall_pct            DOUBLE PRECISION,
    bldg_footprint_pct  DOUBLE PRECISION,
    n_land              INTEGER
);

\copy staging_building_height FROM 'data/derived/building_height_hood.csv' WITH (FORMAT csv, HEADER)

CREATE TEMP TABLE staging_building_shadow (
    observation_date  DATE,
    neighbourhood_id  INTEGER,
    shadow_frac       DOUBLE PRECISION,
    sun_azimuth       DOUBLE PRECISION,
    sun_elevation     DOUBLE PRECISION,
    scene             TEXT
);

\copy staging_building_shadow FROM 'data/derived/building_shadow_pass_hood.csv' WITH (FORMAT csv, HEADER)

UPDATE environmental_features e
SET bldg_volume_m = s.bldg_volume_m,
    bldg_height_m = s.bldg_height_m,
    tall_pct      = s.tall_pct
FROM staging_building_height s
WHERE s.neighbourhood_id = e.neighbourhood_id;

UPDATE environmental_features e
SET shadow_pct = s.shadow_pct
FROM (SELECT neighbourhood_id, 100 * avg(shadow_frac) AS shadow_pct   -- mean of all 31 passes
      FROM staging_building_shadow GROUP BY neighbourhood_id) s
WHERE s.neighbourhood_id = e.neighbourhood_id;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM environmental_features
               WHERE bldg_volume_m IS NULL OR bldg_height_m IS NULL OR tall_pct IS NULL OR shadow_pct IS NULL) THEN
        RAISE EXCEPTION '% neighbourhoods have no building height',
            (SELECT count(*) FROM environmental_features
             WHERE bldg_volume_m IS NULL OR bldg_height_m IS NULL OR tall_pct IS NULL OR shadow_pct IS NULL);
    END IF;
END $$;

COMMIT;

DROP TABLE IF EXISTS staging_massing;

-- Verify:
--   SELECT count(*) FROM environmental_features WHERE bldg_volume_m IS NOT NULL;   -- expect 158
--   SELECT min(bldg_volume_m), max(bldg_volume_m) FROM environmental_features;     -- ~0.5 to 28.1 m3/m2
--   SELECT n.name, round(e.bldg_volume_m::numeric, 1), round(e.bldg_height_m::numeric, 1)
--   FROM environmental_features e JOIN neighbourhood n USING (neighbourhood_id)
--   ORDER BY e.bldg_volume_m DESC LIMIT 5;                                         -- Yonge-Bay Corridor first (28.1, 56.4)
--   SELECT min(shadow_pct), max(shadow_pct) FROM environmental_features;            -- a few % in the suburbs, most downtown
