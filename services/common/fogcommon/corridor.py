import functools
import json
import os


@functools.lru_cache(maxsize=1)
def load() -> dict:
    path = os.environ.get("CORRIDOR_FILE") or os.path.join(os.path.dirname(__file__), "corridor.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def point_for(station: str):
    return load()["station_point"].get(station)


def points() -> list:
    return load()["points"]


def point_name(point_id: str) -> str:
    for p in points():
        if p["point_id"] == point_id:
            return p["name"]
    return point_id
