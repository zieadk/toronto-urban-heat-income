"""Check our LST against USGS ST on clear pixels where USGS has a value.

Reports bias and RMSE overall, by NDVI, and by how much of the neighbourhood is paved.
"""

import csv
import subprocess

import numpy as np

import landsat_lst as ll
import landsat_shortlist as ls

OUT = "data/derived/lst_validation.csv"
# pass (date, path), spread over both satellites, both paths, four years and a heat-flagged day
PASSES = [("20230617", "018"), ("20230704", "017"), ("20240729", "018"), ("20250809", "018"),
          ("20260601", "018"), ("20260720", "017")]
NDVI_BINS = [-1, 0.1, 0.2, 0.3, 0.5, 1.01]


def impervious_by_hood():
    out = subprocess.check_output(["psql", "-d", ls.DB, "-Atc",
                                   "SELECT neighbourhood_id, impervious_pct FROM environmental_features"])
    return {int(i): float(v) for i, v in (l.split("|") for l in out.decode().split())}


def stats(d):
    return len(d), float(d.mean()), float(np.sqrt((d ** 2).mean()))


def main():
    passes, token = ls.collect_passes()
    transform, shape, hood = ls.build_grid()
    imp = impervious_by_hood()
    lut = np.full(hood.max() + 1, np.nan)
    for h, v in imp.items():
        lut[h] = v
    hood_imp = lut[hood]
    cuts = np.nanpercentile(hood_imp[hood > 0], [25, 50, 75])
    rows = []
    for key in PASSES:
        for sc in passes[key]:
            b = ll.scene_layers(sc, token, transform, shape, ls.fetch)
            land = (hood > 0) & ((b["qa"] & ls.CLOUDY) == 0) & ((b["qa"] & ls.FILL) == 0)
            ok = land & np.isfinite(b["st"])
            water = (b["qa"] & 0b10000000) > 0
            ndvi, e_lin = ll.ndvi_emissivity(b["red"], b["nir"], water)
            _, e_sq = ll.ndvi_emissivity(b["red"], b["nir"], water, squared=True)
            # usgs_emis should reproduce ST; the ndvi variants are ours (squared cover is a sensitivity check)
            variants = {"usgs_emis": b["emis"], "ndvi_emis": e_lin, "ndvi_emis_sq": e_sq}
            for name, e in variants.items():
                t = ll.invert(b["trad"], b["urad"], b["drad"], b["tau"], e, *b["k"])
                v = ok & np.isfinite(t) & np.isfinite(ndvi)
                diff = (t - b["st"])[v]
                n, bias, rmse = stats(diff)
                rows.append([key[0], sc["id"][:25], name, "all", "", n, round(bias, 3), round(rmse, 3),
                             round(float(np.abs(diff).max()), 3)])
                for lo, hi in zip(NDVI_BINS[:-1], NDVI_BINS[1:]):
                    m = v & (ndvi >= lo) & (ndvi < hi)
                    if m.sum():
                        n, bias, rmse = stats((t - b["st"])[m])
                        rows.append([key[0], sc["id"][:25], name, "ndvi", f"{lo}..{hi}", n, round(bias, 3), round(rmse, 3), ""])
                q = np.digitize(hood_imp, cuts)
                for i in range(4):
                    m = v & (q == i)
                    if m.sum():
                        n, bias, rmse = stats((t - b["st"])[m])
                        rows.append([key[0], sc["id"][:25], name, "impervious_quartile", f"Q{i + 1}", n, round(bias, 3), round(rmse, 3), ""])
            print(key, sc["id"], "done", flush=True)
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["pass_date", "scene", "variant", "bin_type", "bin", "n_pixels", "bias_K", "rmse_K", "max_abs_K"])
        w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {OUT}")


if __name__ == "__main__":
    main()
