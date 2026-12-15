"""Our own Landsat 8/9 surface temperature, for pixels where USGS leaves ST blank.

Uses each scene's radiance and atmosphere layers with an NDVI emissivity, then stores LST on the USGS scale (0 = no value).
"""

import re

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject

CRS = "EPSG:32617"          # UTM 17N, native CRS of the path 18 scenes
FILL = 1                    # QA_PIXEL bit 0
GDAL_ENV = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY=4,
                GDAL_HTTP_RETRY_DELAY=3, GDAL_HTTP_TIMEOUT=60, CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".TIF,.tif,.txt")

ST_SCALE, ST_OFFSET = 0.00341802, 149.0                  # USGS ST_B10 DN -> kelvin
RAD_SCALE, TAU_SCALE, EMIS_SCALE = 0.001, 0.0001, 0.0001  # TRAD/URAD/DRAD, ATRAN, EMIS (STAC raster:bands)
SR_SCALE, SR_OFFSET = 2.75e-5, -0.2                      # SR_B4 / SR_B5
INT16_NODATA = -9999
NDVI_SOIL, NDVI_VEG = 0.2, 0.5
EMIS_WATER = 0.991
ASSETS = ("qa_pixel", "lwir11", "trad", "urad", "drad", "atran", "emis", "red", "nir08", "mtl.txt")


def read_band(href, transform, shape, init, dtype="uint16"):
    # nearest neighbour onto the project grid; init is the nodata value
    out = np.full(shape, init, dtype=dtype)
    with rasterio.Env(**GDAL_ENV), rasterio.open(href) as src:
        reproject(rasterio.band(src, 1), out, dst_transform=transform, dst_crs=CRS,
                  src_nodata=init, dst_nodata=init, resampling=Resampling.nearest)
    return out


def thermal_constants(href, fetch):
    # band 10 K1 and K2; they differ between Landsat 8 and 9
    txt = fetch(href).decode()
    return tuple(float(re.search(rf"K{i}_CONSTANT_BAND_10 = ([\d.]+)", txt).group(1)) for i in (1, 2))


def ndvi_emissivity(red, nir, water=None, soil=NDVI_SOIL, veg=NDVI_VEG, squared=False):
    # band 10 emissivity from red and NIR. Low NDVI uses one soil/urban line.
    ndvi = (nir - red) / (nir + red)
    fvc = np.clip((ndvi - soil) / (veg - soil), 0, 1)
    if squared:     # Carlson & Ripley (1997) form, used only in the sensitivity check
        fvc = fvc ** 2
    e = np.where(fvc == 0, 0.979 - 0.046 * red, 0.971 * (1 - fvc) + 0.987 * fvc)
    if water is not None:
        e = np.where(water, EMIS_WATER, e)
    return ndvi, np.clip(e, 0.9, 1.0)


def invert(trad, urad, drad, tau, e, k1, k2):
    # L_s = (TRAD - URAD - (1 - e) * tau * DRAD) / (tau * e), then kelvin. NaN if an input is missing.
    with np.errstate(all="ignore"):
        ls = (trad - urad - (1 - e) * tau * drad) / (tau * e)
        t = k2 / np.log(k1 / ls + 1)
    return np.where(np.isfinite(t) & (ls > 0), t, np.nan)


def scene_layers(sc, token, transform, shape, fetch):
    # one scene on the project grid, in physical units (NaN = missing)
    a = {k: sc["assets"][k] + "?" + token for k in ASSETS}
    r = lambda k, init, dtype: read_band(a[k], transform, shape, init, dtype)
    qa = r("qa_pixel", FILL, "uint16")
    i16 = lambda k, scale: np.where((v := r(k, INT16_NODATA, "int16")) == INT16_NODATA, np.nan, v * scale)
    sr = lambda k: np.where((v := r(k, 0, "uint16")) == 0, np.nan, v * SR_SCALE + SR_OFFSET)
    st = r("lwir11", 0, "uint16")
    return {"qa": qa, "st": np.where(st == 0, np.nan, st * ST_SCALE + ST_OFFSET),
            "trad": i16("trad", RAD_SCALE), "urad": i16("urad", RAD_SCALE), "drad": i16("drad", RAD_SCALE),
            "tau": i16("atran", TAU_SCALE), "emis": i16("emis", EMIS_SCALE),
            "red": sr("red"), "nir": sr("nir08"), "k": thermal_constants(a["mtl.txt"], fetch)}


def own_lst(b):
    # kelvin, NaN where an input is missing
    _, e = ndvi_emissivity(b["red"], b["nir"], water=(b["qa"] & 0b10000000) > 0)
    return invert(b["trad"], b["urad"], b["drad"], b["tau"], e, *b["k"])


def pass_lst(scenes, token, transform, shape, fetch):
    # first valid pixel wins. LST comes back as uint16 on the USGS scale, 0 = none.
    qa = np.full(shape, FILL, dtype="uint16")
    lst = np.full(shape, np.nan)
    for sc in scenes:
        b = scene_layers(sc, token, transform, shape, fetch)
        take = (qa & FILL).astype(bool) & ~(b["qa"] & FILL).astype(bool)
        qa[take] = b["qa"][take]
        lst[take] = own_lst(b)[take]
    dn = np.where(np.isfinite(lst), np.round((lst - ST_OFFSET) / ST_SCALE), 0)
    return qa, dn.astype("uint16")
