"""Check whether our emissivity makes tall-building pixels look too cool.

Bins clear land by built volume and compares our LST with USGS, including a lower-emissivity test.
"""

import csv

import numpy as np
import rasterio

import landsat_lst as ll
import landsat_shortlist as ls
from building_height import OUT30
from validate_own_lst import PASSES

OUT = "data/derived/lst_validation_height.csv"
VOLUME_BINS = [0, 1, 3, 10, 30, np.inf]   # m3 per m2 of the 30 m pixel (= mean roof height over it)


def main():
    passes, token = ls.collect_passes()
    transform, shape, hood = ls.build_grid()
    with rasterio.open(OUT30) as src:
        assert src.transform == transform and src.shape == shape
        volume = src.read(1)
    rows = []
    for key in PASSES:
        for sc in passes[key]:
            b = ll.scene_layers(sc, token, transform, shape, ls.fetch)
            clear = (hood > 0) & ((b["qa"] & ls.CLOUDY) == 0) & ((b["qa"] & ls.FILL) == 0)
            water = (b["qa"] & 0b10000000) > 0
            _, e = ll.ndvi_emissivity(b["red"], b["nir"], water)
            t = ll.invert(b["trad"], b["urad"], b["drad"], b["tau"], e, *b["k"])
            t2 = ll.invert(b["trad"], b["urad"], b["drad"], b["tau"], e - 0.02, *b["k"])  # if emissivity were lower
            t4 = ll.invert(b["trad"], b["urad"], b["drad"], b["tau"], e - 0.04, *b["k"])
            own = clear & np.isfinite(t)
            usgs = own & np.isfinite(b["st"]) & np.isfinite(b["emis"])
            for lo, hi in zip(VOLUME_BINS[:-1], VOLUME_BINS[1:]):
                inbin = (volume >= lo) & (volume < hi)
                m, u = own & inbin, usgs & inbin
                if not m.sum():
                    continue
                mean = lambda a, k: round(float(a[k].mean()), 4) if k.sum() else ""
                rows.append([key[0], sc["id"][:25], f"{lo}..{hi}", int(m.sum()), int(u.sum()),
                             round(u.sum() / m.sum(), 4), mean(b["emis"] - e, u), mean(t - b["st"], u),
                             mean(t2 - t, m), mean(t4 - t, m)])
            print(key, sc["id"], "done", flush=True)
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["pass_date", "scene", "volume_bin", "n_clear", "n_usgs", "usgs_coverage",
                    "emis_usgs_minus_ndvi", "own_minus_usgs_K", "dT_emis_minus_0.02_K", "dT_emis_minus_0.04_K"])
        w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {OUT}")


if __name__ == "__main__":
    main()
