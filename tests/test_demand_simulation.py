"""Linked events, accounting, reproducibility and the interpretation of hitting a bound."""
from itertools import product

import pandas as pd
import pytest

from bikebalance.forecast import DemandPath, Journey
from bikebalance.scenario import Scenario, Station
from bikebalance.simulation import replay, simulate


def scenario(a, b):
    return Scenario((Station("A", a, 2, 1, 0, 0), Station("B", b, 2, 1, 0, 0)), 0)


def test_blocked_departure_cancels_its_own_return():
    run = replay(scenario(0, 0), DemandPath(10, (Journey("A", "B", 0, 5),)))
    assert run.stations["A"].unmet_pickups == 1
    assert run.stations["B"].returns == run.stations["B"].remaining == 0
    assert run.canceled_returns == 1


def test_boundary_failed_dock_and_carry_in():
    path = DemandPath(30, (Journey("B", "A", -10, 0), Journey("B", None, 2, 32),
                           Journey(None, "A", 1, 5), Journey("A", "B", 8, 30)))
    run = replay(scenario(1, 1), path)
    assert (run.carry_in, run.inbound_presented, run.outbound_served) == (1, 1, 1)
    assert (run.undocked, run.still_traveling, run.canceled_returns) == (1, 1, 0)
    a = run.stations["A"]
    assert (a.remaining, a.unmet_returns, a.returns, a.pickups) == (1, 1, 2, 1)
    assert run.stations["B"].remaining == 0


def test_start_inclusive_end_exclusive_and_pickup_first():
    path = DemandPath(10, (Journey(None, "A", -5, 0), Journey("A", None, 0, 5),
                           Journey("A", None, 10, 11), Journey(None, "B", 1, 10)))
    a = replay(scenario(0, 2), path).stations["A"]
    assert (a.remaining, a.unmet_pickups, a.pickups, a.returns) == (1, 1, 1, 1)
    assert replay(scenario(0, 2), path).stations["B"].returns == 0


def test_internal_trip_spanning_entire_horizon_stays_in_transit():
    run = replay(scenario(0, 0), DemandPath(10, (Journey("A", "B", -1, 10),)))
    assert (run.carry_in, run.still_traveling, run.canceled_returns) == (1, 1, 0)
    assert all(row.pickups == row.returns == 0 for row in run.stations.values())


def test_simultaneous_pickups_use_stable_order_and_keep_trip_identity():
    path = DemandPath(20, (Journey("A", "A", 3, 15), Journey("A", "B", 3, 7)))
    run = replay(scenario(1, 0), path)
    assert [run.stations[key].remaining for key in "AB"] == [1, 0]
    assert run.canceled_returns == 1


def test_zero_requests_and_initial_extremes():
    r = simulate(scenario(0, 2), (DemandPath(10, ()),) * 3)
    assert r.station.p_ever_empty.to_list() == [1, 0]
    assert r.station.p_ever_full.to_list() == [0, 1]
    assert r.network.loc["unmet_pickups", "mean"] == r.network.loc["unmet_returns", "mean"] == 0
    assert r.station.remaining.to_list() == [0, 2]
    assert r.network.loc["remaining", "mc_se"] == 0


@pytest.mark.parametrize("a,b", product(range(3), repeat=2))
def test_network_and_station_request_identities(a, b):
    s = scenario(a, b)
    path = DemandPath(12, (Journey("B", "A", -2, 1), Journey("A", "B", 2, 4),
                           Journey("A", "B", 3, 8), Journey(None, "B", 5, 8),
                           Journey("B", None, 7, 12), Journey("A", "B", 10, 13)))
    r = replay(s, path)
    for source in s.stations:
        row = r.stations[source.station_id]
        assert 0 <= row.remaining <= source.usable_capacity
        assert row.remaining == (source.initial_bikes - row.pickups + row.unmet_pickups
                                 + row.returns - row.unmet_returns)
    assert sum(x.returns for x in r.stations.values()) + r.canceled_returns == 4
    assert sum(x.pickups for x in r.stations.values()) == 4
    assert (a + b + r.carry_in + r.inbound_presented
            == sum(x.remaining for x in r.stations.values()) + r.outbound_served + r.still_traveling + r.undocked)


def test_means_probabilities_and_joint_network_uncertainty():
    s = scenario(1, 1)
    busy = DemandPath(20, tuple(Journey("A", None, i, i+2) for i in range(3)))
    result = simulate(s, [DemandPath(20, ()), busy])
    a = result.station.loc["A"]
    assert (a.unmet_pickups, a.p_ever_empty, a.remaining) == (1, .5, .5)
    assert (a.unmet_pickups_p05, a.unmet_pickups_p95) == (0, 2)
    assert result.network.loc["unmet_pickups"].to_list() == [1, 0, 2, 1]
    assert pd.isna(simulate(s, [busy]).network.loc["remaining", "mc_se"])


@pytest.mark.parametrize("args", [(None, None, 0, 1), ("", "B", 0, 1), ("A", "B", 1, 1),
                                   ("A", "B", 1.5, 2), ("A", "B", True, 2)])
def test_invalid_journeys(args):
    with pytest.raises(ValueError):
        Journey(*args)


def test_invalid_paths():
    with pytest.raises(ValueError):
        replay(scenario(0, 1), DemandPath(10, (Journey(None, "C", -1, 1),)))
    with pytest.raises(ValueError):
        simulate(scenario(0, 0), [])
    with pytest.raises(ValueError):
        simulate(scenario(0, 0), [DemandPath(5, ()), DemandPath(10, ())])
    with pytest.raises(ValueError):
        DemandPath(0, ())
