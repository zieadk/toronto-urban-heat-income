"""Building height and volume per neighbourhood, from the City's 3D massing, on the Landsat grid.

Burns roof height at 3 m, tallest polygon last so stacked tiers are not double-counted, then averages each 10x10 block up to 30 m.
"""

import csv
import os
import subprocess

import numpy as np
import rasterio

import landsat_shortlist as ls

DIR = "data/interim/buildings"
H3 = f"{DIR}/height_3m.tif"
OUT30 = f"{DIR}/buildings_30m.tif"
OUT = "data/derived/building_height_hood.csv"
TALL_M = 30
K = 10  # 3 m cells per 30 m pixel side


def rasterize_heights(transform, shape):
    x0, y1 = transform.c, transform.f
    h, w = shape
    sql = ("SELECT ST_Transform(ST_CollectionExtract(ST_MakeValid(geom), 3), 32617) AS geom, avg_height "
           "FROM staging_massing WHERE avg_height > 0 ORDER BY avg_height")  # short first, so the tallest tier wins
    subprocess.run(["gdal_rasterize", "-q", "-sql", sql, "-a", "avg_height", "-a_srs", ls.CRS,
                    "-te", str(x0), str(y1 - 30 * h), str(x0 + 30 * w), str(y1), "-tr", "3", "3",
                    "-ot", "Float32", "-init", "0", "-co", "COMPRESS=DEFLATE", "-co", "TILED=YES",
                    f"PG:dbname={ls.DB}", H3], check=True)


def main():
    transform, shape, hood = ls.build_grid()
    os.makedirs(DIR, exist_ok=True)
    rasterize_heights(transform, shape)
    with rasterio.open(H3) as src:
        z = src.read(1)
    h, w = shape
    assert z.shape == (K * h, K * w), (z.shape, shape)
    blocks = z.reshape(h, K, w, K)
    volume = blocks.mean(axis=(1, 3))                            # m3 per m2; 0 where nothing is built
    footprint = (blocks > 0).mean(axis=(1, 3))
    tall = (blocks >= TALL_M).mean(axis=(1, 3))                  # share under parts 30 m or taller
    del blocks, z

    profile = dict(driver="GTiff", count=3, dtype="float32", crs=ls.CRS, transform=transform,
                   height=h, width=w, compress="deflate")
    with rasterio.open(OUT30, "w", **profile) as dst:
        for i, (band, name) in enumerate([(volume, "volume_m3_per_m2"), (footprint, "footprint_frac"),
                                          (tall, f"ge{TALL_M}m_frac")], 1):
            dst.write(band.astype("float32"), i)
            dst.set_band_description(i, name)

    land = hood > 0
    ids = hood[land]
    n = hood.max() + 1
    n_land = np.bincount(ids, minlength=n)
    vol_sum = np.bincount(ids, weights=volume[land], minlength=n)
    foot_sum = np.bincount(ids, weights=footprint[land], minlength=n)
    tall_sum = np.bincount(ids, weights=tall[land], minlength=n)
    with open(OUT, "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["neighbourhood_id", "bldg_volume_m", "bldg_height_m", "tall_pct", "bldg_footprint_pct", "n_land"])
        for i in np.nonzero(n_land)[0].tolist():
            out.writerow([i, round(vol_sum[i] / n_land[i], 4),
                          round(vol_sum[i] / foot_sum[i], 3) if foot_sum[i] else "",   # sum of heights / built cells
                          round(100 * tall_sum[i] / n_land[i], 4),
                          round(100 * foot_sum[i] / n_land[i], 4), int(n_land[i])])
    print(f"Wrote {OUT} ({int((n_land > 0).sum())} neighbourhoods) and {OUT30}")


if __name__ == "__main__":
    main()
