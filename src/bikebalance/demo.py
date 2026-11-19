"""Geographic inputs for the hand-checkable line examples."""

from math import degrees

import pandas as pd

from .scenario import EARTH_RADIUS_KM


def equator_frame(ids, bikes, capacity, positions_km):
    """Encode the example's line distances as equatorial arc lengths."""
    return pd.DataFrame({
        "station_id": ids, "name": [f"Station {key}" for key in ids],
        "available_bikes": bikes, "usable_capacity": capacity, "lat": 0.0,
        "lon": [degrees(km / EARTH_RADIUS_KM) for km in positions_km],
    })


def four_station_frame():
    return equator_frame(["A", "B", "X", "Y"], [2, 2, 0, 0], 2, [3, 8, 5, 0])
