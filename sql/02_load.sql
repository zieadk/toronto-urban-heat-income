-- Load the 158 neighbourhood boundaries from staging_neighbourhoods.
-- Area is measured on the ellipsoid, so it does not depend on a local projection.

INSERT INTO neighbourhood (neighbourhood_id, name, area_m2, geom)
SELECT
    area_short_code::INTEGER,
    area_name,
    ST_Area(geom::geography),   -- geography cast gives accurate m2 without a local projection
    geom
FROM staging_neighbourhoods
ON CONFLICT (neighbourhood_id) DO UPDATE SET
    name = EXCLUDED.name,
    area_m2 = EXCLUDED.area_m2,
    geom = EXCLUDED.geom;

DROP TABLE staging_neighbourhoods;

-- Check: SELECT count(*) FROM neighbourhood;  -- 158
