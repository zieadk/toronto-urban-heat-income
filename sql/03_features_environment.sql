-- Park, building, canopy, and impervious cover, plus distance to Lake Ontario.
-- Percentages use mapped land (land cover minus unclassified open lake) as the denominator.
-- Areas are in EPSG:2952. The spatial join stays in 4326 so the indexes are used.

-- Older databases: add the column this file now fills (01 has it for new ones).
ALTER TABLE environmental_features ADD COLUMN IF NOT EXISTS mapped_area_m2 DOUBLE PRECISION;

WITH land_cover AS (
    -- 0 unclassified, 1 tree, 2 grass, 3 bare, 4 water, 5 building, 6 road, 7 other, 8 shrub.
    -- Canopy is tree only. Impervious is building, road, and other.
    SELECT
        hoodno                                                 AS neighbourhood_id,
        sum(shape_area) FILTER (WHERE gridcode <> 0)           AS mapped_m2,
        sum(shape_area) FILTER (WHERE gridcode = 1)            AS canopy_m2,
        sum(shape_area) FILTER (WHERE gridcode IN (5, 6, 7))   AS impervious_m2
    FROM staging_land_cover
    WHERE hoodno <> 0                                          -- 0 = outside every neighbourhood
    GROUP BY hoodno
),
n AS (
    SELECT neighbourhood_id, geom, ST_Transform(geom, 2952) AS geom_2952
    FROM neighbourhood
),
-- Union before measuring area, or overlapping roofs and parks get counted twice.
-- Clip a feature that crosses a boundary. Skip that when it sits fully inside.
building_area AS (
    SELECT n.neighbourhood_id,
           ST_Area(ST_Union(
               CASE WHEN ST_Within(b.geom, n.geom) THEN ST_Transform(b.geom, 2952)
                    ELSE ST_CollectionExtract(ST_Intersection(ST_Transform(b.geom, 2952), n.geom_2952), 3)
               END)) AS building_m2
    FROM n JOIN building b ON ST_Intersects(b.geom, n.geom)
    GROUP BY n.neighbourhood_id
),
park_area AS (
    SELECT n.neighbourhood_id,
           ST_Area(ST_Union(
               CASE WHEN ST_Within(p.geom, n.geom) THEN ST_Transform(p.geom, 2952)
                    ELSE ST_CollectionExtract(ST_Intersection(ST_Transform(p.geom, 2952), n.geom_2952), 3)
               END)) AS park_m2
    FROM n JOIN park p ON ST_Intersects(p.geom, n.geom)
    GROUP BY n.neighbourhood_id
),
-- Centroid to the Lake Ontario shoreline. The lake arrives as tiles, so union it first.
-- Two lakefront centroids fall in the harbour and come out at 0.
lake AS (
    SELECT ST_Transform(ST_Union(geom), 2952) AS geom FROM staging_lake
),
lake_distance AS (
    SELECT n.neighbourhood_id, ST_Distance(ST_Centroid(n.geom_2952), lake.geom) AS dist_lake_m
    FROM n, lake
)
INSERT INTO environmental_features (neighbourhood_id, mapped_area_m2, park_pct, building_pct, canopy_pct, impervious_pct, dist_lake_m)
SELECT
    lc.neighbourhood_id,
    lc.mapped_m2,
    100 * coalesce(pa.park_m2, 0)     / lc.mapped_m2,   -- a hood with no park rows has 0% park
    100 * coalesce(ba.building_m2, 0) / lc.mapped_m2,
    100 * coalesce(lc.canopy_m2, 0)   / lc.mapped_m2,
    100 * coalesce(lc.impervious_m2, 0) / lc.mapped_m2,
    ld.dist_lake_m
FROM land_cover lc
JOIN neighbourhood USING (neighbourhood_id)
LEFT JOIN building_area ba USING (neighbourhood_id)
LEFT JOIN park_area pa USING (neighbourhood_id)
JOIN lake_distance ld USING (neighbourhood_id)
ON CONFLICT (neighbourhood_id) DO UPDATE SET
    mapped_area_m2 = EXCLUDED.mapped_area_m2,
    park_pct       = EXCLUDED.park_pct,
    building_pct   = EXCLUDED.building_pct,
    canopy_pct     = EXCLUDED.canopy_pct,
    impervious_pct = EXCLUDED.impervious_pct,
    dist_lake_m    = EXCLUDED.dist_lake_m;

-- Population density on the same mapped-land denominator (02b leaves it NULL).
UPDATE demographics d
SET population_density = d.population / (e.mapped_area_m2 / 1e6)   -- people per km2 of mapped land
FROM environmental_features e
WHERE e.neighbourhood_id = d.neighbourhood_id;

DROP TABLE staging_land_cover, staging_lake;

-- Verify:
--   SELECT count(*) FROM environmental_features;                          -- expect 158
--   SELECT count(*) FROM environmental_features
--   WHERE park_pct IS NULL OR building_pct IS NULL OR canopy_pct IS NULL OR impervious_pct IS NULL
--      OR dist_lake_m IS NULL;                                          -- expect 0
--   SELECT min(park_pct), max(park_pct), min(building_pct), max(building_pct),
--          min(canopy_pct), max(canopy_pct), min(impervious_pct), max(impervious_pct)
--   FROM environmental_features;                                          -- all within 0-100
--   SELECT min(dist_lake_m), max(dist_lake_m) FROM environmental_features; -- expect 0 to ~16.4 km
