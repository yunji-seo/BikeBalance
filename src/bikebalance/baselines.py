"""Reference strategies for a common scenario and transfer representation."""

from .evaluate import Transfer
from .scenario import Scenario


def no_action(scenario: Scenario) -> tuple[Transfer, ...]:
    """Leave all inventories at their starting values."""
    return ()


def greedy(scenario: Scenario) -> tuple[Transfer, ...]:
    """Fill the shortest eligible pair first, breaking ties by origin then destination."""
    supply = {s.station_id: s.surplus for s in scenario.stations}
    demand = {s.station_id: s.deficit for s in scenario.stations}
    remaining = scenario.budget
    pairs = sorted(scenario.eligible_pairs(), key=lambda pair: (scenario.distance_mm[pair], *pair))
    transfers = []
    for origin, destination in pairs:
        if remaining == 0:
            break
        bikes = min(supply[origin], demand[destination], remaining)
        if bikes:
            transfers.append(Transfer(origin, destination, bikes))
            supply[origin] -= bikes
            demand[destination] -= bikes
            remaining -= bikes
    return tuple(transfers)
