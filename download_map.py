"""Download the real street data used by the city shortest-path project."""

import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_DIR = Path(__file__).resolve().parent
MAP_FILE = BASE_DIR / "data" / "salt_lake_city.json"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# Small downtown area: south, west, north, east. This is not the whole city.
BOUNDS = (40.750, -111.900, 40.770, -111.875)
ROAD_TYPES = [
    "primary", "primary_link", "secondary", "secondary_link",
    "tertiary", "tertiary_link", "residential", "unclassified",
    "living_street", "service"
]


def download_map():
    """AI assisted with the Overpass query and implementation."""
    road_filter = "|".join(ROAD_TYPES)
    south, west, north, east = BOUNDS
    query = f"""
    [out:json][timeout:30];
    way["highway"~"^({road_filter})$"]
       ["access"!~"^(no|private)$"]
       ["vehicle"!~"^(no|private)$"]
       ["motor_vehicle"!~"^(no|private)$"]
       ({south},{west},{north},{east});
    (._;>;);
    out body;
    """
    request = Request(
        OVERPASS_URL,
        data=urlencode({"data": query}).encode("utf-8"),
        headers={"User-Agent": "CMPT306ShortestPath/0.1 (student project)"}
    )
    with urlopen(request, timeout=60) as response:
        data = json.load(response)

    if data.get("remark") or not data.get("elements"):
        raise ValueError("The server did not return a complete street dataset.")

    data["project_bounds"] = list(BOUNDS)
    data["project_area"] = "Downtown Salt Lake City, Utah"
    data["project_source"] = OVERPASS_URL
    data["project_license"] = "https://www.openstreetmap.org/copyright"
    MAP_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(MAP_FILE, "w", encoding="utf-8") as file:
        json.dump(data, file)
    print("Saved real OpenStreetMap data to", MAP_FILE)


if __name__ == "__main__":
    if MAP_FILE.exists():
        print("Using the existing map:", MAP_FILE)
        print("Move the cached file aside before downloading a different area.")
    else:
        download_map()
