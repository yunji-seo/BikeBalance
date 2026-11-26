"""Versioned target/budget recipes bound to the exact loaded station state."""
from dataclasses import asdict
import json

from .scenario import Scenario, Station


def dumps(scenario):
    return json.dumps(dict(schema_version=1, distance="haversine_6371km_nearest_mm",
                           budget=scenario.budget, stations=[asdict(s) for s in scenario.stations]), indent=2)


def loads(payload, current):
    """Reject stale/wrong-network recipes instead of silently substituting stock."""
    try:
        doc = json.loads(payload)
        if doc["schema_version"] != 1 or doc["distance"] != "haversine_6371km_nearest_mm":
            raise ValueError("unsupported scenario format or distance convention")
        saved = Scenario(tuple(Station(**row) for row in doc["stations"]), doc["budget"])
        def physical(scenario):
            return [{k: v for k, v in asdict(s).items() if k != "target"} for s in scenario.stations]
        if physical(saved) != physical(current):
            raise ValueError("recipe belongs to a different snapshot or station network")
        return saved
    except (KeyError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"invalid scenario recipe: {exc}") from exc
