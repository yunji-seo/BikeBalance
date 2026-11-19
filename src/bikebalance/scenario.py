"""Validated, immutable inputs shared by rebalancing strategies."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from itertools import combinations
import math
from numbers import Integral, Real
from types import MappingProxyType

import pandas as pd


EARTH_RADIUS_KM = 6371
MM_PER_KM = 1_000_000


def nonnegative_int(value: object, label: str) -> int:
    """Accept integer scalars, including pandas/NumPy integers, without truncation."""
    if isinstance(value, bool) or not isinstance(value, Integral) or value < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return int(value)


@dataclass(frozen=True)
class Station:
    station_id: str
    initial_bikes: int
    usable_capacity: int
    target: int
    lat: float
    lon: float

    def __post_init__(self):
        if not isinstance(self.station_id, str) or not self.station_id.strip():
            raise ValueError("station_id must be a nonempty string")
        for name in ("initial_bikes", "usable_capacity", "target"):
            value = nonnegative_int(getattr(self, name), f"{self.station_id} {name}")
            object.__setattr__(self, name, value)
        if self.usable_capacity == 0:
            raise ValueError(f"{self.station_id} has zero usable capacity")
        if max(self.target, self.initial_bikes) > self.usable_capacity:
            raise ValueError(f"{self.station_id} target or starting stock exceeds usable capacity")
        for name, limit in (("lat", 90), ("lon", 180)):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, Real) or not -limit <= value <= limit:
                raise ValueError(f"{self.station_id} {name} must be within [-{limit}, {limit}]")
            object.__setattr__(self, name, float(value))

    @property
    def surplus(self) -> int:
        return max(0, self.initial_bikes - self.target)

    @property
    def deficit(self) -> int:
        return max(0, self.target - self.initial_bikes)


def _haversine_mm(a: Station, b: Station) -> int:
    lat_a, lat_b = math.radians(a.lat), math.radians(b.lat)
    half_lon = math.radians(b.lon - a.lon) / 2
    h = (math.sin((lat_b - lat_a) / 2) ** 2
         + math.cos(lat_a) * math.cos(lat_b) * math.sin(half_lon) ** 2)
    angle = 2 * math.asin(math.sqrt(min(1.0, h)))
    return math.floor(EARTH_RADIUS_KM * MM_PER_KM * angle + 0.5)


@dataclass(frozen=True)
class Scenario:
    stations: tuple[Station, ...]
    budget: int
    distance_mm: Mapping[tuple[str, str], int] = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        stations = tuple(sorted(self.stations, key=lambda s: s.station_id))
        if not stations or len({s.station_id for s in stations}) != len(stations):
            raise ValueError("a scenario needs nonempty stations with unique IDs")
        object.__setattr__(self, "stations", stations)
        object.__setattr__(self, "budget", nonnegative_int(self.budget, "movement budget"))
        distances = {(s.station_id, s.station_id): 0 for s in stations}
        for a, b in combinations(stations, 2):
            distance = _haversine_mm(a, b)
            distances[a.station_id, b.station_id] = distances[b.station_id, a.station_id] = distance
        object.__setattr__(self, "distance_mm", MappingProxyType(distances))

    @classmethod
    def from_frame(
        cls, frame: pd.DataFrame, *, budget: int, targets: Mapping[str, int] | None = None
    ) -> "Scenario":
        """Build from Snapshot.stations. Unspecified targets default to floor-half."""
        columns = ["station_id", "available_bikes", "usable_capacity", "lat", "lon"]
        missing = set(columns).difference(frame.columns)
        if missing or not frame.columns.is_unique:
            raise ValueError(f"expected unique normalized columns {columns}; missing {sorted(missing)}")
        stations = []
        for key, bikes, capacity, lat, lon in frame[columns].itertuples(index=False, name=None):
            capacity = nonnegative_int(capacity, f"{key} usable_capacity")
            stations.append(Station(key, bikes, capacity, capacity // 2, lat, lon))
        scenario = cls(tuple(stations), budget)
        return scenario if targets is None else scenario.with_targets(targets)

    def with_targets(self, targets: Mapping[str, int]) -> "Scenario":
        """Return an edited copy, preserving targets for all omitted IDs."""
        if not isinstance(targets, Mapping):
            raise ValueError("targets must map station IDs to integer inventory targets")
        unknown = set(targets).difference(s.station_id for s in self.stations)
        if unknown:
            raise ValueError(f"unknown station IDs in targets: {unknown}")
        stations = tuple(replace(s, target=targets.get(s.station_id, s.target))
                         for s in self.stations)
        return replace(self, stations=stations)

    def with_budget(self, budget: int) -> "Scenario":
        """Return the same station inputs with a new validated movement limit."""
        return replace(self, budget=budget)

    def eligible_pairs(self) -> Iterator[tuple[str, str]]:
        """Yield every initial donor-to-receiver pair in station-ID order."""
        donors = [s.station_id for s in self.stations if s.surplus]
        receivers = [s.station_id for s in self.stations if s.deficit]
        for origin in donors:
            for destination in receivers:
                yield origin, destination
