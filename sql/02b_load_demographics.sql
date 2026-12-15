-- Load 2021 Census population, household income, and low-income share.
-- Population density is filled later, on mapped land rather than the polygon (which includes lake).

CREATE TEMP TABLE staging_demographics (
    neighbourhood_id  INTEGER,
    census_year       INTEGER,
    population        INTEGER,
    low_income_pct    DOUBLE PRECISION,
    median_income     DOUBLE PRECISION
);

\copy staging_demographics FROM 'data/interim/demographics_2021.csv' WITH (FORMAT csv, HEADER true)

-- household median income, not the per-person figure
INSERT INTO demographics (neighbourhood_id, census_year, population, low_income_pct, median_income)
SELECT
    s.neighbourhood_id,
    s.census_year,
    s.population,
    s.low_income_pct,
    s.median_income
FROM staging_demographics s
JOIN neighbourhood n USING (neighbourhood_id)
ON CONFLICT (neighbourhood_id, census_year) DO UPDATE SET
    population = EXCLUDED.population,
    low_income_pct = EXCLUDED.low_income_pct,
    median_income = EXCLUDED.median_income;

DROP TABLE staging_demographics;

-- Check: SELECT count(*) FROM demographics WHERE census_year = 2021;  -- 158
