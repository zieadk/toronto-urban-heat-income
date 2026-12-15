-- Industrial zoning share and distance to the nearest expressway, per neighbourhood.
-- Land outside By-law 569-2013 is not in the zoning layer, so it counts as zero.

\set ON_ERROR_STOP on
BEGIN;

-- A database created from the current 01 already has these; one from an older 01 gets them here.
ALTER TABLE environmental_features ADD COLUMN IF NOT EXISTS industrial_pct    DOUBLE PRECISION;  -- % of mapped land zoned employment-industrial
ALTER TABLE environmental_features ADD COLUMN IF NOT EXISTS dist_expressway_m DOUBLE PRECISION;  -- centroid to nearest expressway or ramp, m

WITH n AS (
    SELECT neighbourhood_id, ST_Transform(geom, 2952) AS geom_2952 FROM neighbourhood
),
industrial AS (
    SELECT n.neighbourhood_id,
           ST_Area(ST_Union(ST_CollectionExtract(ST_Intersection(z.geom, n.geom_2952), 3))) AS industrial_m2
    FROM n JOIN staging_zoning z ON ST_Intersects(z.geom, n.geom_2952)
    WHERE z.gen_zone = 4   -- employment industrial
    GROUP BY n.neighbourhood_id
),
expressway AS (
    SELECT ST_Union(geom) AS geom FROM staging_centreline
)
UPDATE environmental_features e
SET industrial_pct    = 100 * coalesce(i.industrial_m2, 0) / e.mapped_area_m2,   -- a hood with no industrial zoning has 0%
    dist_expressway_m = ST_Distance(ST_Centroid(n.geom_2952), x.geom)
FROM n
CROSS JOIN expressway x
LEFT JOIN industrial i USING (neighbourhood_id)
WHERE e.neighbourhood_id = n.neighbourhood_id;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM environmental_features
               WHERE industrial_pct IS NULL OR dist_expressway_m IS NULL
                  OR industrial_pct NOT BETWEEN 0 AND 100 OR dist_expressway_m < 0) THEN
        RAISE EXCEPTION 'industrial_pct / dist_expressway_m: NULL or out of range for % neighbourhoods',
            (SELECT count(*) FROM environmental_features
             WHERE industrial_pct IS NULL OR dist_expressway_m IS NULL
                OR industrial_pct NOT BETWEEN 0 AND 100 OR dist_expressway_m < 0);
    END IF;
END $$;

DROP TABLE staging_zoning, staging_centreline;

COMMIT;

-- Verify:
--   SELECT count(*) FROM environmental_features
--   WHERE industrial_pct IS NULL OR dist_expressway_m IS NULL;                   -- expect 0
--   SELECT n.name, round(e.industrial_pct::numeric, 1) FROM environmental_features e
--   JOIN neighbourhood n USING (neighbourhood_id) ORDER BY e.industrial_pct DESC LIMIT 10;
--                                                       -- expect industrial areas (West Humber-Clairville, ...)
