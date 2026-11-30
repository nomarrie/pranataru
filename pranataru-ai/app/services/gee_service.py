"""
gee_service.py — Google Earth Engine backend for PranaTaru
==============================================================
Community Tier budget: 150 EECU-hours / month.

Design principles
-----------------
1. POINT CALCULATIONS  (lat/lon scalar value)
   • Sentinel-2 SR for NDVI  → 10 m band, scale=30 reduceRegion, single pixel.
   • filterBounds(point) + filterDate(last 6 months) + sort by cloud cover + .first()
   • Very fast; touches only 1 granule intersecting the point.

2. MAP TILE RENDERING  (global/regional tile URL for Leaflet)
   • NDVI  → MODIS/061/MOD13Q1  (250 m, pre-composited, ~every 16 days)
   • LST   → MODIS/061/MOD11A2  (1 km, pre-composited, ~every 8 days)
   • NO2   → COPERNICUS/S5P/NRTI/L3_NO2  (5.5 km, daily)
   • ALL accept an optional `bbox` list [west, south, east, north] from the
     frontend so computation is clipped to the visible region only.
   • MODIS collections use mosaic() — near-zero compute because MODIS 16-/8-day
     products are already cloud-composited and pixel-complete.
   • NO2 uses mean() over a 30-day window — still very cheap at 5.5 km res.
   • Hard date window: last 45 days for NO2, last 60 days for MODIS.

3. ERROR HANDLING
   • All blocking ee calls run inside run_in_executor with a 25-second timeout.
   • EEException (TooManyRequests, Deadline exceeded, etc.) is caught and
     re-raised as GeeComputeError — the FastAPI router converts it to HTTP 503.
   • Regular Exception falls back to None / GeeComputeError as appropriate.
"""

from __future__ import annotations

import asyncio
import datetime
import json
import logging
import math
import os
from functools import lru_cache, partial
from typing import Optional, List

from app.config import settings
from app.paths import resolve_project_path

try:
    import ee
except ModuleNotFoundError as exc:
    ee = None
    EE_IMPORT_ERROR = str(exc)
else:
    EE_IMPORT_ERROR = ""

# ─────────────────────────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────────────────────────
logger = logging.getLogger("GEE")
logger.setLevel(logging.INFO)

# ─────────────────────────────────────────────────────────────────
# Custom exception — signals a GEE compute / quota error to the router
# ─────────────────────────────────────────────────────────────────
class GeeComputeError(RuntimeError):
    """Raised when GEE returns a TooManyRequests, Deadline, or similar error."""
    pass


# ─────────────────────────────────────────────────────────────────
# Global GEE state
# ─────────────────────────────────────────────────────────────────
GEE_AVAILABLE = False
GEE_ERROR     = ""

# How long (seconds) to wait for a blocking ee call before cancelling.
GEE_TIMEOUT_SECONDS = 25


def get_gee_status():
    return GEE_AVAILABLE, GEE_ERROR


@lru_cache(maxsize=1)
def _load_station_ndvi() -> list[dict]:
    path = resolve_project_path("data/station_ndvi.json")
    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        return [item for item in data if item.get("lat") is not None and item.get("lon") is not None]
    except Exception as exc:
        logger.warning("Unable to load cached station NDVI fallback: %s", exc)
        return []


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius_km = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    return radius_km * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def get_cached_ndvi(lat: float, lon: float) -> dict:
    """Return nearest cached station NDVI when live GEE is unavailable."""
    stations = _load_station_ndvi()
    if not stations:
        return {
            "value": 0.3,
            "source": "cached_demo_default",
            "nearest_station": None,
            "distance_km": None,
        }

    nearest = min(
        stations,
        key=lambda item: _haversine_km(lat, lon, float(item["lat"]), float(item["lon"])),
    )
    distance_km = _haversine_km(lat, lon, float(nearest["lat"]), float(nearest["lon"]))
    return {
        "value": round(float(nearest.get("ndvi", 0.3)), 4),
        "source": "cached_station_ndvi",
        "nearest_station": nearest.get("kota") or nearest.get("id"),
        "distance_km": round(distance_km, 1),
    }


def initialize_gee():
    """Initialise the Earth Engine client library (idempotent)."""
    global GEE_AVAILABLE, GEE_ERROR
    if GEE_AVAILABLE:
        return
    if ee is None:
        if not GEE_ERROR:
            GEE_ERROR = EE_IMPORT_ERROR or "earthengine-api is not installed"
            logger.warning("Earth Engine unavailable: %s", GEE_ERROR)
        return
    try:
        credentials_path = (
            settings.google_application_credentials
            or os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")
        )
        project_id = settings.gee_project

        if credentials_path:
            key_path = resolve_project_path(credentials_path)
            if not key_path.exists():
                raise FileNotFoundError(f"GEE service account key not found: {key_path}")

            with key_path.open("r", encoding="utf-8") as key_file:
                key_data = json.load(key_file)
                service_account = key_data.get("client_email")
                if not project_id:
                    project_id = key_data.get("project_id", "")
            if not service_account:
                raise ValueError("GEE service account key is missing client_email.")

            logger.info(f"Initializing Earth Engine with project: {project_id}")
            credentials = ee.ServiceAccountCredentials(service_account, str(key_path))
            ee.Initialize(credentials=credentials, project=project_id)
        else:
            logger.info(f"Initializing Earth Engine with project: {project_id}")
            ee.Initialize(project=project_id)

        GEE_AVAILABLE = True
        GEE_ERROR     = ""
        logger.info("✅ Connected to Earth Engine successfully.")
    except Exception as exc:
        GEE_ERROR = str(exc)
        logger.error(f"❌ Failed to initialize GEE: {exc}")
        if "no project found" in str(exc).lower():
            logger.warning(
                "Earth Engine requires a Google Cloud Project ID. "
                "Set AI_GEE_PROJECT in your .env file."
            )


# ─────────────────────────────────────────────────────────────────
# Internal helpers
# ─────────────────────────────────────────────────────────────────

def _date_range(days_back: int, year: Optional[int] = None) -> tuple[str, str]:
    """Return (start_str, end_str) covering the last `days_back` days, or the start of the given year."""
    if year and year < datetime.date.today().year:
        start = datetime.date(year, 1, 1)
        end = start + datetime.timedelta(days=days_back)
    else:
        end = datetime.date.today()
        start = end - datetime.timedelta(days=days_back)
    return str(start), str(end)


def _bbox_to_geometry(bbox: Optional[List[float]]) -> Optional[ee.Geometry]:
    """
    Convert a [west, south, east, north] bounding box to an ee.Geometry.Rectangle.
    Returns None if bbox is not provided or malformed.
    """
    if not bbox or len(bbox) != 4:
        return None
    try:
        west, south, east, north = bbox
        return ee.Geometry.Rectangle([west, south, east, north])
    except Exception:
        return None


def _classify_ee_error(exc: Exception) -> bool:
    """Return True if the exception is a GEE quota / compute error."""
    msg = str(exc).lower()
    keywords = [
        "too many requests",
        "quota",
        "deadline",
        "timed out",
        "computation timed out",
        "user memory limit",
        "internal error",
    ]
    return any(k in msg for k in keywords)


async def _run_in_executor(fn, *args):
    """
    Run a blocking function in the default thread pool with a hard timeout.
    Raises GeeComputeError on quota/timeout issues.
    Raises RuntimeError on other unexpected failures.
    """
    loop = asyncio.get_running_loop()
    try:
        result = await asyncio.wait_for(
            loop.run_in_executor(None, partial(fn, *args)),
            timeout=GEE_TIMEOUT_SECONDS,
        )
        return result
    except asyncio.TimeoutError:
        raise GeeComputeError(
            f"GEE call timed out after {GEE_TIMEOUT_SECONDS}s — "
            "collection may be too large; narrow your date range or bbox."
        )
    except Exception as exc:
        if _classify_ee_error(exc):
            raise GeeComputeError(str(exc)) from exc
        raise


def _ensure_gee():
    """Lazy-init GEE. Returns True if available, False otherwise."""
    if not GEE_AVAILABLE:
        initialize_gee()
    return GEE_AVAILABLE


# ═══════════════════════════════════════════════════════════════════
# 1. POINT CALCULATION — NDVI scalar (Sentinel-2)
# ═══════════════════════════════════════════════════════════════════

def _fetch_ndvi_sync(lat: float, lon: float, year: Optional[int] = None) -> float:
    """
    Fetch the NDVI value at a single lat/lon point.

    Dataset : Sentinel-2 Surface Reflectance (COPERNICUS/S2_SR_HARMONIZED)
    Why S2  : 10 m resolution gives accurate per-point vegetation density.
    EECU    : filterBounds(point) + filterDate(6 months) limits collection
              to a handful of granules; .first() touches only one image;
              reduceRegion at scale=30 over a Point is essentially free.
    """
    # Use a 5km buffer instead of a single point to guarantee we get data even if the exact pixel is cloudy
    point = ee.Geometry.Point(lon, lat).buffer(5000)

    start, end = _date_range(days_back=60, year=year)  # Last 60 days

    collection = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(point)
        .filterDate(start, end)
        .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20))  # Pre-filter cloudy scenes
        .sort("CLOUDY_PIXEL_PERCENTAGE")                       # Best scene first
    )

    # .first() is critical — only processes ONE image instead of reducing all
    image = collection.first()

    ndvi = image.normalizedDifference(["B8", "B4"])
    result = ndvi.reduceRegion(
        reducer=ee.Reducer.mean(),
        geometry=point,
        scale=30,           # 30 m — fast for a single point, more reliable than 10 m
        maxPixels=1e6,      # allow many pixels since it's a 5km radius
    )

    ndvi_val = result.getInfo().get("nd")
    if ndvi_val is None:
        raise ValueError("No NDVI value returned — point may be outside image coverage.")

    return round(float(ndvi_val), 4)


async def get_ndvi_observation(lat: float, lon: float, year: Optional[int] = None) -> dict:
    """
    Return an NDVI observation with source metadata.

    Live GEE is preferred. When credentials/quota/network are unavailable, this
    falls back to the nearest cached station NDVI so callers never lose the
    vegetation signal entirely.
    """
    if _ensure_gee():
        try:
            value = await _run_in_executor(_fetch_ndvi_sync, lat, lon, year)
            return {
                "value": value,
                "source": "gee_sentinel2_harmonized",
                "nearest_station": None,
                "distance_km": None,
            }
        except GeeComputeError as exc:
            logger.warning(f"[GEE] NDVI compute error for ({lat},{lon}): {exc}")
        except Exception as exc:
            logger.error(f"[GEE] Unexpected error fetching NDVI for ({lat},{lon}): {exc}")

    return get_cached_ndvi(lat, lon)


async def get_realtime_ndvi(lat: float, lon: float, year: Optional[int] = None) -> Optional[float]:
    """Public async interface: returns the NDVI scalar at (lat, lon)."""
    observation = await get_ndvi_observation(lat, lon, year)
    return observation.get("value")


def _fetch_lst_sync(lat: float, lon: float, year: Optional[int] = None) -> float:
    point = ee.Geometry.Point(lon, lat).buffer(5000)
    start, end = _date_range(days_back=60, year=year)
    collection = (
        ee.ImageCollection("MODIS/061/MOD11A2")
        .filterDate(start, end)
        .select("LST_Day_1km")
        .filterBounds(point)
    )
    # mosaic() is cheap
    image = collection.mosaic()
    lst_celsius = image.multiply(0.02).subtract(273.15)
    result = lst_celsius.reduceRegion(
        reducer=ee.Reducer.mean(),
        geometry=point,
        scale=1000,
        maxPixels=1e6,
    )
    lst_val = result.getInfo().get("LST_Day_1km")
    if lst_val is None:
        return 0.0 # fallback
    return round(float(lst_val), 1)

async def get_realtime_lst(lat: float, lon: float, year: Optional[int] = None) -> float:
    if not _ensure_gee():
        return 0.0
    try:
        val = await _run_in_executor(_fetch_lst_sync, lat, lon, year)
        return float(val) if val is not None else 0.0
    except Exception as exc:
        logger.error(f"[GEE] Error fetching LST: {exc}")
        return 0.0


def _fetch_no2_sync(lat: float, lon: float, year: Optional[int] = None) -> float:
    point = ee.Geometry.Point(lon, lat).buffer(10000) # NO2 uses coarser 10km buffer
    start, end = _date_range(days_back=60, year=year)
    collection = (
        ee.ImageCollection("COPERNICUS/S5P/NRTI/L3_NO2")
        .filterDate(start, end)
        .select("tropospheric_NO2_column_number_density")
        .filterBounds(point)
    )
    image = collection.mean()
    no2_scaled = image.multiply(1e6)
    result = no2_scaled.reduceRegion(
        reducer=ee.Reducer.mean(),
        geometry=point,
        scale=5500,
        maxPixels=1e6,
    )
    no2_val = result.getInfo().get("tropospheric_NO2_column_number_density")
    if no2_val is None:
        return 0.0 # fallback
    return round(float(no2_val), 2)

async def get_realtime_no2(lat: float, lon: float, year: Optional[int] = None) -> float:
    if not _ensure_gee():
        return 0.0
    try:
        val = await _run_in_executor(_fetch_no2_sync, lat, lon, year)
        return float(val) if val is not None else 0.0
    except Exception as exc:
        logger.error(f"[GEE] Error fetching NO2: {exc}")
        return 0.0

def _fetch_slope_sync(lat: float, lon: float) -> dict:
    point = ee.Geometry.Point(lon, lat).buffer(1000)
    dem = ee.Image("CGIAR/SRTM90_V4")
    slope = ee.Terrain.slope(dem)
    image = dem.addBands(slope)
    result = image.reduceRegion(
        reducer=ee.Reducer.mean(),
        geometry=point,
        scale=90,
        maxPixels=1e6
    )
    info = result.getInfo() or {}
    elev = info.get("elevation")
    slp = info.get("slope")
    return {
        "elevation": round(float(elev), 1) if elev is not None else 0.0,
        "slope": round(float(slp), 1) if slp is not None else 0.0,
    }

async def get_realtime_slope(lat: float, lon: float) -> dict:
    if not _ensure_gee():
        return {"elevation": 0.0, "slope": 0.0}
    try:
        return await _run_in_executor(_fetch_slope_sync, lat, lon)
    except Exception as exc:
        logger.error(f"[GEE] Error fetching Slope: {exc}")
        return {"elevation": 0.0, "slope": 0.0}

def _fetch_water_sync(lat: float, lon: float) -> float:
    point = ee.Geometry.Point(lon, lat).buffer(1000)
    water = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence")
    result = water.reduceRegion(
        reducer=ee.Reducer.mean(),
        geometry=point,
        scale=30,
        maxPixels=1e6
    )
    info = result.getInfo() or {}
    val = info.get("occurrence")
    return round(float(val), 1) if val is not None else 0.0

async def get_realtime_water(lat: float, lon: float) -> float:
    if not _ensure_gee():
        return 0.0
    try:
        return await _run_in_executor(_fetch_water_sync, lat, lon)
    except Exception as exc:
        logger.error(f"[GEE] Error fetching Water: {exc}")
        return 0.0


def _fetch_landcover_sync(lat: float, lon: float, year: Optional[int] = None) -> str:
    """
    Fetch Land Cover class at a single lat/lon point using Dynamic World.
    """
    point = ee.Geometry.Point([lon, lat])
    start, end = _date_range(days_back=60, year=year)

    collection = (
        ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1")
        .filterBounds(point)
        .filterDate(start, end)
    )

    # Use mode() to get the most frequent classification in the 60-day window
    image = collection.select("label").mode()
    
    result = image.reduceRegion(
        reducer=ee.Reducer.first(),
        geometry=point,
        scale=10,
        maxPixels=1,
    )
    
    val = result.getInfo().get("label")
    if val is None:
        return "unknown"
        
    mapping = {
        0: "unknown",      # water -> fallback ke geofence (bisa jadi sungai di kota atau laut di pantai)
        1: "hutan",        # trees
        2: "lahan_kosong", # grass
        3: "desa",         # flooded vegetation (sawah)
        4: "desa",         # crops
        5: "hutan",        # shrub and scrub
        6: "kota",         # built
        7: "lahan_kosong", # bare
        8: "lahan_kosong"  # snow and ice
    }
    return mapping.get(int(val), "unknown")


async def get_realtime_landcover(lat: float, lon: float, year: Optional[int] = None) -> str:
    """
    Public async interface: returns the Land Cover string at (lat, lon).
    Returns "unknown" on any failure.
    """
    if not _ensure_gee():
        return "unknown"
    try:
        return await _run_in_executor(_fetch_landcover_sync, lat, lon, year)
    except Exception as exc:
        logger.error(f"[GEE] Error fetching landcover for ({lat},{lon}): {exc}")
        return "unknown"


# ═══════════════════════════════════════════════════════════════════
# 2. MAP TILE — NDVI (MODIS MOD13Q1, 250 m)
# ═══════════════════════════════════════════════════════════════════

def _get_ndvi_map_id_sync(bbox: Optional[List[float]] = None, year: Optional[int] = None) -> str:
    """
    Generate a GEE tile URL for the NDVI map layer.

    Dataset  : MODIS/061/MOD13Q1  (16-day composites, 250 m)
    Why MODIS: These are already cloud-composited by NASA. mosaic() is nearly
               instantaneous — no per-pixel computation needed.
    EECU     : 60-day window → ~4 composites. mosaic() on pre-composited data
               is the lightest possible reducer.
    bbox     : Optional [W, S, E, N] to clip computation to the visible viewport.
    """
    start, end = _date_range(days_back=60, year=year)

    collection = (
        ee.ImageCollection("MODIS/061/MOD13Q1")
        .filterDate(start, end)
        .select("NDVI")
    )

    roi = _bbox_to_geometry(bbox)
    if roi:
        collection = collection.filterBounds(roi)

    # mosaic() = stack images in time order, take topmost valid pixel — near-zero compute
    image = collection.mosaic()

    # MODIS NDVI scale factor: DN × 0.0001 → range [−0.2, 1.0]
    ndvi = image.multiply(0.0001)

    vis_params = {
        "min": 0.0,
        "max": 0.8,
        "palette": ["d73027", "f46d43", "fdae61", "fee08b",
                    "d9ef8b", "a6d96a", "66bd63", "1a9850"],
    }
    map_id = ndvi.getMapId(vis_params)
    return map_id["tile_fetcher"].url_format


async def get_ndvi_map_id(bbox: Optional[List[float]] = None, year: Optional[int] = None) -> Optional[str]:
    """
    Public async interface: returns the NDVI tile URL.
    Raises GeeComputeError so the router can return HTTP 503.
    """
    if not _ensure_gee():
        return None
    return await _run_in_executor(_get_ndvi_map_id_sync, bbox, year)


# ═══════════════════════════════════════════════════════════════════
# 3. MAP TILE — LST (MODIS MOD11A2, 1 km)
# ═══════════════════════════════════════════════════════════════════

def _get_lst_map_id_sync(bbox: Optional[List[float]] = None, year: Optional[int] = None) -> str:
    """
    Generate a GEE tile URL for the Land Surface Temperature map layer.

    Dataset  : MODIS/061/MOD11A2  (8-day composites, 1 km, Terra satellite)
    Conversion: raw DN × 0.02 − 273.15 → °C
    EECU     : 60-day window → ~7 composites. mosaic() is near-zero compute.
               The scale conversion is a simple pixel-wise math op — cheap.
    bbox     : Optional [W, S, E, N] to clip computation to the visible viewport.
    """
    start, end = _date_range(days_back=60, year=year)

    collection = (
        ee.ImageCollection("MODIS/061/MOD11A2")
        .filterDate(start, end)
        .select("LST_Day_1km")
    )

    roi = _bbox_to_geometry(bbox)
    if roi:
        collection = collection.filterBounds(roi)

    # mosaic() on pre-composited 8-day MODIS product — near-zero compute
    image = collection.mosaic()

    # Convert raw DN → Celsius (vectorised pixel math — very cheap)
    lst_celsius = image.multiply(0.02).subtract(273.15)

    vis_params = {
        "min": 15,   # °C — covers polar/high-altitude regions
        "max": 45,   # °C — covers hot arid regions
        # Blue (cool) → Cyan → Green → Yellow → Orange → Red (hot)
        "palette": [
            "040274", "040281", "0502a3", "0502b8", "0502ce",
            "0602e7", "0602ff", "235cb1", "307ef3", "269db1",
            "30c8e2", "32d3ef", "3be285", "3ff38f", "86e26f",
            "3ae237", "b5e22e", "d6e21f", "fff705", "ffd611",
            "ffb613", "ff8b13", "ff6e08", "ff500d", "ff0000",
            "de0101", "c21301", "a71001", "911003",
        ],
    }
    map_id = lst_celsius.getMapId(vis_params)
    return map_id["tile_fetcher"].url_format


async def get_lst_map_id(bbox: Optional[List[float]] = None, year: Optional[int] = None) -> Optional[str]:
    """
    Public async interface: returns the LST tile URL.
    Raises GeeComputeError so the router can return HTTP 503.
    """
    if not _ensure_gee():
        return None
    return await _run_in_executor(_get_lst_map_id_sync, bbox, year)


# ═══════════════════════════════════════════════════════════════════
# 4. MAP TILE — NO2 Air Pollution (Sentinel-5P NRTI L3, 5.5 km)
# ═══════════════════════════════════════════════════════════════════

def _get_no2_map_id_sync(bbox: Optional[List[float]] = None, year: Optional[int] = None) -> str:
    """
    Generate a GEE tile URL for the tropospheric NO2 map layer.

    Dataset  : COPERNICUS/S5P/NRTI/L3_NO2  (near-real-time, ~daily, 5.5 km)
    Band     : tropospheric_NO2_column_number_density  [mol/m²]
    Scaling  : × 1e6 → µmol/m²  (cleaner numbers for vis params)
    EECU     : 45-day window → ~45 daily granules. mean() at 5.5 km is cheap.
               filterBounds further reduces the working set.
    bbox     : Optional [W, S, E, N] to clip computation to the visible viewport.
    """
    start, end = _date_range(days_back=60, year=year)

    collection = (
        ee.ImageCollection("COPERNICUS/S5P/NRTI/L3_NO2")
        .filterDate(start, end)
        .select("tropospheric_NO2_column_number_density")
    )

    roi = _bbox_to_geometry(bbox)
    if roi:
        collection = collection.filterBounds(roi)

    # mean() is appropriate here — S5P daily images have data gaps (cloud masking),
    # so mean fills gaps better than mosaic for this dataset at 5.5 km resolution.
    image = collection.mean()

    # Scale mol/m² → µmol/m² (× 1e6)
    no2_scaled = image.multiply(1e6)

    vis_params = {
        "min":     0,
        "max":   200,   # µmol/m²; cities & industrial zones are 50–200+
        # Green (clean air) → Yellow → Orange → Red → Purple → near-black (very polluted)
        "palette": [
            "3d6b35",   # deep green  — pristine / ocean
            "78c679",   # light green — rural / low urban
            "c2e699",   # pale green  — suburban background
            "ffffb2",   # pale yellow — moderate
            "fecc5c",   # yellow      — elevated
            "fd8d3c",   # orange      — high
            "f03b20",   # red-orange  — very high
            "bd0026",   # red         — hazardous
            "6a0038",   # purple      — extreme
            "1a0012",   # near-black  — severe
        ],
    }
    map_id = no2_scaled.getMapId(vis_params)
    return map_id["tile_fetcher"].url_format


async def get_no2_map_id(bbox: Optional[List[float]] = None, year: Optional[int] = None) -> Optional[str]:
    """
    Public async interface: returns the NO2 tile URL.
    Raises GeeComputeError so the router can return HTTP 503.
    """
    if not _ensure_gee():
        return None
    return await _run_in_executor(_get_no2_map_id_sync, bbox, year)


# ═══════════════════════════════════════════════════════════════════
# 5. TIME MACHINE — Forest Cover (2000 vs 2026)
# ═══════════════════════════════════════════════════════════════════

def _get_tm_forest_mapid_sync(year: int, bbox: Optional[List[float]] = None) -> str:
    """
    Generate MapID for forest cover.
    year=2000: base tree cover
    year=2026: base tree cover minus deforestation (up to latest available)
    """
    gfc = ee.Image("UMD/hansen/global_forest_change_2023_v1_11")
    tree2000 = gfc.select("treecover2000")
    loss = gfc.select("lossyear")

    if year == 2000:
        img = tree2000.updateMask(tree2000.gte(15))
    else:
        img = tree2000.updateMask(tree2000.gte(15).And(loss.eq(0)))

    vis_params = {
        "min": 15, "max": 100,
        "palette": ["c2e699", "78c679", "31a354", "006837"],
    }
    
    # We don't apply region filter here because map tiles handle their own bounding box natively
    map_id = img.getMapId(vis_params)
    return map_id["tile_fetcher"].url_format

async def get_tm_forest_mapid(year: int, bbox: Optional[List[float]] = None) -> Optional[str]:
    """Async wrapper for forest time machine mapid."""
    if not _ensure_gee(): return None
    return await _run_in_executor(_get_tm_forest_mapid_sync, year, bbox)


# ═══════════════════════════════════════════════════════════════════
# 6. TIME MACHINE — Historical NO2 (2019 vs 2026)
# ═══════════════════════════════════════════════════════════════════

def _get_tm_no2_mapid_sync(year: int, bbox: Optional[List[float]] = None) -> str:
    """
    Generate MapID for air pollution (2019 vs 2026).
    """
    start, end = f"{year}-01-01", f"{year}-04-01"
    collection = (ee.ImageCollection("COPERNICUS/S5P/NRTI/L3_NO2")
           .filterDate(start, end)
           .select("tropospheric_NO2_column_number_density"))
    
    roi = _bbox_to_geometry(bbox)
    if roi:
        collection = collection.filterBounds(roi)
        
    img = collection.mean().multiply(1e6)

    vis_params = {
        "min": 0, "max": 200,
        "palette": [
            "3d6b35", "78c679", "c2e699",
            "ffffb2", "fecc5c", "fd8d3c",
            "f03b20", "bd0026", "6a0038", "1a0012",
        ]
    }
    map_id = img.getMapId(vis_params)
    return map_id["tile_fetcher"].url_format

async def get_tm_no2_mapid(year: int, bbox: Optional[List[float]] = None) -> Optional[str]:
    """Async wrapper for NO2 time machine mapid."""
    if not _ensure_gee(): return None
    return await _run_in_executor(_get_tm_no2_mapid_sync, year, bbox)


# ═══════════════════════════════════════════════════════════════════
# 8. MAP TILE — Topography / Slope Risk (SRTM 90 m, static)
# ═══════════════════════════════════════════════════════════════════

def _get_slope_map_id_sync(bbox: Optional[List[float]] = None) -> str:
    """
    Generate a GEE tile URL for a slope-risk layer derived from SRTM.

    Dataset  : CGIAR/SRTM90_V4  (90 m DEM — STATIC, zero compute)
    Logic    : ee.Terrain.slope() computes slope angle in degrees from the DEM.
               This is a single-image operation — extremely cheap.
    EECU     : Near-zero — ee.Terrain is a server-side function on a static image;
               no temporal reduction needed.
    bbox     : Not needed for tile streaming, but we clip the image for safety.
    Palette  : Green (flat, 0°) → Yellow (moderate, 15°) → Red (steep, 30°+)
    """
    dem = ee.Image("CGIAR/SRTM90_V4")
    slope = ee.Terrain.slope(dem)

    roi = _bbox_to_geometry(bbox)
    if roi:
        slope = slope.clip(roi)

    vis_params = {
        "min":  0,   # degrees — flat terrain
        "max": 30,   # degrees — steep/unstable slope threshold
        "palette": [
            "1a9641",  # deep green   — flat (0°)
            "a6d96a",  # light green  — gentle
            "ffffbf",  # pale yellow  — moderate (10°)
            "fdae61",  # orange       — significant (20°)
            "d7191c",  # red          — steep (30°+)
        ],
    }
    map_id = slope.getMapId(vis_params)
    return map_id["tile_fetcher"].url_format


async def get_slope_map_id(bbox: Optional[List[float]] = None) -> Optional[str]:
    """
    Public async interface: returns the Slope tile URL.
    Raises GeeComputeError so the router can return HTTP 503.
    """
    if not _ensure_gee():
        return None
    return await _run_in_executor(_get_slope_map_id_sync, bbox)


# ═══════════════════════════════════════════════════════════════════
# 9. MAP TILE — Nighttime Lights (Terkini)
# ═══════════════════════════════════════════════════════════════════

def _get_nightlights_map_id_sync(bbox: Optional[List[float]] = None) -> str:
    """
    Generate a GEE tile URL for the Nighttime Lights (human activity) layer.

    Dataset  : NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG  (~500 m monthly composites)
    Band     : avg_rad — average radiance (nanoWatts/cm²/sr)
    Window   : Last 6 months (Dynamic) -> mean composite.
    Masking  : Mask radiance < 0.5 so ocean/uninhabited areas are transparent.
    EECU     : Low — only 6 monthly images at ~500 m.
    Palette  : Near-black → Yellow → Bright White (city cores)
    """
    from datetime import datetime
    end_date = ee.Date(datetime.now().strftime('%Y-%m-%d'))
    start_date = end_date.advance(-365, 'day')

    collection = (
        ee.ImageCollection("NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG")
        .filterDate(start_date, end_date)
        .select("avg_rad")
    )

    roi = _bbox_to_geometry(bbox)
    if roi:
        collection = collection.filterBounds(roi)

    image = collection.mean()

    # Mask low-light noise (ocean glint, stray light) — keeps map clean
    image = image.updateMask(image.gte(0.5))

    vis_params = {
        "min":   0,
        "max": 100,   # nW/cm²/sr; major cities peak at 100–500+
        "palette": [
            "000000",  # black       — no light
            "1a1a2e",  # deep navy   — very faint
            "4a2040",  # dark purple — rural town
            "f5a623",  # amber       — suburban / small city
            "ffd700",  # gold        — dense urban
            "ffffff",  # white       — megacity core
        ],
    }
    map_id = image.getMapId(vis_params)
    return map_id["tile_fetcher"].url_format


async def get_nightlights_map_id(bbox: Optional[List[float]] = None) -> Optional[str]:
    """
    Public async interface: returns the Nighttime Lights tile URL.
    Raises GeeComputeError so the router can return HTTP 503.
    """
    if not _ensure_gee():
        return None
    return await _run_in_executor(_get_nightlights_map_id_sync, bbox)


# ═══════════════════════════════════════════════════════════════════
# 10. MAP TILE — Surface Water Occurrence (JRC GSW 1.4, static)
# ═══════════════════════════════════════════════════════════════════

def _get_surface_water_map_id_sync(bbox: Optional[List[float]] = None) -> str:
    """
    Generate a GEE tile URL for the JRC Global Surface Water occurrence layer.

    Dataset  : JRC/GSW1_4/GlobalSurfaceWater  (STATIC — zero compute)
    Band     : occurrence — percentage of time (0–100 %) a pixel was water
               over the full 1984–2021 observation period.
    EECU     : ZERO — single pre-computed static image, no reducer.
    Masking  : Mask pixels with occurrence < 10 % to remove transient noise.
    Palette  : White (occasional water, 10 %) → Sky Blue → Deep Blue (permanent)
    """
    image = ee.Image("JRC/GSW1_4/GlobalSurfaceWater")
    occurrence = image.select("occurrence")

    # Mask ephemeral / noise pixels; keep only areas that are regularly water
    occurrence = occurrence.updateMask(occurrence.gte(10))

    roi = _bbox_to_geometry(bbox)
    if roi:
        occurrence = occurrence.clip(roi)

    vis_params = {
        "min":  10,
        "max": 100,
        # Light blue (occasional) → Medium blue → Deep dark blue (permanent)
        "palette": [
            "e0f3f8",  # very pale blue — occasional water (10%)
            "abd9e9",  # light blue     — seasonal (30%)
            "74add1",  # medium blue    — frequent (50%)
            "4575b4",  # blue           — semi-permanent (70%)
            "1a237e",  # deep navy blue — permanent water (90–100%)
        ],
    }
    map_id = occurrence.getMapId(vis_params)
    return map_id["tile_fetcher"].url_format


async def get_surface_water_map_id(bbox: Optional[List[float]] = None) -> Optional[str]:
    """
    Public async interface: returns the Surface Water tile URL.
    Raises GeeComputeError so the router can return HTTP 503.
    """
    if not _ensure_gee():
        return None
    return await _run_in_executor(_get_surface_water_map_id_sync, bbox)


# ═══════════════════════════════════════════════════════════════════
# 11. MAP TILE — AI Priority Heatmap (Composite ML Proxy)
# ═══════════════════════════════════════════════════════════════════

def _get_priority_heatmap_map_id_sync(bbox: Optional[List[float]] = None, year: Optional[int] = None) -> str:
    """
    Generate an AI-driven Green Priority Heatmap using raster math on GEE.
    Simulates a machine learning scorer across all pixels simultaneously.

    Formula: Priority = 0.4*(NO2) + 0.3*(LST) + 0.3*(1 - NDVI)
    Masking: Exclude pixels where Slope > 30 degrees OR Surface Water > 10%
    Palette: Green (Low priority) -> Yellow -> Red (High priority/needs planting)
    """
    from datetime import datetime, date
    if year and year < date.today().year:
        end_date = ee.Date(f'{year}-03-02')
    else:
        end_date = ee.Date(datetime.now().strftime('%Y-%m-%d'))

    # 1. NDVI (Vegetation)
    ndvi_coll = ee.ImageCollection("MODIS/061/MOD13Q1").filterDate(end_date.advance(-60, 'day'), end_date)
    ndvi = ndvi_coll.mosaic().select('NDVI').multiply(0.0001)
    ndvi_norm = ndvi.clamp(0, 1)

    # 2. LST (Temperature)
    lst_coll = ee.ImageCollection("MODIS/061/MOD11A2").filterDate(end_date.advance(-60, 'day'), end_date)
    lst = lst_coll.mosaic().select('LST_Day_1km').multiply(0.02).subtract(273.15)
    # Normalize 20°C to 45°C -> 0 to 1
    lst_norm = lst.subtract(20).divide(25).clamp(0, 1)

    # 3. NO2 (Pollution)
    no2_coll = ee.ImageCollection("COPERNICUS/S5P/NRTI/L3_NO2").filterDate(end_date.advance(-60, 'day'), end_date)
    no2 = no2_coll.mean().select('tropospheric_NO2_column_number_density')
    # Normalize 0 to 0.0001 mol/m² -> 0 to 1
    no2_norm = no2.divide(0.0001).clamp(0, 1)

    # 4. Proxy AI Formula: Score = 0.4*NO2 + 0.3*LST + 0.3*(1-NDVI)
    # Missing bands (e.g. cloud cover) will propagate as masked pixels
    inv_ndvi = ee.Image(1).subtract(ndvi_norm)
    score = no2_norm.multiply(0.4).add(lst_norm.multiply(0.3)).add(inv_ndvi.multiply(0.3))

    # 5. Masking constraints (Slope <= 30 AND Water <= 10)
    slope = ee.Terrain.slope(ee.Image("CGIAR/SRTM90_V4"))
    water = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0)
    
    valid_area = slope.lte(30).And(water.lte(10))
    final_score = score.updateMask(valid_area)

    roi = _bbox_to_geometry(bbox)
    if roi:
        final_score = final_score.clip(roi)

    vis_params = {
        "min": 0.2,   # 0.2 -> Green (Low priority / healthy environment)
        "max": 0.75,  # 0.75+ -> Red (High priority / polluted / hot / barren)
        "palette": ["10b981", "f59e0b", "ef4444"]  # Green, Amber, Red (Tailwind colors)
    }
    map_id = final_score.getMapId(vis_params)
    return map_id["tile_fetcher"].url_format


async def get_priority_heatmap_map_id(bbox: Optional[List[float]] = None, year: Optional[int] = None) -> Optional[str]:
    """
    Public async interface: returns the AI Priority Heatmap tile URL.
    Raises GeeComputeError so the router can return HTTP 503.
    """
    if not _ensure_gee():
        return None
    return await _run_in_executor(_get_priority_heatmap_map_id_sync, bbox, year)

# ═══════════════════════════════════════════════════════════════════
# 12. BATCH CALCULATION
# ═══════════════════════════════════════════════════════════════════

def _fetch_batch_sync(points: List[dict], year: Optional[int] = None) -> dict:
    if not points:
        return {}
        
    start, end = _date_range(days_back=60, year=year)
    
    features = []
    for p in points:
        geom = ee.Geometry.Point([p['lon'], p['lat']])
        features.append(ee.Feature(geom, {'id': p['id']}))
        
    fc = ee.FeatureCollection(features)
    
    modis = ee.ImageCollection("MODIS/061/MOD13Q1").filterDate(start, end).select("NDVI").mosaic().multiply(0.0001)
    no2 = ee.ImageCollection("COPERNICUS/S5P/NRTI/L3_NO2").filterDate(start, end).select("tropospheric_NO2_column_number_density").mean().multiply(1e6)
    dw = ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1").filterDate(start, end).select("label").mode()
    
    combined = modis.addBands(no2).addBands(dw)
    
    results = combined.reduceRegions(
        collection=fc,
        reducer=ee.Reducer.first(),
        scale=30
    )
    
    data = results.getInfo()
    
    mapping = {
        0: "unknown", 1: "hutan", 2: "lahan_kosong", 3: "desa", 4: "desa",
        5: "hutan", 6: "kota", 7: "lahan_kosong", 8: "lahan_kosong"
    }
    
    out = {}
    for feat in data.get('features', []):
        props = feat.get('properties', {})
        loc_id = props.get('id')
        if not loc_id:
            continue
            
        ndvi_val = props.get('NDVI')
        no2_val = props.get('tropospheric_NO2_column_number_density')
        label_val = props.get('label')
        
        area_type = "unknown"
        if label_val is not None:
            area_type = mapping.get(int(label_val), "unknown")
            
        out[loc_id] = {
            'ndvi': round(float(ndvi_val), 4) if ndvi_val is not None else 0.3,
            'no2': round(float(no2_val), 2) if no2_val is not None else 40.0,
            'area_type': area_type
        }
        
    return out

async def get_realtime_batch(points: List[dict], year: Optional[int] = None) -> dict:
    if not _ensure_gee():
        return {}
    try:
        return await _run_in_executor(_fetch_batch_sync, points, year)
    except Exception as exc:
        logger.error(f"[GEE] Error fetching batch data: {exc}")
        return {}


# ═══════════════════════════════════════════════════════════════════
# 13. MAP TILE — Active Fires / Hotspots (NASA FIRMS MODIS/VIIRS)
# ═══════════════════════════════════════════════════════════════════

def _get_hotspot_map_id_sync(bbox: Optional[List[float]] = None, year: Optional[int] = None) -> str:
    """
    Generate a GEE tile URL for active fires / thermal anomalies (Hotspot Karhutla).

    Dataset  : FIRMS (Fire Information for Resource Management System)
    Band     : T21 (Brightness Temperature in Kelvin)
    Window   : If historical year, covers that full year. If current/none, covers last 90 days.
    Masking  : Pixels < 325 K (~52 °C) are masked out (transparent).
    Palette  : Yellow (325 K) -> Orange -> Bright Red -> Dark Red (450 K).
    """
    if year and year < datetime.date.today().year:
        start_date = f"{year}-01-01"
        end_date = f"{year}-12-31"
    else:
        end = datetime.date.today()
        start = end - datetime.timedelta(days=90)
        start_date = str(start)
        end_date = str(end)

    collection = (
        ee.ImageCollection("FIRMS")
        .filterDate(start_date, end_date)
        .select("T21")
    )

    roi = _bbox_to_geometry(bbox)
    if roi:
        collection = collection.filterBounds(roi)

    # max() captures active thermal hotspots over the observation window
    image = collection.max()

    # Mask non-hotspot pixels (< 325 Kelvin) so basemap remains fully visible
    hotspots = image.updateMask(image.gte(325))

    vis_params = {
        "min": 325,
        "max": 450,
        "palette": ["ffff00", "ff8800", "ff0000", "7f0000"],
    }
    map_id = hotspots.getMapId(vis_params)
    return map_id["tile_fetcher"].url_format


async def get_hotspot_map_id(bbox: Optional[List[float]] = None, year: Optional[int] = None) -> Optional[str]:
    """
    Public async interface: returns the FIRMS Hotspot / Active Fire tile URL.
    Raises GeeComputeError so the router can return HTTP 503.
    """
    if not _ensure_gee():
        return None
    return await _run_in_executor(_get_hotspot_map_id_sync, bbox, year)

