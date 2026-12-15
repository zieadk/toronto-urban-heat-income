-- Check the 2018 land-cover classes against the City's newer road, sidewalk, parking, and building layers.
-- Read-only: prints the correlation and does not change the analysis tables.
-- Same denominator as 03. Class 7 also holds driveways and plazas, so it will not match sidewalk plus parking.

-- 35 source polygons are invalid (3 road, 4 sidewalk, 28 parking); repair as in 02c.
UPDATE staging_road     SET geom = ST_Multi(ST_CollectionExtract(ST_MakeValid(geom), 3)) WHERE NOT ST_IsValid(geom);
UPDATE staging_sidewalk SET geom = ST_Multi(ST_CollectionExtract(ST_MakeValid(geom), 3)) WHERE NOT ST_IsValid(geom);
UPDATE staging_parking  SET geom = ST_Multi(ST_CollectionExtract(ST_MakeValid(geom), 3)) WHERE NOT ST_IsValid(geom);

CREATE INDEX ON staging_road     USING GIST (geom);
CREATE INDEX ON staging_sidewalk USING GIST (geom);
CREATE INDEX ON staging_parking  USING GIST (geom);

CREATE TEMP TABLE coverage_check AS
WITH lc AS (
    SELECT hoodno                                        AS neighbourhood_id,
           sum(shape_area) FILTER (WHERE gridcode <> 0)  AS mapped_m2,
           sum(shape_area) FILTER (WHERE gridcode = 5)   AS building18_m2,
           sum(shape_area) FILTER (WHERE gridcode = 6)   AS road18_m2,
           sum(shape_area) FILTER (WHERE gridcode = 7)   AS other18_m2
    FROM staging_land_cover
    WHERE hoodno <> 0
    GROUP BY hoodno
),
n AS (
    SELECT neighbourhood_id, geom, ST_Transform(geom, 2952) AS geom_2952 FROM neighbourhood
),
road AS (
    SELECT n.neighbourhood_id,
           ST_Area(ST_Union(
               CASE WHEN ST_Within(r.geom, n.geom) THEN ST_Transform(r.geom, 2952)
                    ELSE ST_CollectionExtract(ST_Intersection(ST_Transform(r.geom, 2952), n.geom_2952), 3)
               END)) AS m2
    FROM n JOIN staging_road r ON ST_Intersects(r.geom, n.geom)
    GROUP BY n.neighbourhood_id
),
sidewalk_parking AS (
    SELECT n.neighbourhood_id,
           ST_Area(ST_Union(
               CASE WHEN ST_Within(s.geom, n.geom) THEN ST_Transform(s.geom, 2952)
                    ELSE ST_CollectionExtract(ST_Intersection(ST_Transform(s.geom, 2952), n.geom_2952), 3)
               END)) AS m2
    FROM n JOIN (SELECT geom FROM staging_sidewalk UNION ALL SELECT geom FROM staging_parking) s
         ON ST_Intersects(s.geom, n.geom)
    GROUP BY n.neighbourhood_id
)
SELECT lc.neighbourhood_id,
       e.building_pct                                   AS building26,
       100 * coalesce(lc.building18_m2, 0) / lc.mapped_m2 AS building18,
       100 * coalesce(road.m2, 0)          / lc.mapped_m2 AS road26,
       100 * coalesce(lc.road18_m2, 0)     / lc.mapped_m2 AS road18,
       100 * coalesce(sp.m2, 0)            / lc.mapped_m2 AS sidewalk_parking26,
       100 * coalesce(lc.other18_m2, 0)    / lc.mapped_m2 AS other18
FROM lc
JOIN environmental_features e USING (neighbourhood_id)
LEFT JOIN road USING (neighbourhood_id)
LEFT JOIN sidewalk_parking sp USING (neighbourhood_id);

SELECT 'building vs class 5' AS comparison, count(*) AS hoods,
       round(corr(building26, building18)::numeric, 3)          AS r,
       round(avg(building26 - building18)::numeric, 2)          AS mean_diff_pp,
       round(max(abs(building26 - building18))::numeric, 2)     AS max_abs_diff_pp
FROM coverage_check
UNION ALL
SELECT 'road vs class 6', count(*),
       round(corr(road26, road18)::numeric, 3),
       round(avg(road26 - road18)::numeric, 2),
       round(max(abs(road26 - road18))::numeric, 2)
FROM coverage_check
UNION ALL
SELECT 'sidewalk+parking vs class 7', count(*),
       round(corr(sidewalk_parking26, other18)::numeric, 3),
       round(avg(sidewalk_parking26 - other18)::numeric, 2),
       round(max(abs(sidewalk_parking26 - other18))::numeric, 2)
FROM coverage_check;

DROP TABLE staging_land_cover, staging_road, staging_sidewalk, staging_parking;
