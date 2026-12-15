"""Score every summer 2023-2026 Landsat pass over Toronto and flag the clear ones to keep.

A pass is one satellite on one day. It is kept when most neighbourhoods are clear and city LST sits well above the air temperature.
"""

import csv
import datetime as dt
import io
import http.client
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import transform_geom

from landsat_lst import ASSETS, CRS, GDAL_ENV, ST_OFFSET, ST_SCALE, pass_lst, read_band

YEARS = (2023, 2024, 2025, 2026)
TORONTO_BBOX = [-79.64, 43.58, -79.11, 43.86]
LAKE = "data/raw/ontario-hydro-network/lake-ontario-4326.geojson"
OUT = "data/derived/landsat_shortlist.csv"
OUT_HOODS = "data/derived/landsat_hood_clear.csv"
DB = os.environ.get("PGDATABASE", "ggr381_project")
STATION_ID = 31688          # Toronto City
MIN_HOOD_CLEAR = 0.5        # a neighbourhood "counts" in a pass if >= 50% of its land is clear
MIN_HOODS = 140             # recommended pass: >= 140 of 158 neighbourhoods clear (docs/landsat_shortlist.md)
MIN_LST_MINUS_AIR = 5       # below this, cloud/haze the QA mask missed is likely
MIN_HOODS_LST = 100         # passes with fewer clear neighbourhoods than this get no city mean LST

# QA_PIXEL bits (Landsat Collection 2): 0 fill, 1 dilated cloud, 2 cirrus, 3 cloud, 4 shadow.
FILL = 1
CLOUDY = 0b11110


def fetch(req, tries=4):
    # retry timeouts, dropped connections, and server errors
    for i in range(tries):
        try:
            return urllib.request.urlopen(req, timeout=60).read()
        except urllib.error.HTTPError as e:
            if e.code < 500 or i == tries - 1:
                raise
        except (OSError, http.client.HTTPException):
            if i == tries - 1:
                raise
        time.sleep(2 ** i)


def post_json(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.loads(fetch(req))


def stac_search(url, collection):
    feats = []
    for yr in YEARS:
        d = post_json(url, {"collections": [collection], "bbox": TORONTO_BBOX, "limit": 500,
                            "datetime": f"{yr}-06-01T00:00:00Z/{yr}-08-31T23:59:59Z"})
        if d.get("numberMatched") not in (None, len(d["features"])):
            raise SystemExit(f"{collection} {yr}: paging not handled ({d['numberMatched']} matched)")
        feats += d["features"]
    return feats


def scene_key(scene_id):
    # USGS: LC08_L2SP_018030_20260804_20260812_02_T1_ST   PC: LC08_L2SP_018030_20260804_02_T1
    s = scene_id.split("_")
    return s[0], s[2], s[3]


def build_grid():
    # 30 m grid, neighbourhood ids, and land (neighbourhood minus the lake)
    sql = ("SELECT json_agg(json_build_object('id', neighbourhood_id, "
           "'geom', ST_AsGeoJSON(ST_Transform(geom, 32617))::json)) FROM neighbourhood")
    if not shutil.which("psql"):
        raise SystemExit("psql not found on PATH (install PostgreSQL client tools)")
    hoods = json.loads(subprocess.check_output(["psql", "-d", DB, "-Atc", sql]))
    xs, ys = [], []
    for h in hoods:
        for poly in h["geom"]["coordinates"]:
            for x, y in poly[0]:
                xs.append(x); ys.append(y)
    # Landsat UTM pixel edges sit at 15 m offsets from multiples of 30 m.
    x0 = np.floor((min(xs) - 15) / 30) * 30 + 15
    y1 = np.ceil((max(ys) - 15) / 30) * 30 + 15
    width = int(np.ceil((max(xs) - x0) / 30))
    height = int(np.ceil((y1 - min(ys)) / 30))
    transform = from_origin(x0, y1, 30, 30)

    hood_raster = rasterize(((h["geom"], h["id"]) for h in hoods), out_shape=(height, width),
                            transform=transform, fill=0, dtype="int32")
    with open(LAKE) as f:
        lake = [transform_geom("EPSG:4326", CRS, ft["geometry"]) for ft in json.load(f)["features"]]
    lake_raster = rasterize(((g, 1) for g in lake), out_shape=(height, width),
                            transform=transform, fill=0, dtype="uint8")
    # Land = inside a neighbourhood and not Lake Ontario (lake inside hood boundaries is up to
    # 48% of hood 166 and would otherwise count as "clear land" or "cloudy land").
    hood_raster[lake_raster == 1] = 0
    return transform, (height, width), hood_raster


def score_pass(scenes, token, transform, shape, hood_raster):
    # mosaic the pass (first valid pixel wins) and score clear land over Toronto
    land = hood_raster > 0
    qa = np.full(shape, FILL, dtype="uint16")
    for sc in scenes:
        q = read_band(sc["assets"]["qa_pixel"] + "?" + token, transform, shape, FILL)
        take = (qa & FILL).astype(bool) & ~(q & FILL).astype(bool)
        qa[take] = q[take]
    covered = land & ((qa & FILL) == 0)
    clear = covered & ((qa & CLOUDY) == 0)

    n_land = np.bincount(hood_raster[land], minlength=hood_raster.max() + 1)
    n_clear = np.bincount(hood_raster[clear], minlength=hood_raster.max() + 1)
    ids = np.nonzero(n_land)[0]
    frac = n_clear[ids] / n_land[ids]
    hoods_ok = int((frac >= MIN_HOOD_CLEAR).sum())

    result = {
        "coverage_pct": round(100 * covered.sum() / land.sum(), 1),
        "clear_land_pct": round(100 * clear.sum() / land.sum(), 1),
        "hoods_clear_ge50": hoods_ok,
        "city_mean_lst_c": None,
        "_hood_clear": dict(zip(ids.tolist(), frac.round(3).tolist())),
    }
    if hoods_ok >= MIN_HOODS_LST:
        _, lst = pass_lst(scenes, token, transform, shape, fetch)
        ok = clear & (lst > 0)
        if ok.any():
            result["city_mean_lst_c"] = round(float((lst[ok] * ST_SCALE + ST_OFFSET - 273.15).mean()), 1)
    return result


def eccc_csv(timeframe, year, month=1):
    url = ("https://climate.weather.gc.ca/climate_data/bulk_data_e.html?format=csv"
           f"&stationID={STATION_ID}&Year={year}&Month={month}&Day=1&timeframe={timeframe}"
           "&submit=Download+Data")
    raw = fetch(url).decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(raw)))


def num(v):
    return float(v) if v not in (None, "") else None


def load_weather():
    # daily max/min, max humidex, and 11:00 LST air temperature
    daily = {}
    for yr in YEARS:
        for r in eccc_csv(2, yr):
            daily[r["Date/Time"]] = {"tmax": num(r["Max Temp (°C)"]), "tmin": num(r["Min Temp (°C)"]),
                                     "hmdx_max": None, "temp_11lst": None}
    for yr in YEARS:
        for month in (5, 6, 7, 8, 9):   # May/Sep so heat runs at the season edges are seen
            for r in eccc_csv(1, yr, month):
                day, hour = r["Date/Time (LST)"][:10], r["Date/Time (LST)"][11:16]
                if day not in daily:
                    continue
                h = num(r["Hmdx"])
                if h is not None:
                    cur = daily[day]["hmdx_max"]
                    daily[day]["hmdx_max"] = h if cur is None else max(cur, h)
                if hour == "11:00":
                    daily[day]["temp_11lst"] = num(r["Temp (°C)"])
    return daily


def meets_heat_criteria(w):
    # rough heat-warning day: hot max and min, or humidex at 40. None if the data is missing.
    if w is None:
        return None
    if (w["tmax"] is not None and w["tmin"] is not None and w["tmax"] >= 31 and w["tmin"] >= 20) \
            or (w["hmdx_max"] is not None and w["hmdx_max"] >= 40):
        return True
    if w["tmax"] is None or w["tmin"] is None:
        return None
    return False


def heat_event(daily, date):
    # true when this day is part of a run of at least two criteria days
    today = meets_heat_criteria(daily.get(date))
    if not today:
        return today
    d = dt.date.fromisoformat(date)
    nbrs = [meets_heat_criteria(daily.get(str(d + dt.timedelta(days=k)))) for k in (-1, 1)]
    if True in nbrs:
        return True
    return None if None in nbrs else False


def collect_passes():
    # USGS scene list, with Planetary Computer links where the scene exists there
    usgs = [f for f in stac_search("https://landsatlook.usgs.gov/stac-server/search", "landsat-c2l2-st")
            if f["properties"]["platform"] in ("LANDSAT_8", "LANDSAT_9")]
    pc = {scene_key(f["id"]): f for f in
          stac_search("https://planetarycomputer.microsoft.com/api/stac/v1/search", "landsat-c2-l2")}
    token = json.loads(fetch("https://planetarycomputer.microsoft.com/api/sas/v1/token/landsat-c2-l2"))["token"]

    passes = defaultdict(list)
    for f in usgs:
        p = f["properties"]
        sensor, pathrow, date = scene_key(f["id"])
        assets = pc[scene_key(f["id"])]["assets"] if scene_key(f["id"]) in pc else {}
        passes[(date, pathrow[:3])].append({
            "id": f["id"], "sensor": sensor, "row": pathrow[3:],
            "category": p["landsat:collection_category"], "cloud": p["eo:cloud_cover"],
            "assets": {k: assets[k]["href"] for k in ASSETS if k in assets},
        })
    return passes, token


def main():
    passes, token = collect_passes()
    transform, shape, hood_raster = build_grid()
    daily = load_weather()

    def run(item):
        (date, path), scenes = item
        usable = [s for s in scenes if len(s["assets"]) == len(ASSETS)]
        row = {
            "date": f"{date[:4]}-{date[4:6]}-{date[6:]}", "path": path,
            "satellite": scenes[0]["sensor"].replace("LC0", "Landsat "),
            "rows": "+".join(sorted(s["row"] for s in scenes)),
            "tier": "+".join(sorted({s["category"] for s in scenes})),
            "scene_cloud_pct": "/".join(f"{s['cloud']:.0f}" for s in sorted(scenes, key=lambda s: s["row"])),
            "scored": len(usable) == len(scenes),
        }
        if row["scored"]:
            row.update(score_pass(usable, token, transform, shape, hood_raster))
        return row

    with ThreadPoolExecutor(max_workers=8) as ex:
        rows = list(ex.map(run, sorted(passes.items())))

    for r in rows:
        w = daily.get(r["date"])
        r["tmax_c"] = w and w["tmax"]
        r["tmin_c"] = w and w["tmin"]
        r["humidex_max"] = w and w["hmdx_max"]
        r["air_temp_11lst_c"] = w and w["temp_11lst"]
        r["heat_warning_criteria"] = heat_event(daily, r["date"])
        # Clear-sky summer city LST runs ~10-15 C above air temperature at overpass. A pass near
        # 0 has cloud or haze the QA mask missed (e.g. 2024-08-31: +0.6 C).
        if r.get("city_mean_lst_c") is not None and r["air_temp_11lst_c"] is not None:
            r["lst_minus_air_c"] = round(r["city_mean_lst_c"] - r["air_temp_11lst_c"], 1)
        r["recommended"] = bool(r["scored"] and "T2" not in r["tier"]
                                and r["hoods_clear_ge50"] >= MIN_HOODS
                                and r.get("lst_minus_air_c") is not None
                                and r["lst_minus_air_c"] >= MIN_LST_MINUS_AIR)

    cols = ["date", "path", "satellite", "rows", "tier", "scene_cloud_pct", "scored", "coverage_pct",
            "clear_land_pct", "hoods_clear_ge50", "city_mean_lst_c", "tmax_c", "tmin_c", "humidex_max",
            "air_temp_11lst_c", "lst_minus_air_c", "heat_warning_criteria", "recommended"]
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    with open(OUT_HOODS, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "path", "neighbourhood_id", "clear_frac"])
        for r in rows:
            for hood, fr in sorted(r.get("_hood_clear", {}).items()):
                w.writerow([r["date"], r["path"], hood, fr])
    print(f"Wrote {len(rows)} passes to {OUT} ({sum(r['recommended'] for r in rows)} recommended)")


if __name__ == "__main__":
    main()
