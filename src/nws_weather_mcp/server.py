"""
NWS Weather MCP - Streaming HTTP FastMCP server.

Tools for National Weather Service API with City,State and lat/lon support.
Uses free geocoding (Open-Meteo or Nominatim) when city,state is provided.
"""

from __future__ import annotations

import json
from typing import Any

from fastmcp import FastMCP

from .geocoding import GeocodingProvider, geocode, resolve_to_coords
from .nws import (
    get_alerts_active,
    get_alerts_by_zone,
    get_forecast,
    get_forecast_hourly,
    get_points,
    get_station_observations_latest,
    get_stations,
)

mcp = FastMCP("NWS Weather")


def _get_points_from_input(
    city_state: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    geocoding_provider: str = "nominatim",
) -> dict[str, Any]:
    """Resolve location to NWS points data. Uses open-source geocoding only."""
    provider = GeocodingProvider(geocoding_provider) if geocoding_provider else GeocodingProvider.NOMINATIM
    lat, lon = resolve_to_coords(city_state, latitude, longitude, provider=provider)
    return get_points(lat, lon)


# ---------------------------------------------------------------------------
# Location / Geocoding
# ---------------------------------------------------------------------------


@mcp.tool()
def geocode_location(
    query: str,
    provider: str = "nominatim",
    country_code: str = "US",
    limit: int = 5,
) -> str:
    """
    Convert a location (e.g. "Chicago, IL" or "Seattle, Washington") to latitude/longitude.

    Use this when you need coordinates for a place name. Both are FREE, open-source, no API key:
    - nominatim: OpenStreetMap Nominatim (default). Worldwide, community-run.
    - open_meteo: Open-Meteo Geocoding (GeoNames). Good for US.

    Args:
        query: Location string (city, state or "City, ST")
        provider: "nominatim" or "open_meteo"
        country_code: ISO 3166-1 alpha-2 (e.g. US)
        limit: Max results (default 5)
    """
    p = GeocodingProvider(provider) if provider in ("open_meteo", "nominatim") else GeocodingProvider.NOMINATIM
    results = geocode(query, provider=p, country_code=country_code, limit=limit)
    return json.dumps({"query": query, "results": results}, indent=2)


# ---------------------------------------------------------------------------
# Point info
# ---------------------------------------------------------------------------


@mcp.tool()
def get_location_info(
    city_state: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    geocoding_provider: str = "nominatim",
) -> str:
    """
    Get NWS grid info for a location: forecast office, grid coords, nearby stations, zones.

    Provide EITHER city_state (e.g. "Chicago, IL") OR latitude and longitude.
    When using city_state, geocoding is done via free APIs (open_meteo or nominatim).

    Args:
        city_state: "City, ST" or "City, State"
        latitude: Latitude (use with longitude)
        longitude: Longitude (use with latitude)
        geocoding_provider: "nominatim" or "open_meteo" when using city_state
    """
    points = _get_points_from_input(city_state, latitude, longitude, geocoding_provider)
    # Simplify output for readability
    out = {
        "location": points.get("properties", {}).get("relativeLocation", {}),
        "gridId": points.get("properties", {}).get("gridId"),
        "gridX": points.get("properties", {}).get("gridX"),
        "gridY": points.get("properties", {}).get("gridY"),
        "forecast": points.get("properties", {}).get("forecast"),
        "forecastHourly": points.get("properties", {}).get("forecastHourly"),
        "observationStations": points.get("properties", {}).get("observationStations"),
        "forecastZone": points.get("properties", {}).get("forecastZone"),
    }
    return json.dumps(out, indent=2)


# ---------------------------------------------------------------------------
# Forecasts
# ---------------------------------------------------------------------------


@mcp.tool()
def get_forecast_7day(
    city_state: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    geocoding_provider: str = "nominatim",
) -> str:
    """
    Get 7-day weather forecast (12-hour periods) for a location.

    Provide EITHER city_state (e.g. "Kansas City, MO") OR latitude and longitude.

    Args:
        city_state: "City, ST" or "City, State"
        latitude: Latitude (use with longitude)
        longitude: Longitude (use with latitude)
        geocoding_provider: "nominatim" or "open_meteo" when using city_state
    """
    points = _get_points_from_input(city_state, latitude, longitude, geocoding_provider)
    url = points.get("properties", {}).get("forecast")
    if not url:
        return json.dumps({"error": "No forecast URL in points response"})
    data = get_forecast(url)
    return json.dumps(data, indent=2)


@mcp.tool()
def get_forecast_hourly_7day(
    city_state: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    geocoding_provider: str = "nominatim",
) -> str:
    """
    Get 7-day hourly weather forecast for a location.

    Provide EITHER city_state (e.g. "Denver, CO") OR latitude and longitude.

    Args:
        city_state: "City, ST" or "City, State"
        latitude: Latitude (use with longitude)
        longitude: Longitude (use with latitude)
        geocoding_provider: "nominatim" or "open_meteo" when using city_state
    """
    points = _get_points_from_input(city_state, latitude, longitude, geocoding_provider)
    url = points.get("properties", {}).get("forecastHourly")
    if not url:
        return json.dumps({"error": "No forecastHourly URL in points response"})
    data = get_forecast_hourly(url)
    return json.dumps(data, indent=2)


# ---------------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------------


@mcp.tool()
def get_alerts_by_state(state_code: str) -> str:
    """
    Get active weather alerts for a US state.

    Args:
        state_code: Two-letter state code (e.g. KS, CA, TX)
    """
    data = get_alerts_active(area=state_code)
    return json.dumps(data, indent=2)


@mcp.tool()
def get_alerts_for_location(
    city_state: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    geocoding_provider: str = "nominatim",
) -> str:
    """
    Get active weather alerts for a specific location (alerts in its forecast zones).

    Provide EITHER city_state (e.g. "Miami, FL") OR latitude and longitude.

    Args:
        city_state: "City, ST" or "City, State"
        latitude: Latitude (use with longitude)
        longitude: Longitude (use with latitude)
        geocoding_provider: "nominatim" or "open_meteo" when using city_state
    """
    points = _get_points_from_input(city_state, latitude, longitude, geocoding_provider)
    props = points.get("properties", {})
    # Use forecast zone and county zone IDs if present
    zone_url = props.get("forecastZone", "")
    zone_id = zone_url.split("/")[-1] if zone_url else None
    if not zone_id:
        return json.dumps({"alerts": [], "message": "No zone found for location"})
    data = get_alerts_by_zone([zone_id])
    return json.dumps(data, indent=2)


# ---------------------------------------------------------------------------
# Observations
# ---------------------------------------------------------------------------


@mcp.tool()
def get_latest_observations(
    city_state: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    geocoding_provider: str = "nominatim",
) -> str:
    """
    Get latest weather observations from the nearest station for a location.

    Provide EITHER city_state (e.g. "Phoenix, AZ") OR latitude and longitude.

    Args:
        city_state: "City, ST" or "City, State"
        latitude: Latitude (use with longitude)
        longitude: Longitude (use with latitude)
        geocoding_provider: "nominatim" or "open_meteo" when using city_state
    """
    points = _get_points_from_input(city_state, latitude, longitude, geocoding_provider)
    stations_url = points.get("properties", {}).get("observationStations")
    if not stations_url:
        return json.dumps({"error": "No observation stations URL"})
    stations_data = get_stations(stations_url)
    features = stations_data.get("features", [])
    if not features:
        return json.dumps({"error": "No stations found"})
    # Use first (closest) station
    station_id = features[0].get("properties", {}).get("stationIdentifier")
    if not station_id:
        return json.dumps({"error": "Could not determine station ID"})
    obs = get_station_observations_latest(station_id)
    return json.dumps(obs, indent=2)


@mcp.tool()
def get_station_observations(station_id: str) -> str:
    """
    Get latest observations from a specific NWS station by ID.

    Use get_location_info or get_latest_observations first to discover station IDs.

    Args:
        station_id: NWS station identifier (e.g. KORD, KDEN)
    """
    data = get_station_observations_latest(station_id)
    return json.dumps(data, indent=2)


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------


def main() -> None:
    """Run the MCP server with streaming HTTP transport."""
    mcp.run(transport="http", host="127.0.0.1", port=8020)


if __name__ == "__main__":
    main()
