"""Validate and score a sparse plan independently of the strategy that produced it."""

from collections.abc import Iterable
from dataclasses import dataclass

from .scenario import MM_PER_KM, Scenario, nonnegative_int


@dataclass(frozen=True)
class Transfer:
    origin: str
    destination: str
    bikes: int


@dataclass(frozen=True)
class StationResult:
    station_id: str
    initial_bikes: int
    target: int
    final_bikes: int

    @property
    def residual(self) -> int:
        """Signed final inventory minus target, in bikes."""
        return self.final_bikes - self.target


@dataclass(frozen=True)
class Evaluation:
    stations: tuple[StationResult, ...]
    total_deviation: int
    bikes_moved: int
    bike_mm: int

    @property
    def bike_km(self) -> float:
        """Display unit. Compare plans using the exact integer bike_mm field."""
        return self.bike_mm / MM_PER_KM


def evaluate(scenario: Scenario, transfers: Iterable[Transfer]) -> Evaluation:
    """Reconstruct stock and both objectives, or raise ValueError for an invalid plan."""
    stations = {s.station_id: s for s in scenario.stations}
    final = {key: s.initial_bikes for key, s in stations.items()}
    moved = bike_mm = 0
    for record in transfers:
        if not isinstance(record, Transfer):
            raise ValueError("expected a Transfer record")
        origin, destination = record.origin, record.destination
        for key in (origin, destination):
            if not isinstance(key, str) or key not in stations:
                raise ValueError(f"unknown transfer endpoint: {key!r}")
        if origin == destination:
            raise ValueError(f"self-transfer at {origin}")
        sender, receiver = stations[origin], stations[destination]
        if sender.initial_bikes <= sender.target or receiver.initial_bikes >= receiver.target:
            raise ValueError(f"ineligible transfer {origin} -> {destination}: expected surplus to deficit")
        quantity = nonnegative_int(record.bikes, "transfer quantity")
        if quantity == 0:
            raise ValueError("sparse transfer records require a positive quantity")
        final[origin] -= quantity
        final[destination] += quantity
        moved += quantity
        bike_mm += quantity * scenario.distance_mm[origin, destination]

    if moved > scenario.budget:
        raise ValueError(f"{moved} bikes exceed movement budget {scenario.budget}")
    results = []
    for station in scenario.stations:
        key = station.station_id
        stock = final[key]
        if not 0 <= stock <= station.usable_capacity:
            raise ValueError(f"{key} final inventory {stock} outside usable capacity bounds")
        low, high = sorted((station.initial_bikes, station.target))
        if not low <= stock <= high:
            raise ValueError(f"{key} overshoots target {station.target}")
        results.append(StationResult(key, station.initial_bikes, station.target, stock))
    if sum(final.values()) != sum(s.initial_bikes for s in scenario.stations):
        raise ValueError("total inventory is not conserved")
    deviation = sum(abs(s.residual) for s in results)
    starting_deviation = sum(abs(s.initial_bikes - s.target) for s in scenario.stations)
    if deviation != starting_deviation - 2 * moved:
        raise ValueError("final deviation is inconsistent with direct transfers")
    return Evaluation(tuple(results), deviation, moved, bike_mm)
