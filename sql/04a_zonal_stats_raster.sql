-- Mean and max LST over clear land, per neighbourhood and Landsat pass, from the PostGIS rasters.
-- Lake inside a boundary is removed first. Writes heat_pass_hood.csv for 04.

\set ON_ERROR_STOP on

DROP TABLE IF EXISTS heat_pass_hood_raster;

CREATE TABLE heat_pass_hood_raster AS
WITH land AS (
    -- neighbourhood minus the lake, in the raster's projection
    SELECT n.neighbourhood_id,
           ST_Difference(ST_Transform(n.geom, 32617),
                         (SELECT ST_Transform(ST_Union(geom), 32617) FROM staging_lake)) AS geom
    FROM neighbourhood n
),
clipped AS (
    SELECT r.filename, l.neighbourhood_id,
           ST_Clip(r.rast, ARRAY[1, 2], l.geom, ARRAY[0, 65535]::double precision[], true) AS rast  -- pixel centre inside; band 2 nodata is 65535
    FROM landsat_pass_raster r
    JOIN land l ON ST_Intersects(r.rast, l.geom)
),
tile_stats AS (
    SELECT c.filename, c.neighbourhood_id,
           ST_Count(c.rast, 2, true) AS n_land,
           s.count AS n_clear, s.sum AS sum_lst, s.max AS max_lst
    FROM clipped c
    CROSS JOIN LATERAL ST_SummaryStats(
        ST_MapAlgebra(c.rast, 2, c.rast, 1,
            -- QA bits 0-4 off, and an LST value, then digital number to °C
            'CASE WHEN ([rast1.val]::int & 31) = 0 AND [rast2.val] > 0
                  THEN [rast2.val] * 0.00341802 + 149 - 273.15 END',
            '64BF'),
        1, true) s
    WHERE c.rast IS NOT NULL
)
SELECT substring(filename FROM '\d{4}-\d{2}-\d{2}')::date AS observation_date,
       neighbourhood_id,
       sum(sum_lst) / NULLIF(sum(n_clear), 0)              AS mean_lst,
       max(max_lst)                                        AS max_lst,
       sum(n_clear)::integer                               AS n_clear,
       sum(n_land)::integer                                AS n_land
FROM tile_stats
GROUP BY 1, 2;

ALTER TABLE heat_pass_hood_raster ADD PRIMARY KEY (observation_date, neighbourhood_id);

\copy (SELECT * FROM heat_pass_hood_raster ORDER BY observation_date, neighbourhood_id) TO 'data/derived/heat_pass_hood.csv' WITH (FORMAT csv, HEADER)

-- Verify:
--   SELECT count(DISTINCT observation_date) FROM heat_pass_hood_raster;      -- expect 31
--   SELECT count(*) FROM heat_pass_hood_raster;                              -- expect 4,898 (31 x 158)
--   SELECT * FROM heat_pass_hood_raster WHERE neighbourhood_id = 98 AND observation_date = '2023-06-17';
--                                         -- Rosedale-Moore Park: mean_lst 31.68, n_clear 4963, n_land 5181
--                                         -- (the 2026-09-30 demo's 32.94 was on USGS ST, which has gaps)
--   -- the same numbers from numpy (a): python scripts/compare_zonal_stats.py
