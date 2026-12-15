# /// script
# requires-python = ">=3.11"
# dependencies = ["pandas", "geopandas", "numpy"]
# ///
"""Check whether neighbourhoods that are hot at the surface also have warmer air.

Uses Environment Canada ACES drive surveys (summer 2022 and 2023) and compares them with heat_anomaly_c.
Does not change the analysis.
"""

import glob
import io
import os
import urllib.request
import zipfile

import geopandas as gpd
import numpy as np
import pandas as pd

URL = "https://crd-data-donnees-rdc.ec.gc.ca/CCMR/publications/ACES_GTA_{year}/ACES_GTA_{year}.zip"
YEARS = (2022, 2023)
DATA_DIR = "data/interim/aces"
HOODS = "data/raw/neighbourhoods/neighbourhoods-4326.geojson"
ANALYSIS = "data/derived/analysis_table.csv"
OUT = "data/derived/aces_air_hood.csv"
MIN_READINGS = 30        # 30 readings at 10 s = 5 min of driving in the neighbourhood
INLAND_M = 3000


def download():
    for year in YEARS:
        if not glob.glob(f"{DATA_DIR}/ACES_GTA_{year}/*.csv"):
            os.makedirs(DATA_DIR, exist_ok=True)
            with urllib.request.urlopen(URL.format(year=year)) as r:
                zipfile.ZipFile(io.BytesIO(r.read())).extractall(DATA_DIR)


def detrend(g):
    # take out the afternoon warming along that day's route
    x = (g.t_edt - g.t_edt.min()).dt.total_seconds().to_numpy()
    b = np.polyfit(x, g.temp.to_numpy(), 1)
    return pd.Series(g.temp.to_numpy() - np.polyval(b, x), index=g.index)


def partial_r(a, b, z):
    # correlation of a and b after each is regressed on z
    res = lambda y: y - np.polyval(np.polyfit(z, y, 1), z)
    return np.corrcoef(res(a), res(b))[0, 1]


def main():
    download()
    hoods = gpd.read_file(HOODS)[["AREA_LONG_CODE", "geometry"]].to_crs(2952)
    hoods["neighbourhood_id"] = hoods["AREA_LONG_CODE"].astype(int)

    days, points = [], []
    for f in sorted(glob.glob(f"{DATA_DIR}/ACES_GTA_*/sync_data_calibrated_20??-0[6-8]-*.csv")):
        d = pd.read_csv(f, usecols=["gps_time", "lat", "lon", "temp", "sog"], na_values="nan").dropna()
        d["t_edt"] = pd.to_datetime(d["gps_time"]) - pd.Timedelta(hours=4)    # gps_time is UTC
        d = d.iloc[::10]   # one reading per 10 s
        g = gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d.lon, d.lat), crs=4326).to_crs(2952)
        g = gpd.sjoin(g, hoods[["neighbourhood_id", "geometry"]], predicate="within")
        day = os.path.basename(f)[-14:-4]
        points.append(g.assign(day=day))
        days.append({"day": day, "start_edt": d.t_edt.min().strftime("%H:%M"),
                     "end_edt": d.t_edt.max().strftime("%H:%M"), "readings_in_toronto": len(g),
                     "neighbourhoods": g.neighbourhood_id.nunique()})
    print(pd.DataFrame(days).to_string(index=False))

    p = pd.concat(points)
    p = p[(p.t_edt.dt.hour >= 10) & (p.t_edt.dt.hour < 17) & (p.sog > 5)].copy()  # daytime, and moving
    p["anom_daymean"] = p.temp - p.groupby("day").temp.transform("mean")
    p["anom_detrended"] = p.groupby("day", group_keys=False)[["t_edt", "temp"]].apply(detrend)

    hood = p.groupby("neighbourhood_id").agg(readings=("temp", "size"), days=("day", "nunique"),
                                             air_anom_daymean=("anom_daymean", "mean"),
                                             air_anom_detrended=("anom_detrended", "mean"))
    t = pd.read_csv(ANALYSIS).set_index("neighbourhood_id")
    hood = hood.join(t[["name", "heat_anomaly_c", "dist_lake_m"]])
    hood.round(3).to_csv(OUT)

    m = hood[hood.readings >= MIN_READINGS]
    lake = np.log(m.dist_lake_m.clip(lower=100))
    inland = m[m.dist_lake_m > INLAND_M]
    print(f"\nNeighbourhoods with any daytime reading: {len(hood)}; with >= {MIN_READINGS}: {len(m)}")
    for col in ("air_anom_daymean", "air_anom_detrended"):
        print(f"{col}: r with heat_anomaly_c = {m[col].corr(m.heat_anomaly_c):.2f}, "
              f"with log lake distance partialled out = {partial_r(m[col], m.heat_anomaly_c, lake):.2f}, "
              f"inland only (n = {len(inland)}) = {inland[col].corr(inland.heat_anomaly_c):.2f}, "
              f"r with dist_lake_m = {m[col].corr(m.dist_lake_m):.2f}")


if __name__ == "__main__":
    main()
