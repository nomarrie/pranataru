"""
External data source endpoints.

These endpoints expose online data with provenance for pilot/production
readiness work. They do not mutate local data and are safe to call manually.
"""

from fastapi import APIRouter, HTTPException, Query
from httpx import HTTPError

from app.services.external_data_service import (
    DEFAULT_OPEN_METEO_PARAMETERS,
    DEFAULT_WEATHER_PARAMETERS,
    fetch_nasa_power,
    fetch_open_meteo_air_quality,
    fetch_openaq_locations,
    match_gbif_species,
    search_gbif_occurrences,
    source_status,
)

router = APIRouter(prefix="/external", tags=["External Data Sources"])


def _external_error(exc: Exception) -> HTTPException:
    if isinstance(exc, HTTPError):
        return HTTPException(status_code=502, detail=f"External provider error: {exc}")
    return HTTPException(status_code=500, detail=str(exc))


@router.get("/status")
async def external_status():
    return {"success": True, "data": source_status()}


@router.get("/weather/nasa-power")
async def nasa_power_weather(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    start: str | None = Query(None, description="YYYYMMDD, defaults to last 7 days"),
    end: str | None = Query(None, description="YYYYMMDD, defaults to today"),
    parameters: str = Query(DEFAULT_WEATHER_PARAMETERS),
):
    try:
        data = await fetch_nasa_power(lat=lat, lon=lon, start=start, end=end, parameters=parameters)
        return {"success": True, "data": data}
    except Exception as exc:
        raise _external_error(exc)


@router.get("/air-quality/open-meteo")
async def open_meteo_air_quality(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    hourly: str = Query(DEFAULT_OPEN_METEO_PARAMETERS),
    timezone: str = Query("Asia/Makassar"),
):
    try:
        data = await fetch_open_meteo_air_quality(lat=lat, lon=lon, hourly=hourly, timezone=timezone)
        return {"success": True, "data": data}
    except Exception as exc:
        raise _external_error(exc)


@router.get("/air-quality/openaq/locations")
async def openaq_locations(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    radius: int = Query(25_000, ge=1, le=100_000),
    parameter_id: int = Query(2, description="OpenAQ parameter id; 2 is PM2.5 in current examples."),
    limit: int = Query(100, ge=1, le=1000),
):
    try:
        data = await fetch_openaq_locations(
            lat=lat,
            lon=lon,
            radius=radius,
            parameter_id=parameter_id,
            limit=limit,
        )
        return {"success": True, "data": data}
    except Exception as exc:
        raise _external_error(exc)


@router.get("/species/gbif/match")
async def gbif_species_match(name: str = Query(..., min_length=2)):
    try:
        data = await match_gbif_species(name)
        return {"success": True, "data": data}
    except Exception as exc:
        raise _external_error(exc)


@router.get("/species/gbif/occurrences")
async def gbif_occurrences(
    scientific_name: str | None = Query(None, min_length=2),
    country: str = Query("ID", min_length=2, max_length=2),
    has_coordinate: bool = Query(True),
    limit: int = Query(50, ge=1, le=300),
):
    try:
        data = await search_gbif_occurrences(
            scientific_name=scientific_name,
            country=country.upper(),
            has_coordinate=has_coordinate,
            limit=limit,
        )
        return {"success": True, "data": data}
    except Exception as exc:
        raise _external_error(exc)
