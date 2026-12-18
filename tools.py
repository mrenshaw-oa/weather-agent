"""
tools.py - The tools our agent is allowed to call.

Each tool is just a regular Python function that returns a plain dictionary.
At the bottom of this file, we pair each function with a JSON Schema describing
its name, purpose, and parameters so Claude or Gemini knows how to call it.
"""

from __future__ import annotations

import requests

# Open-Meteo is a free, reliable weather & geocoding API that needs no API key.
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
HTTP_TIMEOUT = 10

# Standard WMO weather interpretation codes returned by Open-Meteo.
WMO_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Foggy",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snowfall",
    73: "Moderate snowfall",
    75: "Heavy snowfall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


def _geocode(city: str) -> dict | None:
    """Internal helper: look up a city name and return its best geocoding match."""
    response = requests.get(
        GEOCODE_URL,
        params={"name": city.strip(), "count": 1, "language": "en", "format": "json"},
        timeout=HTTP_TIMEOUT,
    )
    response.raise_for_status()
    results = response.json().get("results")
    return results[0] if results else None


# ---------------------------------------------------------------------------
# Tool 1: Validate a city name
# ---------------------------------------------------------------------------
def validate_city(city: str) -> dict:
    """Check whether a city name exists and return its normalized details."""
    if not city or not city.strip():
        return {"valid": False, "error": "City name cannot be empty."}

    match = _geocode(city)
    if not match:
        return {"valid": False, "error": f"Could not find a city named '{city}'."}

    return {
        "valid": True,
        "city": match["name"],
        "region": match.get("admin1", ""),
        "country": match.get("country", ""),
        "latitude": match["latitude"],
        "longitude": match["longitude"],
    }


# ---------------------------------------------------------------------------
# Tool 2: Fetch current weather for a city
# ---------------------------------------------------------------------------
def get_weather(city: str) -> dict:
    """Fetch the current temperature (int, Celsius) and short description for a city."""
    match = _geocode(city)
    if not match:
        return {"error": f"Could not find weather for unknown city '{city}'."}

    response = requests.get(
        WEATHER_URL,
        params={
            "latitude": match["latitude"],
            "longitude": match["longitude"],
            "current": "temperature_2m,weather_code",
            "temperature_unit": "celsius",
        },
        timeout=HTTP_TIMEOUT,
    )
    response.raise_for_status()
    current = response.json()["current"]

    temp_c = round(current["temperature_2m"])
    description = WMO_CODES.get(current["weather_code"], "Unknown conditions")

    return {
        "city": match["name"],
        "country": match.get("country", ""),
        "temperature": int(temp_c),
        "unit": "C",
        "description": description,
    }


# ---------------------------------------------------------------------------
# Tool 3: Convert temperature between Celsius and Fahrenheit
# ---------------------------------------------------------------------------
def convert_temperature(temperature: float, from_unit: str, to_unit: str) -> dict:
    """Convert a temperature between Celsius ('C') and Fahrenheit ('F')."""
    src = from_unit.strip().upper()[:1]  # accepts "C", "c", "Celsius", etc.
    dst = to_unit.strip().upper()[:1]

    if src not in ("C", "F") or dst not in ("C", "F"):
        return {"error": f"Unsupported units: from '{from_unit}' to '{to_unit}'. Use C or F."}

    if src == dst:
        converted = temperature
    elif src == "C" and dst == "F":
        converted = (temperature * 9 / 5) + 32
    else:
        converted = (temperature - 32) * 5 / 9

    return {
        "temperature": round(converted),
        "unit": dst,
    }


# ---------------------------------------------------------------------------
# Tool Registry & Provider-Agnostic Schemas
# ---------------------------------------------------------------------------
# Maps the tool name the LLM requests -> the actual Python function to run.
TOOL_FUNCTIONS = {
    "validate_city": validate_city,
    "get_weather": get_weather,
    "convert_temperature": convert_temperature,
}

# Standard JSON Schema definitions shared by both Claude and Gemini.
TOOL_SCHEMAS = [
    {
        "name": "validate_city",
        "description": "Validate that a city name exists and return its normalized name, region, and country.",
        "parameters": {
            "type": "object",
            "properties": {
                "city": {
                    "type": "string",
                    "description": "The city name to validate, e.g. 'London' or 'Austin'.",
                }
            },
            "required": ["city"],
        },
    },
    {
        "name": "get_weather",
        "description": "Get the current temperature (as an integer in Celsius) and a short weather description for a city.",
        "parameters": {
            "type": "object",
            "properties": {
                "city": {
                    "type": "string",
                    "description": "The city name to fetch weather for, e.g. 'London'.",
                }
            },
            "required": ["city"],
        },
    },
    {
        "name": "convert_temperature",
        "description": "Convert a temperature value between Celsius (C) and Fahrenheit (F).",
        "parameters": {
            "type": "object",
            "properties": {
                "temperature": {
                    "type": "number",
                    "description": "The numeric temperature to convert.",
                },
                "from_unit": {
                    "type": "string",
                    "enum": ["C", "F"],
                    "description": "The starting unit: 'C' or 'F'.",
                },
                "to_unit": {
                    "type": "string",
                    "enum": ["C", "F"],
                    "description": "The target unit: 'C' or 'F'.",
                },
            },
            "required": ["temperature", "from_unit", "to_unit"],
        },
    },
]


def execute_tool(name: str, args: dict) -> dict:
    """Look up a tool by name, run it safely, and always return a dict."""
    func = TOOL_FUNCTIONS.get(name)
    if not func:
        return {"error": f"Unknown tool: '{name}'."}

    try:
        return func(**args)
    except Exception as exc:
        # Returning errors as data lets the agent recover or explain the issue gracefully.
        return {"error": f"Tool '{name}' failed: {exc}"}
