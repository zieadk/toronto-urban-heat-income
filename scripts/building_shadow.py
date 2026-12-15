"""Shadowed fraction of each neighbourhood at each kept Landsat overpass.

A cell is in shadow when a taller cell toward the sun rises above the sun ray. Writes one row per pass and neighbourhood.
"""

import csv
import math
import sys

import numpy as np
import rasterio

import landsat_shortlist as ls
from building_height import H3

OUT = "data/derived/building_shadow_pass_hood.csv"
CHECK_TIF = "data/interim/buildings/shadow_3m_{}.tif"
CELL = 3.0
K = 10


def sun_angles():
    # date -> (azimuth, elevation, scene id). Path 18 uses row 030, which covers most of Toronto.
    kept = {(r["date"], r["path"]) for r in csv.DictReader(open(ls.OUT)) if r["recommended"] == "True"}
    out = {}
    for f in ls.stac_search("https://landsatlook.usgs.gov/stac-server/search", "landsat-c2l2-st"):
        p = f["properties"]
        if p["platform"] not in ("LANDSAT_8", "LANDSAT_9"):
            continue
        _, pathrow, date = ls.scene_key(f["id"])
        key = (f"{date[:4]}-{date[4:6]}-{date[6:]}", pathrow[:3])
        if key in kept and (key[0] not in out or pathrow[3:] == "030"):
            out[key[0]] = (p["view:sun_azimuth"], p["view:sun_elevation"], f["id"])
    assert len(out) == len(kept), (len(out), len(kept))
    return out


def shadow(h, azimuth, elevation):
    # fraction of each cell in shadow (0-1). A short shadow can cover only part of a cell.
    sin_a, cos_a = math.sin(math.radians(azimuth)), math.cos(math.radians(azimuth))
    tan_e = math.tan(math.radians(elevation))
    step = CELL / max(abs(sin_a), abs(cos_a))          # metres per step: one cell along the main axis
    rows, cols = h.shape
    flat = h.ravel()
    src = np.flatnonzero(flat > 0)
    src_h = flat[src]
    out = np.zeros(h.size, dtype=np.float32)
    k = 0
    while src.size:
        k += 1
        keep = src_h > (k - 1) * step * tan_e          # can still reach into step k
        src, src_h = src[keep], src_h[keep]
        # the source is k steps toward the sun from the target: target = source - offset
        dr = -round(-k * step * cos_a / CELL)          # toward the sun a row offset is -cos (rows run south)
        dc = -round(k * step * sin_a / CELL)
        r, c = np.divmod(src, cols)
        r, c = r + dr, c + dc
        ok = (r >= 0) & (r < rows) & (c >= 0) & (c < cols)
        tgt = r[ok] * cols + c[ok]
        cover = np.clip((src_h[ok] - flat[tgt]) / tan_e / step - (k - 1), 0, 1).astype(np.float32)
        hit = cover > 0
        np.maximum.at(out, tgt[hit], cover[hit])
    return out.reshape(h.shape)


def main():
    check = sys.argv[sys.argv.index("--check") + 1] if "--check" in sys.argv else None
    transform, shape, hood = ls.build_grid()
    with rasterio.open(H3) as src:
        h = src.read(1)
        profile = src.profile
    assert h.shape == (K * shape[0], K * shape[1])
    land = hood > 0
    ids = hood[land]
    n = hood.max() + 1
    n_land = np.bincount(ids, minlength=n)
    suns = sun_angles()
    dates = [check] if check else sorted(suns)
    rows = []
    for date in dates:
        az, el, scene = suns[date]
        s = shadow(h, az, el)
        if check:
            profile.update(dtype="float32", nodata=None)
            with rasterio.open(CHECK_TIF.format(date), "w", **profile) as dst:
                dst.write(s, 1)
        frac = s.reshape(shape[0], K, shape[1], K).mean(axis=(1, 3))
        hood_frac = np.bincount(ids, weights=frac[land], minlength=n) / np.maximum(n_land, 1)
        rows += [[date, i, round(hood_frac[i], 5), round(az, 3), round(el, 3), scene]
                 for i in np.nonzero(n_land)[0].tolist()]
        print(date, f"az {az:.1f} el {el:.1f}", f"city shadow {100 * frac[land].mean():.2f}%", flush=True)
    if check:
        return
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["observation_date", "neighbourhood_id", "shadow_frac", "sun_azimuth", "sun_elevation", "scene"])
        w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {OUT}")


if __name__ == "__main__":
    main()
