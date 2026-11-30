# pyrefly: ignore [missing-import]
"""
gee.py — FastAPI router for Google Earth Engine endpoints.

Error-handling contract
-----------------------
• GeeComputeError (quota / timeout)  → HTTP 503  Service Unavailable
• GEE not initialised                → HTTP 503
• Bad query parameters               → HTTP 422  (FastAPI default)

Endpoint map
------------
Existing layers:
  GET /gee/status
  GET /gee/ndvi              — point NDVI scalar (Sentinel-2)
  GET /gee/mapid             — NDVI map tile    (MODIS MOD13Q1, 250 m)
  GET /gee/mapid/lst         — LST map tile     (MODIS MOD11A2, 1 km)
  GET /gee/mapid/no2         — NO2 map tile     (Sentinel-5P, 5.5 km)

Time Machine layers:
  GET /gee/mapid/forest-loss — Hansen GFC deforestation 2001-2023 (static)
  GET /gee/mapid/no2-2019    — NO2 pre-COVID baseline (Jan-Mar 2019)
  GET /gee/mapid/no2-2024    — NO2 current      (Jan-Mar 2024)

Spatial Suitability layers:
  GET /gee/mapid/slope       — SRTM slope-risk  (CGIAR SRTM90, static)
  GET /gee/mapid/nightlights — Night lights      (VIIRS 2023, ~500 m)
  GET /gee/mapid/water       — Surface water     (JRC GSW 1.4, static)
"""
import asyncio
from functools import lru_cache
import io
import math

from fastapi import APIRouter, HTTPException, Query, Response
# pyrefly: ignore [missing-import]
from pydantic import BaseModel
from typing import List, Optional

from app.services.gee_service import (
    GeeComputeError,
    get_gee_status,
    get_ndvi_map_id,
    get_lst_map_id,
    get_no2_map_id,
    get_tm_forest_mapid,
    get_tm_no2_mapid,
    get_slope_map_id,
    get_nightlights_map_id,
    get_surface_water_map_id,
    get_cached_ndvi,
    get_ndvi_observation,
    initialize_gee,
    get_priority_heatmap_map_id,
    get_hotspot_map_id,
)

router = APIRouter(prefix="/gee", tags=["Google Earth Engine"])


# ─────────────────────────────────────────────────────────────────
# Pydantic response models
# ─────────────────────────────────────────────────────────────────

class NdviResponse(BaseModel):
    lat:        float
    lon:        float
    ndvi_value: Optional[float]
    source:     str
    nearest_station: Optional[str] = None
    distance_km: Optional[float] = None

class MapIdResponse(BaseModel):
    url_format: Optional[str]
    source: str = "live_gee"
    error: Optional[str] = None

class StatusResponse(BaseModel):
    available: bool
    error:     str


# ─────────────────────────────────────────────────────────────────
# Startup
# ─────────────────────────────────────────────────────────────────

@router.on_event("startup")
async def startup_event():
    """Initialise the Earth Engine client once on server startup."""
    initialize_gee()


# ─────────────────────────────────────────────────────────────────
# /status
# ─────────────────────────────────────────────────────────────────

@router.get("/status", response_model=StatusResponse)
async def check_gee_status():
    """Check whether the Google Earth Engine client is connected."""
    av, err = get_gee_status()
    if not av:
        await asyncio.to_thread(initialize_gee)
        av, err = get_gee_status()
    return StatusResponse(available=av, error=err)


# ─────────────────────────────────────────────────────────────────
# Shared bbox query param + parser
# ─────────────────────────────────────────────────────────────────

BBOX_QUERY = Query(
    default=None,
    description=(
        "Optional viewport bounding box 'west,south,east,north' to clip "
        "GEE computation to the visible map area "
        "(e.g. '94,-11,141,6' for Indonesia)."
    ),
)


def _parse_bbox(bbox: Optional[str]) -> Optional[List[float]]:
    """
    Parse "west,south,east,north" into a [float, float, float, float] list.
    Returns None if the string is absent or malformed.
    """
    if not bbox:
        return None
    try:
        parts = [float(x.strip()) for x in bbox.split(",")]
        if len(parts) == 4:
            return parts
    except ValueError:
        pass
    return None


def _fallback_tile_url(layer: str) -> str:
    return f"/api/v1/gee/fallback-tile/{layer}/{{z}}/{{x}}/{{y}}.png?v=landmask2"


def _fallback_mapid(layer: str, error: Exception | str | None = None) -> MapIdResponse:
    return MapIdResponse(
        url_format=_fallback_tile_url(layer),
        source="cached_demo_fallback",
        error=str(error) if error else None,
    )


def _mix(a: int, b: int, amount: float) -> int:
    return round(a + (b - a) * amount)


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _palette_color(palette: list[str], value: float) -> tuple[int, int, int]:
    value = max(0.0, min(1.0, value))
    if len(palette) == 1:
        return _hex_to_rgb(palette[0])
    scaled = value * (len(palette) - 1)
    idx = min(len(palette) - 2, int(scaled))
    amount = scaled - idx
    c1 = _hex_to_rgb(palette[idx])
    c2 = _hex_to_rgb(palette[idx + 1])
    return tuple(_mix(c1[i], c2[i], amount) for i in range(3))


INDONESIA_LAND_POLYGONS = [
    # Simplified land polygons used only when live GEE tiles are unavailable.
    # Coordinates are lon/lat and intentionally coarse so the fallback remains
    # lightweight while still aligning with Indonesia's main islands.
    [(94.9, 5.8), (96.5, 5.7), (98.8, 3.8), (101.0, 1.9), (103.3, -0.2), (105.5, -2.9), (105.9, -5.7), (103.5, -5.8), (100.5, -3.9), (97.8, -1.4), (95.3, 2.2)],
    [(105.0, -5.7), (107.8, -5.8), (111.0, -6.2), (114.7, -7.2), (114.8, -8.5), (111.7, -8.6), (108.0, -7.8), (105.1, -6.7)],
    [(114.3, -8.0), (115.9, -8.0), (116.0, -8.8), (114.4, -8.9)],
    [(115.8, -8.1), (117.2, -8.1), (117.2, -9.0), (115.9, -9.0)],
    [(117.0, -8.1), (119.2, -8.1), (119.3, -9.2), (117.0, -9.1)],
    [(119.0, -8.1), (123.2, -8.1), (123.4, -8.9), (121.5, -9.8), (119.0, -9.0)],
    [(123.2, -8.1), (125.7, -8.1), (127.2, -9.0), (126.2, -10.2), (123.7, -10.0)],
    [(108.6, 4.4), (113.2, 3.9), (117.5, 4.2), (119.4, 1.8), (118.8, -1.4), (116.5, -3.8), (112.1, -4.1), (109.2, -2.4), (108.4, 0.9)],
    [(119.1, 1.6), (121.0, 1.7), (123.4, 0.8), (124.8, 1.8), (125.6, 0.7), (124.4, -0.9), (122.9, -1.0), (123.5, -3.4), (122.3, -5.6), (120.5, -5.8), (119.5, -3.6), (120.2, -1.3), (118.7, -0.4)],
    [(120.4, -2.1), (122.2, -2.8), (123.2, -4.4), (122.2, -5.8), (120.2, -5.7), (119.6, -4.2)],
    [(123.9, -3.0), (126.4, -3.0), (126.2, -5.8), (124.3, -5.9), (123.5, -4.5)],
    [(128.0, 1.8), (128.8, 1.5), (128.7, 0.0), (127.7, -0.8), (127.2, 0.6)],
    [(126.0, -3.0), (130.2, -3.1), (130.7, -3.8), (129.0, -4.4), (126.0, -4.0)],
    [(125.0, -7.9), (132.0, -7.8), (132.2, -9.4), (127.8, -9.8), (124.4, -9.0)],
    [(130.7, -0.8), (134.8, -1.8), (140.9, -2.5), (141.1, -8.8), (137.8, -8.5), (133.4, -5.2), (130.4, -3.0)],
]


def _lon_lat_to_global_pixel(lon: float, lat: float, z: int) -> tuple[float, float]:
    lat = max(-85.05112878, min(85.05112878, lat))
    scale = 256 * (2 ** z)
    px = (lon + 180.0) / 360.0 * scale
    sin_lat = math.sin(math.radians(lat))
    py = (0.5 - math.log((1 + sin_lat) / (1 - sin_lat)) / (4 * math.pi)) * scale
    return px, py


def _global_pixel_to_lon_lat(px: float, py: float, z: int) -> tuple[float, float]:
    scale = 256 * (2 ** z)
    lon = px / scale * 360.0 - 180.0
    mercator_y = math.pi * (1 - 2 * py / scale)
    lat = math.degrees(math.atan(math.sinh(mercator_y)))
    return lon, lat


def _polygon_to_tile_pixels(polygon: list[tuple[float, float]], z: int, x: int, y: int) -> list[tuple[float, float]]:
    origin_x = x * 256
    origin_y = y * 256
    return [
        (global_x - origin_x, global_y - origin_y)
        for lon, lat in polygon
        for global_x, global_y in [_lon_lat_to_global_pixel(lon, lat, z)]
    ]


def _draw_land_mask(z: int, x: int, y: int) -> "Image.Image":
    from PIL import Image, ImageDraw, ImageFilter

    mask = Image.new("L", (256, 256), 0)
    draw = ImageDraw.Draw(mask)
    for polygon in INDONESIA_LAND_POLYGONS:
        points = _polygon_to_tile_pixels(polygon, z, x, y)
        if not points:
            continue
        xs = [point[0] for point in points]
        ys = [point[1] for point in points]
        if max(xs) < -8 or min(xs) > 264 or max(ys) < -8 or min(ys) > 264:
            continue
        draw.polygon(points, fill=255)
    return mask.filter(ImageFilter.GaussianBlur(radius=0.7))


def _fallback_layer_value(layer: str, lon: float, lat: float, texture: float) -> float:
    ndvi = float(get_cached_ndvi(lat, lon).get("value") or 0.3)
    ndvi_norm = max(0.0, min(1.0, ndvi / 0.8))
    texture = max(0.0, min(1.0, texture))

    if layer == "ndvi":
        return max(0.0, min(1.0, 0.82 * ndvi_norm + 0.18 * texture))
    if layer == "priority_heatmap":
        return max(0.0, min(1.0, 0.72 * (1.0 - ndvi_norm) + 0.28 * texture))
    if layer == "lst":
        equator_heat = max(0.0, min(1.0, 1.0 - abs(lat) / 16.0))
        return max(0.0, min(1.0, 0.52 * equator_heat + 0.28 * (1.0 - ndvi_norm) + 0.20 * texture))
    if layer == "no2":
        return max(0.0, min(1.0, 0.35 * (1.0 - ndvi_norm) + 0.65 * texture))
    return texture


@lru_cache(maxsize=4096)
def _render_fallback_tile(layer: str, z: int, x: int, y: int) -> bytes:
    from PIL import Image, ImageDraw, ImageFilter

    palettes = {
        "ndvi": ["d73027", "fdae61", "fee08b", "a6d96a", "1a9850"],
        "lst": ["2563eb", "22c55e", "facc15", "f97316", "dc2626"],
        "no2": ["78c679", "ffffb2", "fd8d3c", "bd0026", "4c0519"],
        "slope": ["1a9641", "ffffbf", "fdae61", "d7191c"],
        "nightlights": ["111827", "4a2040", "f59e0b", "fff7ed"],
        "water": ["e0f3f8", "74add1", "1d4ed8", "172554"],
        "priority_heatmap": ["10b981", "f59e0b", "ef4444"],
        "forest": ["c2e699", "78c679", "31a354", "006837"],
        "hotspot": ["ffff00", "ff8800", "ff0000", "7f0000"],
    }
    palette = palettes.get(layer, palettes["ndvi"])
    land_mask = _draw_land_mask(z, x, y)
    image = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image, "RGBA")

    cell = 16
    seed = (x * 73856093) ^ (y * 19349663) ^ (z * 83492791) ^ len(layer)
    for gy in range(0, 256, cell):
        for gx in range(0, 256, cell):
            lon, lat = _global_pixel_to_lon_lat(x * 256 + gx + cell / 2, y * 256 + gy + cell / 2, z)
            wave = math.sin((x * 17 + gx) * 0.047) + math.cos((y * 19 + gy) * 0.041)
            noise = math.sin((seed + gx * 13 + gy * 29) * 0.017)
            value = (wave + noise + 3) / 6

            if layer == "water":
                value = 1.0 if abs(math.sin((gx + x * 31) * 0.04) + math.cos((gy + y * 37) * 0.05)) < 0.25 else 0.0
            elif layer == "nightlights":
                value = max(0.0, value - 0.58) * 2.4
            elif layer == "hotspot":
                value = max(0.0, value - 0.78) * 4.5
            else:
                value = _fallback_layer_value(layer, lon, lat, value)

            r, g, b = _palette_color(palette, value)
            alpha = 82
            if layer == "nightlights":
                alpha = 0 if value < 0.12 else 135
            elif layer == "water":
                alpha = 0 if value < 0.5 else 120
            elif layer == "hotspot":
                alpha = 0 if value < 0.15 else 220
            draw.rectangle((gx, gy, gx + cell, gy + cell), fill=(r, g, b, alpha))

    if layer != "water":
        image.putalpha(Image.composite(image.getchannel("A"), Image.new("L", (256, 256), 0), land_mask))
    else:
        # Water fallback is only a faint contextual layer around the archipelago.
        coast_mask = land_mask.filter(ImageFilter.GaussianBlur(radius=5))
        water_alpha = Image.composite(image.getchannel("A"), Image.new("L", (256, 256), 0), coast_mask)
        image.putalpha(water_alpha)

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


@router.get("/fallback-tile/{layer}/{z}/{x}/{y}.png")
async def fallback_tile(layer: str, z: int, x: int, y: int):
    tile = await asyncio.to_thread(_render_fallback_tile, layer, z, x, y)
    return Response(
        content=tile,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


# ─────────────────────────────────────────────────────────────────
# Existing layers — NDVI / LST / NO2 (current)
# ─────────────────────────────────────────────────────────────────

@router.get("/mapid", response_model=MapIdResponse)
async def fetch_ndvi_mapid(
    bbox: Optional[str] = BBOX_QUERY,
    year: Optional[int] = Query(None, description="Tahun historis opsional (misal 2019)")
):
    """
    NDVI map tile — MODIS/061/MOD13Q1 (250 m, 16-day pre-composited).
    Reducer: mosaic() — near-zero EECU. Window: last 60 days.
    """
    parsed = _parse_bbox(bbox)
    try:
        url = await get_ndvi_map_id(bbox=parsed, year=year)
    except GeeComputeError as exc:
        return _fallback_mapid("ndvi", exc)
    if url is None:
        return _fallback_mapid("ndvi", "GEE is not available.")
    return MapIdResponse(url_format=url, source="live_gee")


@router.get("/mapid/lst", response_model=MapIdResponse)
async def fetch_lst_mapid(
    bbox: Optional[str] = BBOX_QUERY,
    year: Optional[int] = Query(None, description="Tahun historis opsional")
):
    """
    LST map tile — MODIS/061/MOD11A2 (1 km, 8-day pre-composited).
    Conversion: DN x 0.02 - 273.15 -> Celsius. Reducer: mosaic(). Window: last 60 days.
    """
    parsed = _parse_bbox(bbox)
    try:
        url = await get_lst_map_id(bbox=parsed, year=year)
    except GeeComputeError as exc:
        return _fallback_mapid("lst", exc)
    if url is None:
        return _fallback_mapid("lst", "GEE is not available.")
    return MapIdResponse(url_format=url, source="live_gee")


@router.get("/mapid/no2", response_model=MapIdResponse)
async def fetch_no2_mapid(
    bbox: Optional[str] = BBOX_QUERY,
    year: Optional[int] = Query(None, description="Tahun historis opsional")
):
    """
    NO2 map tile — COPERNICUS/S5P/NRTI/L3_NO2 (5.5 km, daily).
    Scaling: mol/m2 x 1e6 -> umol/m2. Reducer: mean(). Window: last 45 days.
    """
    parsed = _parse_bbox(bbox)
    try:
        url = await get_no2_map_id(bbox=parsed, year=year)
    except GeeComputeError as exc:
        return _fallback_mapid("no2", exc)
    if url is None:
        return _fallback_mapid("no2", "GEE is not available.")
    return MapIdResponse(url_format=url, source="live_gee")


@router.get("/mapid/priority_heatmap", response_model=MapIdResponse)
async def fetch_priority_heatmap_mapid(
    bbox: Optional[str] = BBOX_QUERY,
    year: Optional[int] = Query(None, description="Tahun historis opsional")
):
    """
    Composite AI Green Priority Heatmap tile.
    Combines NDVI, LST, NO2, Slope, and Water into a single priority score per pixel.
    """
    parsed = _parse_bbox(bbox)
    try:
        url = await get_priority_heatmap_map_id(bbox=parsed, year=year)
    except GeeComputeError as exc:
        return _fallback_mapid("priority_heatmap", exc)
    if url is None:
        return _fallback_mapid("priority_heatmap", "GEE is not available.")
    return MapIdResponse(url_format=url, source="live_gee")


@router.get("/mapid/hotspot", response_model=MapIdResponse)
async def fetch_hotspot_mapid(
    bbox: Optional[str] = BBOX_QUERY,
    year: Optional[int] = Query(None, description="Tahun historis opsional (misal 2023 / 2024)")
):
    """
    FIRMS active fire / hotspot map tile (NASA FIRMS MODIS/VIIRS).
    Masked at T21 >= 325K (~52°C) to display thermal anomalies & Karhutla fires.
    """
    parsed = _parse_bbox(bbox)
    try:
        url = await get_hotspot_map_id(bbox=parsed, year=year)
    except GeeComputeError as exc:
        return _fallback_mapid("hotspot", exc)
    if url is None:
        return _fallback_mapid("hotspot", "GEE is not available.")
    return MapIdResponse(url_format=url, source="live_gee")



# ─────────────────────────────────────────────────────────────────
# Time Machine Endpoints (Returns MapIDs)
# ─────────────────────────────────────────────────────────────────

@router.get("/time-machine/forest", response_model=MapIdResponse)
async def get_gee_time_machine_forest(
    year: int = Query(2026, description="2000 or 2026"),
    bbox: Optional[str] = BBOX_QUERY
):
    """
    Returns MapID for forest cover in the given year.
    """
    try:
        bbox_list = _parse_bbox(bbox)
        url = await get_tm_forest_mapid(year, bbox_list)
        if not url:
            return _fallback_mapid("forest", "GEE initialization failed.")
        return MapIdResponse(url_format=url, source="live_gee")
    except (GeeComputeError, Exception) as e:
        return _fallback_mapid("forest", e)


@router.get("/time-machine/no2", response_model=MapIdResponse)
async def get_gee_time_machine_no2(
    year: int = Query(2026, description="2019 or 2026"),
    bbox: Optional[str] = BBOX_QUERY
):
    """
    Returns MapID for NO2 pollution in the given year.
    """
    try:
        bbox_list = _parse_bbox(bbox)
        url = await get_tm_no2_mapid(year, bbox_list)
        if not url:
            return _fallback_mapid("no2", "GEE initialization failed.")
        return MapIdResponse(url_format=url, source="live_gee")
    except (GeeComputeError, Exception) as e:
        return _fallback_mapid("no2", e)


# ─────────────────────────────────────────────────────────────────
# Spatial Suitability — Slope Risk (CGIAR SRTM90, STATIC)
# ─────────────────────────────────────────────────────────────────

@router.get("/mapid/slope", response_model=MapIdResponse)
async def fetch_slope_mapid(bbox: Optional[str] = BBOX_QUERY):
    """
    Slope-risk map tile — CGIAR/SRTM90_V4 (90 m DEM, STATIC, near-zero EECU).

    Logic  : ee.Terrain.slope() on a single static image.
    Units  : degrees (0 = flat, 30+ = steep/unstable).
    Palette: Green (flat) -> Yellow (moderate) -> Red (steep).
    """
    parsed = _parse_bbox(bbox)
    try:
        url = await get_slope_map_id(bbox=parsed)
    except GeeComputeError as exc:
        return _fallback_mapid("slope", exc)
    if url is None:
        return _fallback_mapid("slope", "GEE is not available.")
    return MapIdResponse(url_format=url, source="live_gee")


# ─────────────────────────────────────────────────────────────────
# Spatial Suitability — Nighttime Lights (VIIRS 2023)
# ─────────────────────────────────────────────────────────────────

@router.get("/mapid/nightlights", response_model=MapIdResponse)
async def fetch_nightlights_mapid(bbox: Optional[str] = BBOX_QUERY):
    """
    Night-lights map tile — NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG (~500 m).

    Window  : Full year 2023 (12 monthly composites) -> mean().
    Masking : avg_rad < 0.5 masked out (ocean and uninhabited areas transparent).
    EECU    : Low — only 12 low-resolution monthly images.
    Palette : Black (no light) -> Amber -> White (megacity cores).
    """
    parsed = _parse_bbox(bbox)
    try:
        url = await get_nightlights_map_id(bbox=parsed)
    except GeeComputeError as exc:
        return _fallback_mapid("nightlights", exc)
    if url is None:
        return _fallback_mapid("nightlights", "GEE is not available.")
    return MapIdResponse(url_format=url, source="live_gee")


# ─────────────────────────────────────────────────────────────────
# Spatial Suitability — Surface Water Occurrence (JRC GSW 1.4, STATIC)
# ─────────────────────────────────────────────────────────────────

@router.get("/mapid/water", response_model=MapIdResponse)
async def fetch_water_mapid(bbox: Optional[str] = BBOX_QUERY):
    """
    Surface water occurrence map tile — JRC/GSW1_4/GlobalSurfaceWater (STATIC, zero EECU).

    Band   : occurrence (0-100% of time pixel was classified as water, 1984-2021).
    Masking: occurrence < 10% masked out (removes transient/noise pixels).
    Palette: Pale blue (occasional) -> Deep navy (permanent water bodies).
    """
    parsed = _parse_bbox(bbox)
    try:
        url = await get_surface_water_map_id(bbox=parsed)
    except GeeComputeError as exc:
        return _fallback_mapid("water", exc)
    if url is None:
        return _fallback_mapid("water", "GEE is not available.")
    return MapIdResponse(url_format=url, source="live_gee")


# ─────────────────────────────────────────────────────────────────
# /ndvi  — Point NDVI scalar (Sentinel-2 Harmonized)
# ─────────────────────────────────────────────────────────────────

@router.get("/ndvi", response_model=NdviResponse)
async def fetch_ndvi(
    lat: float = Query(..., description="Latitude of the point to assess."),
    lon: float = Query(..., description="Longitude of the point to assess."),
):
    """
    Fetch the real-time NDVI value at a single coordinate.

    Uses Sentinel-2 SR Harmonized (10 m bands) with a 6-month window and cloud filter.
    Returns null ndvi_value (with source='unavailable') if GEE is unreachable.
    """
    observation = await get_ndvi_observation(lat, lon)

    return NdviResponse(
        lat=lat,
        lon=lon,
        ndvi_value=observation.get("value"),
        source=observation.get("source", "unavailable"),
        nearest_station=observation.get("nearest_station"),
        distance_km=observation.get("distance_km"),
    )
