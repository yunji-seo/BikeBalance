"""Replay linked requests against fixed usable docks and summarize simulated risk."""
from dataclasses import dataclass
from math import sqrt

import pandas as pd

from .forecast import DemandPath
from .scenario import Scenario


@dataclass
class StationRun:
    remaining: int
    ever_empty: bool
    ever_full: bool
    pickups: int = 0
    returns: int = 0
    unmet_pickups: int = 0
    unmet_returns: int = 0


@dataclass
class Run:
    stations: dict[str, StationRun]
    carry_in: int
    inbound_presented: int
    outbound_served: int
    still_traveling: int
    undocked: int
    canceled_returns: int


def replay(scenario: Scenario, path: DemandPath) -> Run:
    """Process [0,horizon) with pickups first at ties, then stable path order."""
    caps = {s.station_id: s.usable_capacity for s in scenario.stations}
    rows = {s.station_id: StationRun(s.initial_bikes, s.initial_bikes == 0,
                                     s.initial_bikes == s.usable_capacity) for s in scenario.stations}
    events = []
    traveling = set()
    for i, j in enumerate(path.journeys):
        if any(k is not None and k not in rows for k in (j.origin, j.destination)):
            raise ValueError("path contains a station outside this scenario")
        if j.origin is not None and 0 <= j.pickup_ms < path.horizon_ms:
            events.append((j.pickup_ms, 0, i))
        if j.origin is not None and j.destination is not None and j.pickup_ms < 0 <= j.return_ms:
            traveling.add(i)
        if j.destination is not None and 0 <= j.return_ms < path.horizon_ms:
            events.append((j.return_ms, 1, i))
    carry = len(traveling)
    inbound = outbound = undocked = canceled = 0
    for _, is_return, i in sorted(events):
        trip = path.journeys[i]
        if not is_return:
            row = rows[trip.origin]
            row.pickups += 1
            if not row.remaining:
                row.unmet_pickups += 1
                continue
            row.remaining -= 1
            row.ever_empty |= row.remaining == 0
            if trip.destination is None:
                outbound += 1
            else:
                traveling.add(i)
        else:
            if trip.origin is None:
                inbound += 1
            elif i in traveling:
                traveling.remove(i)
            else:
                canceled += 1
                continue
            row = rows[trip.destination]
            row.returns += 1
            if row.remaining == caps[trip.destination]:
                row.unmet_returns += 1
                undocked += 1
                continue
            row.remaining += 1
            row.ever_full |= row.remaining == caps[trip.destination]

    initial = sum(s.initial_bikes for s in scenario.stations)
    final = sum(r.remaining for r in rows.values())
    if initial + carry + inbound != final + outbound + len(traveling) + undocked:
        raise RuntimeError("open-network inventory ledger did not reconcile")
    return Run(rows, carry, inbound, outbound, len(traveling), undocked, canceled)


@dataclass
class Risk:
    station: pd.DataFrame
    network: pd.DataFrame
    runs: pd.DataFrame


def simulate(scenario: Scenario, paths) -> Risk:
    """Equal-weight paths. Pass the same tuple for paired candidate comparisons."""
    details, totals = [], []
    horizon = None
    for index, path in enumerate(paths):
        if horizon is not None and horizon != path.horizon_ms:
            raise ValueError("all replications must have the same horizon")
        horizon = path.horizon_ms
        run = replay(scenario, path)
        for key, row in run.stations.items():
            details.append({"station_id": key, **vars(row)})
        totals.append({"replication": index, **{k: v for k, v in vars(run).items() if k != "stations"},
                       **{k: sum(getattr(s, k) for s in run.stations.values())
                          for k in ("pickups", "returns", "unmet_pickups", "unmet_returns", "remaining")}})
    if not totals:
        raise ValueError("at least one demand path is required")
    by_station = pd.DataFrame(details).groupby("station_id")
    station = by_station.mean().rename(columns={"ever_empty": "p_ever_empty", "ever_full": "p_ever_full"})
    for col in ("unmet_pickups", "unmet_returns", "remaining"):
        station[col + "_p05"] = by_station[col].quantile(.05, interpolation="lower")
        station[col + "_p95"] = by_station[col].quantile(.95, interpolation="higher")
    runs = pd.DataFrame(totals).set_index("replication")
    values = runs[["unmet_pickups", "unmet_returns", "remaining"]]
    network = pd.DataFrame({"mean": values.mean(), "p05": values.quantile(.05, interpolation="lower"),
                            "p95": values.quantile(.95, interpolation="higher"),
                            "mc_se": values.std(ddof=1) / sqrt(len(runs))})
    return Risk(station, network, runs)
