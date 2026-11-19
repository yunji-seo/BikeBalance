"""Direct physical plans, coupled losses, heuristic certificates and small exact oracles."""
from dataclasses import replace
from itertools import combinations_with_replacement
from math import degrees

import numpy as np
import pytest

from bikebalance import service_optimize as service
from bikebalance.evaluate import Transfer, evaluate
from bikebalance.forecast import DemandPath, Forecast, Journey
from bikebalance.optimize import OptimizationResult, StageReport, optimize
from bikebalance.scenario import Scenario, Station
from bikebalance.simulation import replay, simulate


def network(stocks=(0, 2), capacities=None, budget=1):
    capacities = capacities or [2] * len(stocks)
    return Scenario(tuple(Station(chr(65+i), n, c, c//2, 0, degrees(i/6371))
                          for i, (n, c) in enumerate(zip(stocks, capacities))), budget)


def path(*trips):
    return DemandPath(60_000, tuple(Journey(*t) for t in trips))


def outgoing(station, count):
    return path(*[(station, None, i, i+1000) for i in range(count)])


def oracle(scenario, paths):
    """Enumerate direct transfer multisets without using the production plan validator."""
    n = len(scenario.stations)
    arcs = [(i, j) for i in range(n) for j in range(n) if i != j]
    best, feasible = None, {}
    for moved in range(scenario.budget + 1):
        for chosen in combinations_with_replacement(arcs, moved):
            donors, receivers = {i for i, _ in chosen}, {j for _, j in chosen}
            if donors & receivers:
                continue
            stock = [s.initial_bikes for s in scenario.stations]
            distance = 0
            for i, j in chosen:
                stock[i] -= 1
                stock[j] += 1
                distance += scenario.distance_mm[scenario.stations[i].station_id, scenario.stations[j].station_id]
            if any(y < 0 or y > s.usable_capacity for s, y in zip(scenario.stations, stock)):
                continue
            candidate = replace(scenario, stations=tuple(replace(s, initial_bikes=y)
                                for s, y in zip(scenario.stations, stock)))
            loss = sum(r.unmet_pickups + r.unmet_returns for p in paths
                       for r in replay(candidate, p).stations.values())
            value = (loss, distance)
            feasible[tuple(stock)] = min(feasible.get(tuple(stock), value), value)
            best = value if best is None else min(best, value)
    return best, feasible


def objective(result):
    return result.loss.total, result.plan.evaluation.bike_mm


def test_service_moves_past_half_full_and_beats_inventory():
    s = network((1, 1))
    paths = (outgoing("A", 2),)
    inventory = optimize(s)
    assert inventory.plan.transfers == ()
    assert service.score_plan(s, (), paths).mean_pickups == 1
    result = service.optimize_service(s, paths)
    assert result.plan.transfers == (Transfer("B", "A", 1),)
    assert objective(result) == oracle(s, paths)[0] == (0, 1_000_000)
    assert result.status == "local_optimum" and not result.global_optimal
    with pytest.raises(ValueError, match="ineligible"):
        evaluate(s, result.plan.transfers)


def test_inventory_and_service_are_equally_effective():
    s = network()
    paths = (outgoing("A", 1),)
    balanced = optimize(s).plan.transfers
    result = service.optimize_service(s, paths, initial_plans=(balanced,))
    assert service.score_plan(s, balanced, paths).total == result.loss.total == 0
    assert objective(result) == oracle(s, paths)[0]


@pytest.mark.parametrize("budget", [0, 1, 2])
def test_binding_budget_and_full_empty_stations(budget):
    s = network(budget=budget)
    paths = (outgoing("A", 2),)
    result = service.optimize_service(s, paths)
    assert result.loss.mean_pickups == 2-budget
    assert result.loss.mean_returns == 0
    assert result.plan.evaluation.bikes_moved == budget
    assert objective(result) == oracle(s, paths)[0]
    assert result.global_optimal == (budget == 0)


def test_zero_demand_and_distance_tie_prefers_no_action():
    s = network((0, 2), budget=2)
    result = service.optimize_service(s, (path(),), initial_plans=((Transfer("B", "A", 2),),))
    assert result.plan.transfers == ()
    assert result.global_optimal and result.status == "global_bound"


def test_distance_is_secondary_and_chosen_donor_is_nearest():
    s = network((1, 1, 1))
    paths = (outgoing("A", 2),)
    result = service.optimize_service(s, paths)
    assert result.plan.transfers == (Transfer("B", "A", 1),)
    assert objective(result) == oracle(s, paths)[0]


def test_fixed_stock_routing_reuses_certified_inventory_milp():
    s = Scenario(tuple(Station(k, b, 2, 1, 0, degrees(x/6371))
                       for k, b, x in zip("ABXY", [2, 2, 0, 0], [3, 8, 5, 0])), 2)
    # The warm start is feasible but unnecessarily long (10 km).
    warm = (Transfer("A", "X", 1), Transfer("B", "Y", 1))
    paths = (path(("X", None, 0, 1000), ("Y", None, 0, 1000)),)
    routed = service.optimize_service(s, paths, initial_plans=(warm,), max_iterations=0)
    assert objective(routed) == (0, 6_000_000)
    assert routed.plan.transfers == (Transfer("A", "Y", 1), Transfer("B", "X", 1))
    result = service.optimize_service(s, paths, initial_plans=(warm,))
    # Both bikes may now come from A, crossing its original half-capacity target.
    assert objective(result) == (0, 5_000_000)
    assert objective(result) == oracle(s, paths)[0]


def test_internal_failed_departure_cancels_return_and_couples_stock():
    s = network((0, 2))
    paths = (path(("A", "B", 0, 1000)),)
    original = service.score_plan(s, (), paths)
    assert (original.pickup_sum, original.return_sum) == (1, 0)
    result = service.optimize_service(s, paths)
    assert result.loss.total == 0
    # Moving C -> A alone can exchange a lost pickup for a lost return.
    three = network((0, 2, 1))
    score = service.score_plan(three, (Transfer("C", "A", 1),), paths)
    assert (score.pickup_sum, score.return_sum) == (0, 1)
    assert objective(service.optimize_service(three, paths)) == oracle(three, paths)[0]


def test_inbound_return_risk_and_carry_in_use_same_simulator():
    s = network((2, 0))
    paths = (path(("B", "A", -1000, 1000), (None, "A", -100, 500)),)
    result = service.optimize_service(s, paths)
    assert result.loss.mean_returns == 1 and result.loss.mean_pickups == 0
    assert objective(result) == oracle(s, paths)[0]
    after = service.after_rebalancing(s, result.plan.transfers)
    shared = simulate(after, paths)
    assert shared.network.loc["unmet_returns", "mean"] == result.loss.mean_returns


@pytest.mark.parametrize("records", [
    (Transfer("A", "A", 1),),
    (Transfer("Z", "A", 1),),
    (Transfer("A", "B", 0),),
    (Transfer("A", "B", -1),),
    (Transfer("A", "B", .5),),
    (Transfer("A", "B", True),),
    (Transfer("A", "B", 1), Transfer("B", "A", 1)),
    (Transfer("A", "B", 1), Transfer("B", "C", 1)),
    (Transfer("A", "B", 1), Transfer("A", "B", 1)),
    (Transfer("A", "C", 3),),
])
def test_invalid_physical_plans(records):
    with pytest.raises(ValueError):
        service.validate_rebalancing(network((1, 1, 0), budget=2), records)


def test_budget_conservation_capacity_and_original_targets():
    s = network((1, 1), budget=0)
    with pytest.raises(ValueError, match="budget"):
        service.validate_rebalancing(s, (Transfer("A", "B", 1),))
    changed = service.after_rebalancing(s.with_budget(1), (Transfer("B", "A", 1),))
    assert [x.initial_bikes for x in changed.stations] == [2, 0]
    assert [x.target for x in changed.stations] == [1, 1]
    assert sum(x.initial_bikes for x in changed.stations) == 2
    assert [x.initial_bikes for x in s.stations] == [1, 1]


@pytest.mark.parametrize("seed", range(6))
def test_random_small_search_against_exhaustive_and_local_neighborhood(seed):
    rng = np.random.default_rng(seed)
    s = network(tuple(int(x) for x in rng.integers(0, 3, 3)), budget=2)
    requests = []
    for i in range(7):
        origin, dest = rng.choice(["A", "B", "C", None], 2)
        if origin is None and dest is None:
            dest = "A"
        requests.append((origin, dest, i*100, i*100+250))
    paths = (path(*requests),)
    optimum, feasible = oracle(s, paths)
    result = service.optimize_service(s, paths)
    stock = tuple(r.final_bikes for r in result.plan.evaluation.stations)
    assert optimum <= objective(result) <= (service.score_plan(s, (), paths).total, 0)
    assert objective(result) == feasible[stock]
    assert result.status in {"local_optimum", "global_bound"}
    for neighbor, value in feasible.items():
        if sum(abs(a-b) for a, b in zip(stock, neighbor)) == 2:
            assert objective(result) <= value


def test_reproducible_seeded_paths_and_shuffled_stations():
    import pandas as pd
    f = Forecast(pd.Timestamp("2026-10-24T17:00Z"), ("A", "B"), (),
                 (outgoing("A", 3), outgoing("B", 1)), pd.DataFrame())
    s = network((1, 1))
    a = service.optimize_service(s, f.sample(20, 1125))
    b = service.optimize_service(replace(s, stations=tuple(reversed(s.stations))), f.sample(20, 1125))
    assert (a.plan, a.loss, a.status, a.inventories_evaluated) == (b.plan, b.loss, b.status, b.inventories_evaluated)


def test_held_out_demand_can_reverse_training_advantage():
    s = network((1, 1))
    result = service.optimize_service(s, (outgoing("A", 2),))
    evaluation = (outgoing("B", 2),)
    assert result.loss.total == 0
    assert service.score_plan(s, result.plan.transfers, evaluation).total == 2
    assert service.score_plan(s, (), evaluation).total == 1
    # Out-of-sample scoring never mutates the fitted plan.
    assert result.plan.transfers == (Transfer("B", "A", 1),)


@pytest.mark.parametrize("kwargs,status", [({"max_iterations": 0}, "iteration_limit"),
                                          ({"max_evaluations": 1}, "evaluation_limit")])
def test_search_limits_return_valid_incumbent(kwargs, status):
    s = network()
    r = service.optimize_service(s, (outgoing("A", 2),), **kwargs)
    assert r.status == status and not r.global_optimal and r.plan.transfers == ()
    assert service.validate_rebalancing(s, r.plan.transfers) == r.plan


@pytest.mark.parametrize("status", [1, 2, 4])
def test_routing_failure_never_certifies_partial_search(monkeypatch, status):
    original = service.optimize
    def broken(s, **kwargs):
        if s.budget == 0:
            return original(s, **kwargs)
        return OptimizationResult(1, 0, None, StageReport(status, "mock backend stop", issue="no certificate"), None)
    monkeypatch.setattr(service, "optimize", broken)
    result = service.optimize_service(network(), (outgoing("A", 2),))
    assert result.status == "routing_failure" and not result.global_optimal
    assert result.plan.transfers == ()
    assert "mock backend stop" in result.message


def test_simulation_failure_before_valid_candidate(monkeypatch):
    def broken(*args):
        raise RuntimeError("ledger failed")
    monkeypatch.setattr(service, "replay", broken)
    result = service.optimize_service(network(), (path(),))
    assert result.status == "simulation_failure" and result.plan is result.loss is None
    assert not result.global_optimal


def test_routing_exception_retains_last_feasible_candidate(monkeypatch):
    original = service.optimize
    def broken(s, **kwargs):
        if s.budget:
            raise RuntimeError("backend unavailable")
        return original(s, **kwargs)
    monkeypatch.setattr(service, "optimize", broken)
    result = service.optimize_service(network(), (outgoing("A", 2),))
    assert result.status == "routing_failure" and result.plan.transfers == ()
    assert result.message == "backend unavailable"


def test_simulation_failure_after_no_action_retains_its_score(monkeypatch):
    original = service.replay
    def broken(s, p):
        if s.stations[0].initial_bikes:
            raise RuntimeError("candidate replay failed")
        return original(s, p)
    monkeypatch.setattr(service, "replay", broken)
    result = service.optimize_service(network(), (outgoing("A", 2),))
    assert result.status == "simulation_failure" and result.plan.transfers == ()
    assert result.loss.total == 2


@pytest.mark.parametrize("paths", [(), (object(),), (outgoing("A", 1), DemandPath(1, ())),
                                   (outgoing("unknown", 1),)])
def test_invalid_demand(paths):
    with pytest.raises(ValueError):
        service.optimize_service(network(), paths)
