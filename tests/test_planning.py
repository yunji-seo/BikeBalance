"""Milestone 2 acceptance tests. Synthetic geometry is measured via production Haversine."""

from itertools import permutations, product
from math import degrees

import pandas as pd
import pytest

from bikebalance.baselines import greedy, no_action
from bikebalance.evaluate import Transfer, evaluate
from bikebalance.gbfs import load_snapshot
from bikebalance.scenario import Scenario, Station


def frame(ids, bikes, capacities, positions):
    return pd.DataFrame({
        "station_id": list(ids), "available_bikes": bikes, "usable_capacity": capacities,
        "lat": 0.0, "lon": [degrees(x / 6371) for x in positions],
    })


@pytest.fixture
def proposal_frame():
    return frame("ABC", [12, 2, 10], 16, [1, 0, 2])


def check_plan(scenario, plan):
    result = evaluate(scenario, plan)
    initial = sum(s.initial_bikes for s in scenario.stations)
    assert sum(s.final_bikes for s in result.stations) == initial
    assert [s.station_id for s in result.stations] == [s.station_id for s in scenario.stations]
    for row, station in zip(result.stations, scenario.stations, strict=True):
        assert 0 <= row.final_bikes <= station.usable_capacity
        assert row.residual == row.final_bikes - station.target
    assert result.bikes_moved == sum(t.bikes for t in plan) <= scenario.budget
    d0 = sum(abs(s.initial_bikes - s.target) for s in scenario.stations)
    assert result.total_deviation == sum(abs(s.residual) for s in result.stations)
    assert result.total_deviation == d0 - 2 * result.bikes_moved
    return result


@pytest.mark.parametrize("budget,plan,final,deviation,mm", [
    (6, (Transfer("A", "B", 4), Transfer("C", "B", 2)), [8, 8, 8], 0, 8_000_000),
    (3, (Transfer("A", "B", 3),), [9, 5, 10], 6, 3_000_000),
    (0, (), [12, 2, 10], 12, 0),
])
def test_proposal(proposal_frame, budget, plan, final, deviation, mm):
    scenario = Scenario.from_frame(proposal_frame, budget=budget)
    assert no_action(scenario) == ()
    baseline = check_plan(scenario, no_action(scenario))
    assert (baseline.total_deviation, baseline.bike_mm, baseline.bikes_moved) == (12, 0, 0)
    assert greedy(scenario) == plan
    result = check_plan(scenario, plan)
    assert [s.final_bikes for s in result.stations] == final
    assert (result.total_deviation, result.bike_mm, result.bike_km) == (deviation, mm, mm / 1e6)


def test_balanced(proposal_frame):
    scenario = Scenario.from_frame(proposal_frame, budget=5, targets={"A": 12, "B": 2, "C": 10})
    assert greedy(scenario) == no_action(scenario) == ()
    assert check_plan(scenario, ()).total_deviation == 0


@pytest.mark.parametrize("stocks,targets,residuals", [
    ([5, 0], {"A": 3, "B": 4}, [0, -2]),
    ([5, 0], {"A": 1, "B": 2}, [2, 0]),
])
def test_unreachable_targets(stocks, targets, residuals):
    scenario = Scenario.from_frame(frame("AB", stocks, 6, [0, 1]), targets=targets, budget=10)
    result = check_plan(scenario, greedy(scenario))
    assert [s.residual for s in result.stations] == residuals
    assert (result.bikes_moved, result.total_deviation, result.bike_km) == (2, 2, 2)


def test_four_station_matchings():
    scenario = Scenario.from_frame(frame("ABXY", [2, 2, 0, 0], 2, [3, 8, 5, 0]), budget=2)
    plan = greedy(scenario)
    assert plan == (Transfer("A", "X", 1), Transfer("B", "Y", 1))
    greedy_score = check_plan(scenario, plan)
    assert (greedy_score.total_deviation, greedy_score.bike_km) == (0, 10)
    # Every zero-deviation plan bijectively matches the two unit donors to receivers.
    alternatives = []
    for x, y in permutations(("X", "Y")):
        candidate = (Transfer("A", x, 1), Transfer("B", y, 1))
        score = check_plan(scenario, candidate)
        alternatives.append((score.total_deviation, score.bike_mm, candidate))
    assert min(alternatives) == (0, 6_000_000, (Transfer("A", "Y", 1), Transfer("B", "X", 1)))


def test_equal_distances_and_station_order():
    # ASCII upper-case IDs precede lower-case IDs in Unicode code-point order.
    rows = frame(["a", "Z", "x", "Y"], [2, 2, 0, 0], 2, [0, 0, 1, 1])
    original = Scenario.from_frame(rows, budget=2)
    expected = (Transfer("Z", "Y", 1), Transfer("a", "x", 1))
    for order in permutations(range(4)):
        scenario = Scenario.from_frame(rows.iloc[list(order)], budget=2)
        assert scenario == original
        assert greedy(scenario) == expected
        assert check_plan(scenario, expected).bike_mm == 2_000_000


def test_partial_edits_leave_previous_inputs_intact(proposal_frame):
    original = Scenario.from_frame(proposal_frame, budget=6, targets={"A": 10})
    changed = original.with_targets({"B": 0}).with_budget(2)
    proposal_frame.loc[0, "available_bikes"] = 0
    assert original.budget == 6 and changed.budget == 2
    assert [s.target for s in original.stations] == [10, 8, 8]
    assert [s.target for s in changed.stations] == [10, 0, 8]
    assert original.stations[0].initial_bikes == changed.stations[0].initial_bikes == 12


@pytest.mark.parametrize("value", [-1, 0.5, 3.0, True, None, "3"])
def test_invalid_budget(proposal_frame, value):
    with pytest.raises(ValueError, match="budget"):
        Scenario.from_frame(proposal_frame, budget=value)


@pytest.mark.parametrize("targets", [{"A": -1}, {"B": 1.5}, {"A": 17}, {"C": True},
                                     {"B": None}, {"missing": 1}, [("A", 2)]])
def test_invalid_target(proposal_frame, targets):
    with pytest.raises(ValueError):
        Scenario.from_frame(proposal_frame, budget=0, targets=targets)


@pytest.mark.parametrize("column,value", [
    ("available_bikes", -1), ("available_bikes", 17), ("available_bikes", 1.5),
    ("usable_capacity", 0), ("usable_capacity", None), ("usable_capacity", True),
    ("station_id", "B"), ("station_id", " "), ("station_id", 1),
    ("lat", float("nan")), ("lat", -91), ("lon", float("inf")), ("lon", 181),
])
def test_invalid_station(proposal_frame, column, value):
    rows = proposal_frame.astype(object)
    rows.loc[0, column] = value
    with pytest.raises(ValueError):
        Scenario.from_frame(rows, budget=1)


def test_missing_columns_and_empty_frame(proposal_frame):
    with pytest.raises(ValueError):
        Scenario.from_frame(proposal_frame.drop(columns=["lon"]), budget=1)
    with pytest.raises(ValueError):
        Scenario.from_frame(proposal_frame.iloc[:0], budget=1)


@pytest.mark.parametrize("plan,reason", [
    ([Transfer("A", "A", 1)], "self-transfer"),
    ([Transfer("A", "missing", 1)], "endpoint"),
    ([Transfer("missing", "B", 1)], "endpoint"),
    ([Transfer("A", "B", 0.5)], "integer"),
    ([Transfer("A", "B", True)], "integer"),
    ([Transfer("A", "B", -1)], "integer"),
    ([Transfer("A", "B", 0)], "positive"),
    ([Transfer("B", "A", 1)], "ineligible"),
    ([Transfer("A", "C", 1)], "ineligible"),
    ([Transfer("A", "B", 2), Transfer("A", "B", 3)], "overshoots"),
    ([Transfer("A", "B", 13)], "capacity"),
    ([("A", "B", 1)], "record"),
])
def test_corrupt_transfers(proposal_frame, plan, reason):
    scenario = Scenario.from_frame(proposal_frame, budget=20)
    with pytest.raises(ValueError, match=reason):
        evaluate(scenario, plan)


def test_recipient_overshoot_and_available_space():
    rows = frame("ABC", [5, 0, 5], [5, 3, 5], [0, 1, 2])
    scenario = Scenario.from_frame(rows, budget=6, targets={"A": 2, "B": 2, "C": 2})
    with pytest.raises(ValueError, match="B overshoots"):
        evaluate(scenario, [Transfer("A", "B", 2), Transfer("C", "B", 1)])
    with pytest.raises(ValueError, match="B final inventory"):
        evaluate(scenario, [Transfer("A", "B", 2), Transfer("C", "B", 2)])


def test_budget_relay_and_split_records(proposal_frame):
    scenario = Scenario.from_frame(proposal_frame, budget=3)
    with pytest.raises(ValueError, match="budget"):
        evaluate(scenario, [Transfer("A", "B", 2), Transfer("C", "B", 2)])
    with pytest.raises(ValueError, match="ineligible"):
        evaluate(scenario, [Transfer("A", "B", 2), Transfer("B", "C", 1)])
    split = [Transfer("A", "B", 1), Transfer("C", "B", 1), Transfer("A", "B", 1)]
    assert evaluate(scenario, reversed(split)) == check_plan(scenario, split)
    assert evaluate(scenario, split) == evaluate(scenario, [Transfer("A", "B", 2), Transfer("C", "B", 1)])


def test_haversine_geometry_and_rounding():
    # Non-equatorial quarter circumference, near-antimeridian neighbors, same point.
    rows = pd.DataFrame({
        "station_id": list("ABCD"), "available_bikes": 1, "usable_capacity": 2,
        "lat": [90, 0, 0, 0], "lon": [0, 179.999, -179.999, -179.999],
    })
    distances = Scenario.from_frame(rows, budget=1).distance_mm
    assert distances["A", "B"] == 10_007_543_398
    assert distances["B", "C"] == distances["C", "B"] == 222_390
    assert distances["C", "D"] == distances["B", "B"] == 0
    for mm, expected in [(1.49, 1), (2.5, 3), (3.51, 4)]:
        close = frame("AB", [2, 0], 2, [0, mm / 1_000_000])
        assert Scenario.from_frame(close, budget=1).distance_mm["A", "B"] == expected


@pytest.mark.parametrize("budget,moved,deviation", [(0, 0, 79), (12, 12, 55), (20, 14, 51)])
def test_archived_snapshot(budget, moved, deviation):
    rows = load_snapshot().stations
    scenario = Scenario.from_frame(rows, budget=budget)
    assert [s.target for s in scenario.stations] == rows.default_target.tolist()
    result = check_plan(scenario, greedy(scenario))
    assert (result.bikes_moved, result.total_deviation) == (moved, deviation)


def test_all_small_direct_plans_and_greedy_movement():
    # Exhaust all inventories for three capacity-2 stations with target 1,
    # all budgets 0..3, and all feasible direct plans, including partial plans.
    for stocks in product(range(3), repeat=3):
        stations = tuple(Station(k, b, 2, 1, 0, i) for i, (k, b) in enumerate(zip("ABC", stocks)))
        supply = sum(max(b - 1, 0) for b in stocks)
        demand = sum(max(1 - b, 0) for b in stocks)
        pairs = [(a, b) for a in range(3) for b in range(3) if stocks[a] > 1 > stocks[b]]
        for budget in range(4):
            scenario = Scenario(stations, budget)
            q_star = min(budget, supply, demand)
            assert check_plan(scenario, greedy(scenario)).bikes_moved == q_star
            for quantities in product(range(2), repeat=len(pairs)):
                used = [p for p, n in zip(pairs, quantities) if n]
                if len(used) > budget:
                    continue
                if len({a for a, b in used}) < len(used) or len({b for a, b in used}) < len(used):
                    continue
                plan = tuple(Transfer("ABC"[a], "ABC"[b], 1) for a, b in used)
                result = check_plan(scenario, plan)
                assert result.total_deviation == supply + demand - 2 * len(used)


def test_multi_bike_plans_with_two_donors_and_two_receivers():
    # Enumerate all four arc quantities independently, including split and partial moves.
    rows = frame("ABXY", [5, 4, 0, 2], 6, [3, 8, 5, 0])
    for budget in range(6):
        scenario = Scenario.from_frame(rows, budget=budget)
        expected_q = min(budget, 3, 4)
        assert check_plan(scenario, greedy(scenario)).bikes_moved == expected_q
        for ax, ay, bx, by in product(range(3), range(2), range(2), range(2)):
            q = ax + ay + bx + by
            if q > budget or ax + ay > 2 or bx + by > 1 or ax + bx > 3 or ay + by > 1:
                continue
            arcs = [("A", "X", ax), ("A", "Y", ay), ("B", "X", bx), ("B", "Y", by)]
            plan = tuple(Transfer(a, b, n) for a, b, n in arcs if n)
            score = check_plan(scenario, plan)
            assert score.total_deviation == 7 - 2 * q
            assert score.bike_mm == (2 * ax + 3 * ay + 3 * bx + 8 * by) * 1_000_000
