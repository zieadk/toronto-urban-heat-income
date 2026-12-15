-- Load parks and building footprints. A few source polygons are invalid, so repair them first.

TRUNCATE park, building RESTART IDENTITY;

-- ST_MakeValid can return a collection; keep the polygon parts.
-- Parks only. The Green Spaces layer also holds other open space.
INSERT INTO park (name, geom)
SELECT area_name, ST_Multi(ST_CollectionExtract(ST_MakeValid(geom), 3))
FROM staging_green_spaces
WHERE area_class = 'Park';

INSERT INTO building (geom)
SELECT ST_Multi(ST_CollectionExtract(ST_MakeValid(geom), 3))
FROM staging_buildings;

DROP TABLE staging_green_spaces, staging_buildings;

-- Verify:
--   SELECT count(*) FROM park;                                     -- expect 1628
--   SELECT count(*) FROM building;                                 -- expect 557694
--   SELECT count(*) FROM building WHERE NOT ST_IsValid(geom);      -- expect 0
