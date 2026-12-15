"""Afternoon check: do tall downtown neighbourhoods stay cool after Landsat's morning pass?

Scores ECOSTRESS scenes from 13:00-18:00 and compares their neighbourhood anomalies with the Landsat composite.
"""

import csv
import datetime as dt
import json
import math
import os
import subprocess
import sys
import tempfile
import warnings
from collections import defaultdict

import numpy as np
import rasterio
import rasterio.errors
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform_geom

import landsat_shortlist as ls

CMR = "https://cmr.earthdata.nasa.gov/search/granules.json"
COLLECTION = "C2076090826-LPCLOUD"     # ECO_L2T_LSTE V002
TILE = "17TPJ"                          # covers all of Toronto (west edge -79.77)
HTTP = "https://data.lpdaac.earthdatacloud.nasa.gov"
EDT = dt.timedelta(hours=-4)
# ECOSTRESS L2T tiles are on the Sentinel-2 MGRS grid at 70 m: 1568 px from the tile's UL corner.
TILE_TRANSFORM = from_origin(600000, 4900020, 70, 70)
TILE_PX = 1568
LON = -79.38                            # Toronto, for local solar time
TALL_N = 10                             # tall neighbourhoods = top N by tall_pct
CANDIDATES = "data/derived/ecostress_candidates.csv"
HOOD_OUT = "data/derived/ecostress_hood.csv"
TIF_DIR = "data/interim/ecostress"
LANDSAT_PASS = "data/derived/heat_pass_hood.csv"
ANALYSIS = "data/derived/analysis_table.csv"
SHORTLIST = "data/derived/landsat_shortlist.csv"


def solar_time(utc):
    # local solar time at Toronto (equation of time, Spencer 1971)
    g = 2 * math.pi / 365 * (utc.timetuple().tm_yday - 1)
    eot = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                    - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    return utc + dt.timedelta(minutes=4 * LON + eot)


def search():
    # latest build of each granule, 13:00-18:00 EDT, grouped by orbit
    latest = {}
    for yr in ls.YEARS:
        url = (f"{CMR}?collection_concept_id={COLLECTION}&bounding_box={','.join(map(str, ls.TORONTO_BBOX))}"
               f"&temporal={yr}-06-01T00:00:00Z,{yr}-08-31T23:59:59Z&page_size=2000")
        for g in json.loads(ls.fetch(url))["feed"]["entry"]:
            ur = g["title"]   # ECOv002_L2T_LSTE_<orbit>_<scene>_<tile>_<YYYYMMDDTHHMMSS>_<build>_<iter>
            _, _, _, orbit, scene, tile, stamp, build, it = ur.split("_")
            utc = dt.datetime.strptime(stamp, "%Y%m%dT%H%M%S")
            local = utc + EDT
            if tile != TILE or not 13 <= local.hour < 18:
                continue
            key = (orbit, scene)
            if key not in latest or (build, it) > latest[key][0]:
                latest[key] = ((build, it), ur, utc)
    orbits = defaultdict(list)
    for (orbit, _), (_, ur, utc) in sorted(latest.items()):
        orbits[orbit].append((ur, utc))
    return orbits


def browse(ur, layer):
    # public browse JPEG, not georeferenced
    url = f"{HTTP}/lp-prod-public/ECO_L2T_LSTE.002/{ur}/{ur}_{layer}.jpeg"
    with tempfile.NamedTemporaryFile(suffix=".jpeg") as f:
        f.write(ls.fetch(url))
        f.flush()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
            with rasterio.open(f.name) as src:
                a = src.read()
    assert a.shape[1:] == (TILE_PX, TILE_PX), (ur, a.shape)
    return a


def to_grid(a, transform, shape, nodata, dtype="uint8"):
    out = np.full(shape, nodata, dtype=dtype)
    reproject(a, out, src_transform=TILE_TRANSFORM, src_crs=ls.CRS, dst_transform=transform,
              dst_crs=ls.CRS, src_nodata=nodata, dst_nodata=nodata, resampling=Resampling.nearest)
    return out


def air_temps():
    # Toronto City hourly air temperature, keyed by hour in LST
    air = {}
    for yr in ls.YEARS:
        for month in (6, 7, 8):
            for r in ls.eccc_csv(1, yr, month):
                air[r["Date/Time (LST)"]] = ls.num(r["Temp (°C)"])
    return air


def reference_hoods():
    # neighbourhoods clear in every kept Landsat pass
    rows = list(csv.DictReader(open(LANDSAT_PASS)))
    n = len({r["observation_date"] for r in rows})
    count = defaultdict(int)
    for r in rows:
        if r["mean_lst"] and int(r["n_clear"]) >= ls.MIN_HOOD_CLEAR * int(r["n_land"]):
            count[int(r["neighbourhood_id"])] += 1
    return {h for h, c in count.items() if c == n}


def lake_mask(transform, shape):
    with open(ls.LAKE) as f:
        lake = [transform_geom("EPSG:4326", ls.CRS, ft["geometry"]) for ft in json.load(f)["features"]]
    return rasterize(((g, 1) for g in lake), out_shape=shape, transform=transform, fill=0, dtype="uint8") == 1


def candidates():
    transform, shape, hood_raster = ls.build_grid()
    lake = lake_mask(transform, shape)
    land = hood_raster > 0
    n_land = np.bincount(hood_raster[land])
    ids = np.nonzero(n_land)[0]
    refs = reference_hoods()
    air = air_temps()
    landsat = {r["date"]: r["path"] for r in csv.DictReader(open(SHORTLIST)) if r["recommended"] == "True"}
    rows = []
    for orbit, chunks in sorted(search().items(), key=lambda kv: kv[1][0][1]):
        covered = np.zeros(shape, bool)
        cloudy = np.zeros(shape, bool)
        water_hit = []
        for ur, _ in chunks:
            lst = browse(ur, "LST")
            has = to_grid((lst.max(axis=0) > 40).astype("uint8"), transform, shape, 0) == 1    # black = no data
            cld = to_grid((browse(ur, "cloud")[0] > 128).astype("uint8"), transform, shape, 0) == 1  # red = cloud
            new = has & ~covered
            cloudy[new] = cld[new]
            covered |= has
            if not water_hit:   # georeference check: browse water mask vs our lake raster, inside Toronto
                wat = to_grid((browse(ur, "water")[0] > 128).astype("uint8"), transform, shape, 0) == 1
                water_hit = [wat[has & land].mean(), wat[has & lake].mean()]
        clear = land & covered & ~cloudy
        n_clear = np.bincount(hood_raster[clear], minlength=n_land.size)
        ok = {int(h) for h in ids if n_clear[h] >= ls.MIN_HOOD_CLEAR * n_land[h]}
        utc = chunks[0][1]
        local, solar = utc + EDT, solar_time(utc)
        hour_lst = (utc - dt.timedelta(hours=5) + dt.timedelta(minutes=30)).strftime("%Y-%m-%d %H:00")
        date = local.strftime("%Y-%m-%d")
        near = [d for d in landsat if abs((dt.date.fromisoformat(d) - local.date()).days) <= 1]
        rows.append({
            "orbit": orbit, "date": date, "time_edt": local.strftime("%H:%M"),
            "solar_time": solar.strftime("%H:%M"), "chunks": len(chunks),
            "coverage_pct": round(100 * (land & covered).sum() / land.sum(), 1),
            "clear_land_pct": round(100 * clear.sum() / land.sum(), 1),
            "hoods_clear": len(ok), "ref_hoods_clear": len(ok & refs),
            "air_c": air.get(hour_lst), "landsat_pass_within_1d": " ".join(sorted(near)),
            "water_on_toronto_land_pct": round(100 * water_hit[0], 1), "water_on_lake_pct": round(100 * water_hit[1], 1),
            "granules": " ".join(ur for ur, _ in chunks),
        })
        print(*list(rows[-1].values())[:11], sep="\t", flush=True)
    with open(CANDIDATES, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {CANDIDATES} ({len(rows)} orbits)")


def download(ur, layer):
    # one Earthdata GeoTIFF, reused if already downloaded (~/.netrc login)
    path = f"{TIF_DIR}/{ur}_{layer}.tif"
    if not os.path.exists(path):
        os.makedirs(TIF_DIR, exist_ok=True)
        cookies = f"{TIF_DIR}/.urs_cookies"
        subprocess.run(["curl", "-sSfLn", "--retry", "5", "--retry-all-errors", "-c", cookies, "-b", cookies, "-o", path + ".part",
                        f"{HTTP}/lp-prod-protected/ECO_L2T_LSTE.002/{ur}/{ur}_{layer}.tif"], check=True)
        with open(path + ".part", "rb") as f:
            if f.read(2) not in (b"II", b"MM"):
                raise SystemExit(f"{ur}_{layer}.tif is not a GeoTIFF: Earthdata login missing from ~/.netrc?")
        os.rename(path + ".part", path)
    return path


def read_tile(path, transform, shape, nodata, dtype):
    with rasterio.open(path) as src:
        # The browse images in `candidates` assume this transform; check it once against the real file.
        assert src.crs == ls.CRS and src.transform.almost_equals(TILE_TRANSFORM), (path, src.crs, src.transform)
        out = np.full(shape, nodata, dtype=dtype)
        reproject(rasterio.band(src, 1), out, dst_transform=transform, dst_crs=ls.CRS,
                  src_nodata=src.nodata if src.nodata is not None else nodata, dst_nodata=nodata,
                  resampling=Resampling.nearest)
    return out


def dilate(mask, px):
    # True within px grid cells (30 m) of an already-True pixel
    out = mask.copy()
    h, w = mask.shape
    for dy in range(-px, px + 1):
        for dx in range(-px, px + 1):
            if dy * dy + dx * dx <= px * px:
                out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] |= \
                    mask[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
    return out


def hood_means(lst, ok, hood_raster):
    # mean LST where at least half the neighbourhood's land is valid
    land = hood_raster > 0
    n = hood_raster.max() + 1
    n_land = np.bincount(hood_raster[land], minlength=n)
    n_ok = np.bincount(hood_raster[ok & land], minlength=n)
    s = np.bincount(hood_raster[ok & land], weights=lst[ok & land], minlength=n)
    return {int(h): s[h] / n_ok[h] for h in np.nonzero(n_land)[0] if n_ok[h] >= ls.MIN_HOOD_CLEAR * n_land[h]}


def anomalies(means, refs):
    ref = [means[h] for h in refs if h in means]
    base = sum(ref) / len(ref)
    return {h: v - base for h, v in means.items()}, len(ref)


def ranks(values, hoods):
    # 1 = hottest
    order = sorted(hoods, key=lambda h: -values[h])
    return {h: i + 1 for i, h in enumerate(order)}


def pearson(a, b, hoods):
    x = np.array([a[h] for h in hoods]); y = np.array([b[h] for h in hoods])
    return float(np.corrcoef(x, y)[0, 1])


def spearman(a, b, hoods):
    ra, rb = ranks(a, hoods), ranks(b, hoods)
    return pearson(ra, rb, hoods)


def landsat_pass(date, hood_raster):
    # our LST in °C and the clear-land mask for one kept pass
    import landsat_zonal as lz
    with rasterio.open(f"{lz.TIF_DIR}/lst_qa_{date}.tif") as src:
        st, qa = src.read(1), src.read(2)
    return st * lz.LST_SCALE + lz.LST_OFFSET, ((qa & lz.CLEAR) == 0) & (st > 0)


# Solar-time bins (Toronto solar noon is ~13:20 EDT; Landsat passes at ~10:40 solar).
BINS = (("noon, solar < 12:30", "00:00", "12:30"), ("early afternoon, solar 12:30-14:00", "12:30", "14:00"),
        ("late afternoon, solar >= 14:00", "14:00", "24:00"))
MASKS = ("all land", "inland")
MAX_COLD_PCT = 10   # scenes with more cold (cloudy) land than this stay in the per-scene table, out of the bins


def landsat_composite(dates, hood_raster, inland, refs):
    # mean of each neighbourhood's per-pass anomalies, same idea as the SQL composite
    comp, per_pass = {}, {}
    for mask in MASKS:
        sums, counts = defaultdict(float), defaultdict(int)
        for d in dates:
            lst, ok = landsat_pass(d, hood_raster)
            an = anomalies(hood_means(lst, ok & (inland if mask == "inland" else True), hood_raster), refs)[0]
            per_pass[(mask, d)] = an
            for h, v in an.items():
                sums[h] += v
                counts[h] += 1
        comp[mask] = {h: sums[h] / counts[h] for h in sums}
    return comp, per_pass


def group_mean(scenes):
    # mean anomaly, keeping neighbourhoods valid in at least half the scenes
    vals = defaultdict(list)
    for an in scenes:
        for h, v in an.items():
            vals[h].append(v)
    return {h: sum(v) / len(v) for h, v in vals.items() if len(v) >= len(scenes) / 2}


def compare(*orbits):
    transform, shape, hood_raster = ls.build_grid()
    land = hood_raster > 0
    inland = land & ~dilate(lake_mask(transform, shape), 4)   # 120 m back from the lake
    refs = reference_hoods()
    table = {int(r["neighbourhood_id"]): r for r in csv.DictReader(open(ANALYSIS))}
    tall = sorted(table, key=lambda h: -float(table[h]["tall_pct"] or 0))[:TALL_N]
    cand = {r["orbit"]: r for r in csv.DictReader(open(CANDIDATES))}
    dates = sorted({r["observation_date"] for r in csv.DictReader(open(LANDSAT_PASS))})
    comp, per_pass = landsat_composite(dates, hood_raster, inland, refs)
    official = {h: float(r["heat_anomaly_c"]) for h, r in table.items() if r["heat_anomaly_c"]}
    common = [h for h in comp["all land"] if h in official]
    print(f"check: numpy Landsat composite vs heat_anomaly_c r={pearson(comp['all land'], official, common):.4f} "
          f"(n={len(common)})")

    out_rows, scenes = [], []
    for orbit in orbits:
        c = cand[orbit]
        lst = np.full(shape, np.nan, dtype="float32")
        cloud = np.ones(shape, dtype="uint8")
        water = np.ones(shape, dtype="uint8")
        for ur in c["granules"].split():
            l = read_tile(download(ur, "LST"), transform, shape, np.nan, "float32")
            new = np.isnan(lst) & ~np.isnan(l)
            lst[new] = l[new]
            cloud[new] = read_tile(download(ur, "cloud"), transform, shape, 255, "uint8")[new]
            water[new] = read_tile(download(ur, "water"), transform, shape, 255, "uint8")[new]
        # The V2 cloud mask flags no cloud over Toronto land in any of these scenes, even under obvious
        # cumulus (2026-06-12), so also drop land colder than the air at the pass, plus 60 m around it.
        # Clear daytime summer land is warmer than the air (Landsat passes: +7 to +15 °C city mean).
        cold = dilate(land & (lst - 273.15 < float(c["air_c"])), 2)
        clear = ~np.isnan(lst) & (cloud == 0) & (water == 0) & ~cold
        sc = {"orbit": orbit, "date": c["date"], "time_edt": c["time_edt"], "solar": c["solar_time"]}
        for mask in MASKS:
            means = hood_means(lst - 273.15, clear & (inland if mask == "inland" else True), hood_raster)
            an, n_ref = anomalies(means, refs)
            sc[mask] = an
            if mask == "all land":
                ref_lst = sum(means[h] for h in refs if h in means) / n_ref
                sc["lst_minus_air"] = ref_lst - float(c["air_c"]) if c["air_c"] else None
                sc["n_ref"], sc["n_hoods"] = n_ref, len(means)
                sc["cold_pct"] = 100 * (cold & land).sum() / land.sum()
            for h, v in an.items():
                out_rows.append({"orbit": orbit, "date": c["date"], "time_edt": c["time_edt"],
                                 "solar_time": c["solar_time"], "mask": mask, "neighbourhood_id": h,
                                 "anomaly_c": round(v, 3), "n_ref": n_ref})
        sc["pairs"] = c["landsat_pass_within_1d"].split()
        scenes.append(sc)

    with open(HOOD_OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=out_rows[0].keys())
        w.writeheader()
        w.writerows(out_rows)

    def stats(an, ref):
        both = [h for h in an if h in ref]
        rk = ranks(an, both)
        return (len(both), pearson(an, ref, both), spearman(an, ref, both),
                np.median([rk[h] for h in tall if h in rk]), np.mean([an[h] for h in tall if h in an]))

    for mask in MASKS:
        ref = comp[mask]
        print(f"\n== {mask} ==  per scene vs Landsat 31-pass composite (rank 1 = hottest)")
        print("date | EDT | solar | hoods | cold land % | ref LST - air | n | r | rho | median tall rank | tall mean anomaly | vs Landsat pass within 1 day")
        print(f"Landsat composite | ~12:00 | ~10:40 | | | {len(ref)} | 1 | 1 | "
              f"{stats(ref, ref)[3]:.0f} | {stats(ref, ref)[4]:+.2f} |")
        for sc in sorted(scenes, key=lambda s: s["solar"]):
            n, r, rho, mrank, tmean = stats(sc[mask], ref)
            pair = "; ".join(f"{d}: r={stats(sc[mask], per_pass[(mask, d)])[1]:.2f}, Landsat tall rank "
                             f"{stats(per_pass[(mask, d)], sc[mask])[3]:.0f} vs {stats(sc[mask], per_pass[(mask, d)])[3]:.0f}"
                             for d in sc["pairs"])
            air = f"{sc['lst_minus_air']:+.1f}" if sc["lst_minus_air"] is not None else "-"
            print(f"{sc['date']} | {sc['time_edt']} | {sc['solar']} | {sc['n_hoods']} | {sc['cold_pct']:.1f} | {air} | {n} | {r:.2f} | "
                  f"{rho:.2f} | {mrank:.0f} | {tmean:+.2f} | {pair}")
        # Noise floor: how much one Landsat pass on its own moves the tall neighbourhoods' median rank.
        single = [stats(per_pass[(mask, d)], ref)[3] for d in dates]
        print(f"single Landsat passes, median tall rank: min {min(single):.0f}, max {max(single):.0f}, "
              f"SD {np.std(single):.0f} (31 passes)")
        groups = {"Landsat composite": ref}
        for name, lo, hi in BINS:
            members = [s[mask] for s in scenes if lo <= s["solar"] < hi and s["cold_pct"] <= MAX_COLD_PCT]
            if members:
                groups[f"ECOSTRESS {name} ({len(members)} scenes)"] = group_mean(members)
        print(f"\nTall neighbourhoods (top {TALL_N} by tall_pct): rank, 1 = hottest, among neighbourhoods valid in that column")
        for i, g in enumerate(groups):
            n, r, rho, _, _ = stats(groups[g], ref)
            print(f"  [{i}] {g}: n={len(groups[g])}, r vs Landsat composite={r:.2f}, rho={rho:.2f}")
        rk = [ranks(g, list(g)) for g in groups.values()]
        print("neighbourhood | tall_pct | " + " | ".join(f"[{i}]" for i in range(len(groups))))
        for h in tall:
            print(f"{table[h]['name']} | {float(table[h]['tall_pct']):.1f} | " + " | ".join(str(r.get(h, "-")) for r in rk))
    print(f"\nwrote {HOOD_OUT}")


if __name__ == "__main__":
    {"candidates": candidates, "compare": compare}[sys.argv[1]](*sys.argv[2:])
