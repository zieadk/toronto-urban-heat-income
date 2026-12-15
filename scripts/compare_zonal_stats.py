"""Check that the numpy and PostGIS neighbourhood LST summaries agree.
"""

import csv

A, B = "data/derived/heat_pass_hood_numpy.csv", "data/derived/heat_pass_hood.csv"


def load(path):
    with open(path) as f:
        return {(r["observation_date"], r["neighbourhood_id"]): r for r in csv.DictReader(f)}


a, b = load(A), load(B)
print(f"rows: numpy {len(a)}, PostGIS raster {len(b)}, only in numpy {len(a.keys() - b.keys())}, "
      f"only in raster {len(b.keys() - a.keys())}")
common = sorted(a.keys() & b.keys())
for col in ("n_land", "n_clear"):
    diff = [k for k in common if a[k][col] != b[k][col]]
    print(f"{col}: {len(diff)} of {len(common)} rows differ"
          + (f", e.g. {diff[0]} numpy {a[diff[0]][col]} vs raster {b[diff[0]][col]}" if diff else ""))
for col in ("mean_lst", "max_lst"):
    d = [(abs(float(a[k][col]) - float(b[k][col])), k) for k in common if a[k][col] and b[k][col]]
    blank = sum(1 for k in common if bool(a[k][col]) != bool(b[k][col]))
    print(f"{col}: max abs diff {max(d)[0]:.2e} C at {max(d)[1]}, blank in only one file: {blank}")
