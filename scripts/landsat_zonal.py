"""Cut each kept Landsat pass to the 30 m Toronto grid and summarise clear-land LST by neighbourhood.

Writes one raster per pass and a numpy zonal table. The PostGIS version of that table is what the database loads.
"""

import csv
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import rasterio

import landsat_lst as ll
import landsat_shortlist as ls

TIF_DIR = "data/interim/landsat"
OUT = "data/derived/heat_pass_hood_numpy.csv"
LST_SCALE, LST_OFFSET = ll.ST_SCALE, ll.ST_OFFSET - 273.15    # DN -> degrees C
CLEAR = 0b11111                                      # QA_PIXEL bits 0-4 (fill, dilated cloud, cirrus, cloud, shadow) all off; the LST must also exist


def kept_passes():
    with open(ls.OUT) as f:
        return [(r["date"].replace("-", ""), r["path"]) for r in csv.DictReader(f) if r["recommended"] == "True"]


def write_tif(path, st, qa, transform):
    with rasterio.open(path, "w", driver="GTiff", count=2, dtype="uint16", crs=ls.CRS, transform=transform,
                       height=st.shape[0], width=st.shape[1], compress="deflate") as dst:
        dst.write(st, 1)
        dst.write(qa, 2)
        dst.set_band_description(1, "ST (DN)")
        dst.set_band_description(2, "QA_PIXEL")


def zonal(tif, hood_raster):
    # n_land, n_clear, and mean / max LST on clear land
    with rasterio.open(tif) as src:
        st, qa = src.read(1), src.read(2)
    land = hood_raster > 0
    ok = land & ((qa & CLEAR) == 0) & (st > 0)
    lst = st[ok] * LST_SCALE + LST_OFFSET
    n = hood_raster.max() + 1
    ids = hood_raster[ok]
    n_land, n_clear = np.bincount(hood_raster[land], minlength=n), np.bincount(ids, minlength=n)
    mean = np.bincount(ids, weights=lst, minlength=n) / np.maximum(n_clear, 1)
    mx = np.full(n, -np.inf)
    np.maximum.at(mx, ids, lst)
    return [(h, mean[h] if n_clear[h] else None, mx[h] if n_clear[h] else None, int(n_clear[h]), int(n_land[h]))
            for h in np.nonzero(n_land)[0].tolist()]


def main():
    keep = kept_passes()
    passes, token = ls.collect_passes()
    transform, shape, hood_raster = ls.build_grid()
    os.makedirs(TIF_DIR, exist_ok=True)

    def fetch_tif(key):
        date, _ = key
        tif = f"{TIF_DIR}/lst_qa_{date[:4]}-{date[4:6]}-{date[6:]}.tif"
        if not os.path.exists(tif):
            scenes = passes[key]
            if not all(len(s["assets"]) == len(ll.ASSETS) for s in scenes):
                raise SystemExit(f"{key}: not on Planetary Computer, cannot cut")
            qa, st = ll.pass_lst(scenes, token, transform, shape, ls.fetch)
            write_tif(tif + ".part", st, qa, transform)
            os.replace(tif + ".part", tif)
        return tif

    with ThreadPoolExecutor(max_workers=8) as ex:
        tifs = list(ex.map(fetch_tif, keep))

    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["observation_date", "neighbourhood_id", "mean_lst", "max_lst", "n_clear", "n_land"])
        for (date, _), tif in zip(keep, tifs):
            for row in zonal(tif, hood_raster):
                w.writerow([f"{date[:4]}-{date[4:6]}-{date[6:]}", *row])
    print(f"Cut {len(tifs)} passes to {TIF_DIR}/, wrote {OUT}")


if __name__ == "__main__":
    main()
