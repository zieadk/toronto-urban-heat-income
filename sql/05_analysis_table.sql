-- One row per neighbourhood: the heat target and every predictor.
-- mean_lst_c adds the same city reference back onto the anomaly, so it is not a separate predictor.

\set ON_ERROR_STOP on
BEGIN;

DROP VIEW IF EXISTS analysis_table;

CREATE VIEW analysis_table AS
WITH heat AS (
    SELECT neighbourhood_id, avg(anomaly_c) AS heat_anomaly_c, count(*) AS n_passes
    FROM heat_observation
    GROUP BY neighbourhood_id
),
city_reference AS (
    SELECT avg(ref_lst) AS ref_lst
    FROM (SELECT observation_date, avg(mean_lst - anomaly_c) AS ref_lst
          FROM heat_observation GROUP BY observation_date) p                 -- one value per pass, each pass once
)
SELECT n.neighbourhood_id,
       n.name,
       h.heat_anomaly_c,
       h.heat_anomaly_c + c.ref_lst AS mean_lst_c,
       h.n_passes,
       e.canopy_pct,
       e.impervious_pct,
       e.building_pct,
       e.park_pct,
       e.dist_lake_m,
       e.bldg_volume_m,
       e.bldg_height_m,
       e.tall_pct,
       e.shadow_pct,
       d.low_income_pct,
       d.median_income,
       d.population_density,
       d.population,
       e.industrial_pct,
       e.dist_expressway_m,
       n.geom
FROM neighbourhood n
CROSS JOIN city_reference c
LEFT JOIN heat h USING (neighbourhood_id)
LEFT JOIN environmental_features e USING (neighbourhood_id)
LEFT JOIN demographics d ON d.neighbourhood_id = n.neighbourhood_id AND d.census_year = 2021;

-- Roll back if a neighbourhood is missing its target or a predictor.
DO $$
BEGIN
    IF (SELECT count(*) FROM analysis_table) <> 158
       OR EXISTS (SELECT 1 FROM analysis_table
                  WHERE heat_anomaly_c IS NULL OR canopy_pct IS NULL OR bldg_volume_m IS NULL OR low_income_pct IS NULL OR industrial_pct IS NULL OR dist_expressway_m IS NULL) THEN
        RAISE EXCEPTION 'analysis_table: % rows, % with a NULL target or predictor',
            (SELECT count(*) FROM analysis_table),
            (SELECT count(*) FROM analysis_table
             WHERE heat_anomaly_c IS NULL OR canopy_pct IS NULL OR bldg_volume_m IS NULL OR low_income_pct IS NULL OR industrial_pct IS NULL OR dist_expressway_m IS NULL);
    END IF;
END $$;

COMMIT;

\copy (SELECT neighbourhood_id, name, heat_anomaly_c, mean_lst_c, n_passes, canopy_pct, impervious_pct, building_pct, park_pct, dist_lake_m, bldg_volume_m, bldg_height_m, tall_pct, shadow_pct, low_income_pct, median_income, population_density, population, industrial_pct, dist_expressway_m FROM analysis_table ORDER BY neighbourhood_id) TO 'data/derived/analysis_table.csv' WITH (FORMAT csv, HEADER)

-- Verify:
--   SELECT count(*) FROM analysis_table;                                         -- expect 158 (also enforced above)
--   SELECT min(n_passes), max(n_passes) FROM analysis_table;                      -- expect 16, 31
--   SELECT count(*) FROM analysis_table WHERE n_passes = 31;                      -- expect 102 (the reference set)
--   SELECT round(avg(heat_anomaly_c)::numeric, 3) FROM analysis_table WHERE n_passes = 31;
--                                                                                 -- expect 0.000 (exact by construction)
--   SELECT round(min(heat_anomaly_c)::numeric, 2), round(max(heat_anomaly_c)::numeric, 2) FROM analysis_table;
--                                                                                 -- spread ~9.4 K (docs/landsat_shortlist.md)
