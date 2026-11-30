"""
External public data clients for production-readiness evidence.

These clients intentionally keep a narrow contract:
- fetch point weather from NASA POWER
- fetch modelled air quality from Open-Meteo
- fetch public monitoring metadata from OpenAQ
- validate plant taxonomy / occurrences from GBIF

The scoring model should consume normalized features later; this module only
collects source-tagged data with clear provenance.
"""

from __future__ import annotations

import time
from datetime import date, timedelta
from typing import Any

import httpx

from app.config import settings


DEFAULT_WEATHER_PARAMETERS = "T2M,RH2M,PRECTOTCORR,WS2M,ALLSKY_SFC_SW_DWN"
DEFAULT_OPEN_METEO_PARAMETERS = (
    "pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,"
    "sulphur_dioxide,ozone,aerosol_optical_depth"
)
_CACHE_TTL_SECONDS = 15 * 60
_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _cache_get(key: str) -> dict[str, Any] | None:
    entry = _CACHE.get(key)
    if not entry:
        return None
    stored_at, payload = entry
    if time.time() - stored_at > _CACHE_TTL_SECONDS:
        _CACHE.pop(key, None)
        return None
    return payload


def _cache_set(key: str, payload: dict[str, Any]) -> dict[str, Any]:
    _CACHE[key] = (time.time(), payload)
    return payload


def _as_yyyymmdd(value: date) -> str:
    return value.strftime("%Y%m%d")


def _default_date_range(days: int = 7) -> tuple[str, str]:
    end = date.today()
    start = end - timedelta(days=days)
    return _as_yyyymmdd(start), _as_yyyymmdd(end)


def source_status() -> dict[str, Any]:
    return {
        "nasa_power": {
            "configured": bool(settings.nasa_power_base_url),
            "base_url": settings.nasa_power_base_url,
            "auth_required": False,
        },
        "open_meteo_air_quality": {
            "configured": bool(settings.open_meteo_air_quality_url),
            "base_url": settings.open_meteo_air_quality_url,
            "auth_required": False,
        },
        "openaq": {
            "configured": bool(settings.openaq_base_url),
            "base_url": settings.openaq_base_url,
            "auth_required": True,
            "api_key_present": bool(settings.openaq_api_key),
        },
        "gbif": {
            "configured": bool(settings.gbif_base_url),
            "base_url": settings.gbif_base_url,
            "auth_required": False,
        },
    }


async def _get_json(url: str, *, params: dict[str, Any], headers: dict[str, str] | None = None) -> dict[str, Any]:
    timeout = httpx.Timeout(settings.external_data_timeout_seconds)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        response = await client.get(url, params=params, headers=headers or {})
        response.raise_for_status()
        return response.json()


async def fetch_nasa_power(
    lat: float,
    lon: float,
    start: str | None = None,
    end: str | None = None,
    parameters: str = DEFAULT_WEATHER_PARAMETERS,
    community: str = "AG",
) -> dict[str, Any]:
    if not start or not end:
        start, end = _default_date_range()
    cache_key = f"nasa:{lat:.5f}:{lon:.5f}:{start}:{end}:{parameters}:{community}"
    cached = _cache_get(cache_key)
    if cached:
        return {**cached, "cached": True}

    params = {
        "parameters": parameters,
        "community": community,
        "longitude": lon,
        "latitude": lat,
        "start": start,
        "end": end,
        "format": "JSON",
    }
    raw = await _get_json(settings.nasa_power_base_url, params=params)
    payload = {
        "source": "nasa_power",
        "source_url": settings.nasa_power_base_url,
        "cached": False,
        "request": params,
        "data": raw,
    }
    return _cache_set(cache_key, payload)


async def fetch_open_meteo_air_quality(
    lat: float,
    lon: float,
    hourly: str = DEFAULT_OPEN_METEO_PARAMETERS,
    timezone: str = "Asia/Makassar",
) -> dict[str, Any]:
    cache_key = f"openmeteo:{lat:.5f}:{lon:.5f}:{hourly}:{timezone}"
    cached = _cache_get(cache_key)
    if cached:
        return {**cached, "cached": True}

    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": hourly,
        "timezone": timezone,
    }
    raw = await _get_json(settings.open_meteo_air_quality_url, params=params)
    payload = {
        "source": "open_meteo_air_quality",
        "source_url": settings.open_meteo_air_quality_url,
        "cached": False,
        "request": params,
        "data": raw,
        "note": "Modelled air-quality data, not ground-truth sensor data.",
    }
    return _cache_set(cache_key, payload)


async def fetch_openaq_locations(
    lat: float,
    lon: float,
    radius: int = 25_000,
    parameter_id: int = 2,
    limit: int = 100,
) -> dict[str, Any]:
    cache_key = f"openaq:locations:{lat:.5f}:{lon:.5f}:{radius}:{parameter_id}:{limit}"
    cached = _cache_get(cache_key)
    if cached:
        return {**cached, "cached": True}

    params = {
        "coordinates": f"{lat},{lon}",
        "radius": radius,
        "parameters_id": parameter_id,
        "limit": min(max(limit, 1), 1000),
    }
    headers = {"X-API-Key": settings.openaq_api_key} if settings.openaq_api_key else {}
    raw = await _get_json(f"{settings.openaq_base_url.rstrip('/')}/locations", params=params, headers=headers)
    payload = {
        "source": "openaq",
        "source_url": f"{settings.openaq_base_url.rstrip('/')}/locations",
        "cached": False,
        "request": params,
        "api_key_used": bool(settings.openaq_api_key),
        "data": raw,
    }
    return _cache_set(cache_key, payload)


async def match_gbif_species(name: str) -> dict[str, Any]:
    cache_key = f"gbif:match:{name.strip().lower()}"
    cached = _cache_get(cache_key)
    if cached:
        return {**cached, "cached": True}

    params = {"name": name}
    raw = await _get_json(f"{settings.gbif_base_url.rstrip('/')}/species/match", params=params)
    payload = {
        "source": "gbif_species_match",
        "source_url": f"{settings.gbif_base_url.rstrip('/')}/species/match",
        "cached": False,
        "request": params,
        "data": raw,
    }
    return _cache_set(cache_key, payload)


async def search_gbif_occurrences(
    scientific_name: str | None = None,
    country: str = "ID",
    has_coordinate: bool = True,
    limit: int = 50,
) -> dict[str, Any]:
    safe_limit = min(max(limit, 1), 300)
    cache_key = f"gbif:occ:{scientific_name or ''}:{country}:{has_coordinate}:{safe_limit}"
    cached = _cache_get(cache_key)
    if cached:
        return {**cached, "cached": True}

    params: dict[str, Any] = {
        "country": country,
        "hasCoordinate": str(has_coordinate).lower(),
        "limit": safe_limit,
    }
    if scientific_name:
        params["scientificName"] = scientific_name
    raw = await _get_json(f"{settings.gbif_base_url.rstrip('/')}/occurrence/search", params=params)
    payload = {
        "source": "gbif_occurrence_search",
        "source_url": f"{settings.gbif_base_url.rstrip('/')}/occurrence/search",
        "cached": False,
        "request": params,
        "data": raw,
        "note": "Occurrence proves observed/published records, not planting suitability.",
    }
    return _cache_set(cache_key, payload)
