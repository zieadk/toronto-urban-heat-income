-- Per pass and neighbourhood: clear-land LST, and the anomaly against a fixed set of neighbourhoods.
-- The reference is whoever is clear in every pass, so a cloudy side of the city does not move the baseline.

\set ON_ERROR_STOP on
BEGIN;

-- A database created from the current 01 already has these. One created from an older 01 gets them
-- here, so it doesn't need rebuilding; a no-op otherwise.
ALTER TABLE heat_observation ADD COLUMN IF NOT EXISTS anomaly_c  DOUBLE PRECISION;  -- mean_lst - pass reference, degrees C
ALTER TABLE heat_observation ADD COLUMN IF NOT EXISTS clear_frac DOUBLE PRECISION;  -- n_clear / n_land, 0-1
CREATE UNIQUE INDEX IF NOT EXISTS uq_heat_observation_hood_date
    ON heat_observation (neighbourhood_id, observation_date);

CREATE TEMP TABLE staging_heat_pass (
    observation_date  DATE,
    neighbourhood_id  INTEGER,
    mean_lst          DOUBLE PRECISION,
    max_lst           DOUBLE PRECISION,
    n_clear           INTEGER,
    n_land            INTEGER
);

\copy staging_heat_pass FROM 'data/derived/heat_pass_hood.csv' WITH (FORMAT csv, HEADER)

TRUNCATE heat_observation RESTART IDENTITY;

WITH scored AS (
    -- counts only when at least half the neighbourhood's land is clear
    SELECT observation_date, neighbourhood_id, mean_lst, max_lst,
           n_clear::double precision / n_land AS clear_frac
    FROM staging_heat_pass JOIN neighbourhood USING (neighbourhood_id)
    WHERE n_land > 0 AND n_clear >= 0.5 * n_land AND mean_lst IS NOT NULL
),
ref_hoods AS (
    -- present on every pass in the file
    SELECT neighbourhood_id
    FROM scored
    GROUP BY neighbourhood_id
    HAVING count(*) = (SELECT count(DISTINCT observation_date) FROM staging_heat_pass)
),
pass_reference AS (
    SELECT s.observation_date, avg(s.mean_lst) AS ref_lst
    FROM scored s JOIN ref_hoods USING (neighbourhood_id)
    GROUP BY s.observation_date
)
INSERT INTO heat_observation (neighbourhood_id, observation_date, mean_lst, max_lst, anomaly_c, clear_frac)
SELECT s.neighbourhood_id, s.observation_date, s.mean_lst, s.max_lst,
       s.mean_lst - r.ref_lst, s.clear_frac
FROM scored s
JOIN pass_reference r USING (observation_date);

-- Roll back if a staged pass produced no rows.
DO $$
BEGIN
    IF (SELECT count(DISTINCT observation_date) FROM heat_observation)
       IS DISTINCT FROM (SELECT count(DISTINCT observation_date) FROM staging_heat_pass)
       OR NOT EXISTS (SELECT 1 FROM heat_observation) THEN
        RAISE EXCEPTION 'heat_observation has % passes, staging has %',
            (SELECT count(DISTINCT observation_date) FROM heat_observation),
            (SELECT count(DISTINCT observation_date) FROM staging_heat_pass);
    END IF;
END $$;

COMMIT;

-- Verify (for the 31 recommended passes; the first three are only exact with the full CSV):
--   SELECT count(DISTINCT observation_date) FROM heat_observation;             -- expect 31 (also enforced above)
--   SELECT count(*) FROM heat_observation;                                     -- ~ sum of hoods clear per pass, <= 31 * 158
--   SELECT min(n), max(n) FROM (SELECT count(*) n FROM heat_observation GROUP BY neighbourhood_id) t;
--                                                                              -- pass counts, at least 16, at most 31
--   SELECT count(*) FROM heat_observation WHERE anomaly_c IS NULL;             -- expect 0
--   SELECT observation_date, round(avg(anomaly_c)::numeric, 2) FROM heat_observation
--   WHERE neighbourhood_id IN (SELECT neighbourhood_id FROM heat_observation GROUP BY 1 HAVING count(*) = 31)
--   GROUP BY 1 ORDER BY 1;                                                     -- expect 0.00 on every date (the reference set)
--   -- staged rows lost to the neighbourhood join (unknown ids) or a missing reference: expect 0
--   SELECT count(*) FROM staging_heat_pass s
--   WHERE n_land > 0 AND n_clear >= 0.5 * n_land
--     AND NOT EXISTS (SELECT 1 FROM heat_observation h
--                     WHERE h.neighbourhood_id = s.neighbourhood_id AND h.observation_date = s.observation_date);
--   -- Rosedale-Moore Park, 2023-06-17: mean_lst 31.68, anomaly_c -3.12 (the 2026-09-30 demo's 32.94 was
--   -- on USGS ST, which has no value on part of the neighbourhood; the reference set is 102 hoods)
