"""Real MILP solves against an integer oracle, plus controlled solver-status tests."""

from itertools import permutations, product
from math import degrees

import numpy as np
import pytest
from scipy.optimize import OptimizeResult

from bikebalance import optimize as solver
from bikebalance.baselines import greedy, no_action
from bikebalance.evaluate import Transfer, evaluate
from bikebalance.gbfs import load_snapshot
from bikebalance.scenario import Scenario, Station


def network(ids, stocks, capacities, targets, km, budget):
    rows = tuple(Station(key, b, c, t, 0, degrees(pos / 6371))
                 for key, b, c, t, pos in zip(ids, stocks, capacities, targets, km, strict=True))
    return Scenario(rows, budget)


def four_stations():
    return network("ABXY", [2, 2, 0, 0], [2]*4, [1]*4, [3, 8, 5, 0], 2)


def exhaustive_objective(case):
    """Try all small transfer matrices. Only the input distance coefficients are shared."""
    rows = case.stations
    arcs = [(i, j) for i, a in enumerate(rows) for j, b in enumerate(rows)
            if a.initial_bikes > a.target and b.initial_bikes < b.target]
    ranges = [range(min(case.budget, rows[i].initial_bikes - rows[i].target,
                        rows[j].target - rows[j].initial_bikes) + 1) for i, j in arcs]
    best = None
    for quantities in product(*ranges):
        if sum(quantities) > case.budget:
            continue
        stock = [s.initial_bikes for s in rows]
        cost = 0
        for (i, j), n in zip(arcs, quantities, strict=True):
            stock[i] -= n
            stock[j] += n
            cost += n * case.distance_mm[rows[i].station_id, rows[j].station_id]
        # In this direct graph, staying between initial and target stock also
        # enforces donor supply, receiver space, and physical capacity.
        if any(not min(s.initial_bikes, s.target) <= y <= max(s.initial_bikes, s.target)
               for s, y in zip(rows, stock, strict=True)):
            continue
        deviation = sum(abs(y - s.target) for s, y in zip(rows, stock, strict=True))
        if best is None or (deviation, cost) < best:
            best = (deviation, cost)
    return best


def check_optimum(case, *, enumerate_plans=True):
    result = solver.optimize(case)
    assert result.primary_optimal and result.distance_optimal
    score = evaluate(case, result.plan.transfers)
    assert score == result.plan.evaluation
    assert (score.bikes_moved, score.total_deviation) == (result.q_star, result.d_star)
    comparator = evaluate(case, greedy(case))
    assert score.total_deviation == comparator.total_deviation
    assert score.bike_mm <= comparator.bike_mm
    if result.q_star:
        for stage in (result.stage1, result.stage2):
            assert stage.status == 0 and stage.issue is None
            assert stage.message
        assert result.stage1.fun == -score.bikes_moved
        assert result.stage2.fun == score.bike_mm
    if enumerate_plans:
        assert (score.total_deviation, score.bike_mm) == exhaustive_objective(case)
    return result


@pytest.mark.parametrize("budget,deviation,moved,mm", [
    (6, 0, 6, 8_000_000), (3, 6, 3, 3_000_000), (0, 12, 0, 0),
])
def test_proposal(budget, deviation, moved, mm):
    case = network("ABC", [12, 2, 10], [16]*3, [8]*3, [1, 0, 2], budget)
    result = check_optimum(case)
    score = result.plan.evaluation
    assert (score.total_deviation, score.bikes_moved, score.bike_mm) == (deviation, moved, mm)


def test_four_station_optimum():
    case = four_stations()
    assert evaluate(case, greedy(case)).bike_mm == 10_000_000
    result = check_optimum(case)
    assert result.plan.evaluation.bike_mm == 6_000_000
    assert set(result.plan.transfers) == {Transfer("A", "Y", 1), Transfer("B", "X", 1)}


@pytest.mark.parametrize("stocks,caps,targets,final", [
    ([3, 0], [3, 2], [0, 2], [1, 2]),   # physical capacity binds
    ([5, 0], [6, 6], [3, 4], [3, 2]),   # total target exceeds stock
    ([5, 0], [6, 6], [1, 2], [3, 2]),   # total stock exceeds target
])
def test_residuals(stocks, caps, targets, final):
    case = network("AB", stocks, caps, targets, [0, 1], 10)
    result = check_optimum(case)
    assert [s.final_bikes for s in result.plan.evaluation.stations] == final


@pytest.mark.parametrize("stocks,budget", [([1, 1], 5), ([2, 2], 5), ([0, 0], 5), ([2, 0], 0)])
def test_analytic_optimum_never_calls_solver(monkeypatch, stocks, budget):
    monkeypatch.setattr(solver, "milp", lambda **kw: pytest.fail("unexpected solver call"))
    result = check_optimum(network("AB", stocks, [2]*2, [1]*2, [0, 1], budget))
    assert result.plan.transfers == () and result.stage1 is result.stage2 is None


def test_equal_optima_under_shuffled_order():
    tied = network("ABXY", [2, 2, 0, 0], [2]*4, [1]*4, [0, 0, 1, 1], 2)
    for rows in permutations(tied.stations):
        result = check_optimum(Scenario(rows, 2))
        assert result.plan.evaluation.bike_mm == 2_000_000


def test_exhaustive_inventory_and_budget_grid():
    # 81 inventory patterns times three budgets, with 0, 1 or 2 unit donors/receivers
    # and one-sided cases. The oracle also scores partial and empty plans.
    for stocks in product(range(3), repeat=4):
        for budget in (0, 1, 2):
            check_optimum(network("ABXY", stocks, [2]*4, [1]*4, [3, 8, 5, 0], budget))


@pytest.mark.parametrize("budget", range(6))
def test_multibike_oracle(budget):
    check_optimum(network("ABXY", [5, 4, 0, 2], [6]*4, [3]*4, [3, 8, 5, 0], budget))


@pytest.mark.parametrize("budget,moved,deviation,mm", [
    (12, 12, 55, 1_430_439), (20, 14, 51, 2_052_329),
])
def test_archived_cambridge(budget, moved, deviation, mm):
    case = Scenario.from_frame(load_snapshot().stations, budget=budget)
    assert evaluate(case, no_action(case)).total_deviation == 79
    score = check_optimum(case, enumerate_plans=False).plan.evaluation
    assert (score.bikes_moved, score.total_deviation, score.bike_mm) == (moved, deviation, mm)


# Arc order AX, AY, BX, BY. Both vectors balance the network.
LONG = [1, 0, 0, 1]
SHORT = [0, 1, 1, 0]


def reply(status, x=None, fun=None, **fields):
    return OptimizeResult(status=status, message=f"test solver status {status}",
                          x=x, fun=fun, **fields)


def scripted(monkeypatch, *replies):
    it = iter(replies)

    def run(**kwargs):
        assert kwargs["options"] == {"mip_rel_gap": 0.0, "time_limit": 2.0}
        assert all(kwargs["integrality"] == 1)
        response = next(it)  # an unexpected extra call fails the test
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(solver, "milp", run)
    result = solver.optimize(four_stations(), time_limit=2)
    assert next(it, None) is None
    return result


@pytest.mark.parametrize("x,fun,reason", [
    (None, None, "vector"), ([1], -1, "vector"), ([[1, 0, 0, 1]], -2, "vector"),
    ([np.nan, 0, 0, 1], -2, "nonfinite"), ([np.inf, 0, 0, 1], -2, "nonfinite"),
    ([-1, 0, 0, 1], 0, "negative"), ([0.5]*4, -2, "integrality"),
    ([2, 0, 0, 0], -2, "overshoots"), (LONG, None, "reported objective"),
    (LONG, np.nan, "reported objective"), (LONG, -1, "disagrees"),
    ([1, 0, 0, 0], -1, "analytical primary optimum"),
])
def test_bad_stage_one_outputs(monkeypatch, x, fun, reason):
    result = scripted(monkeypatch, reply(0, x, fun))
    assert reason in result.stage1.issue
    assert result.plan is None and not result.primary_optimal and not result.distance_optimal
    assert result.stage2 is None


def test_integrality_tolerance(monkeypatch):
    first = reply(0, [1 + 0.5e-6, 0, 0, 1], -2)
    result = scripted(monkeypatch, first, reply(0, SHORT, 6_000_000))
    assert result.stage1.candidate.transfers == (Transfer("A", "X", 1), Transfer("B", "Y", 1))
    assert result.distance_optimal


@pytest.mark.parametrize("x,fun,primary", [
    (None, None, False), ([1, 0, 0, 0], -1, False), (LONG, -2, True),
])
def test_stage_one_limit(monkeypatch, x, fun, primary):
    result = scripted(monkeypatch, reply(1, x, fun, mip_dual_bound=-2, mip_node_count=5))
    assert result.stage2 is None and not result.distance_optimal
    assert (result.plan is None) == (x is None)
    assert result.primary_optimal == primary
    assert (result.stage1.status, result.stage1.mip_dual_bound, result.stage1.mip_node_count) == (1, -2, 5)


@pytest.mark.parametrize("status", [2, 3, 4])
def test_failure_status_rejects_solver_vectors(monkeypatch, status):
    result = scripted(monkeypatch, reply(status, LONG, -2))
    assert result.stage1.status == status
    assert result.stage1.message == f"test solver status {status}"
    assert result.plan is None and result.stage2 is None
    if status == 2:
        assert "unexpected infeasibility" in result.stage1.issue


def test_solver_exception(monkeypatch):
    result = scripted(monkeypatch, RuntimeError("HiGHS test exception"))
    assert result.plan is None and result.stage1.status is None
    assert "HiGHS test exception" in result.stage1.message


@pytest.mark.parametrize("stage2,reason", [
    (reply(1), "vector"), (reply(2), "unexpected infeasibility"), (reply(4), "failed"),
    (reply(1, [1, 0, 0, 0], 2_000_000), "primary optimum"),
    (reply(0, SHORT, 6_000_001), "disagrees"), (reply(0, SHORT, np.inf), "nonfinite"),
])
def test_stage_two_failure_retains_stage_one(monkeypatch, stage2, reason):
    result = scripted(monkeypatch, reply(0, LONG, -2), stage2)
    assert result.plan == result.stage1.candidate
    assert result.primary_optimal and not result.distance_optimal
    assert result.stage2.status == stage2.status and reason in result.stage2.issue


@pytest.mark.parametrize("first,second,mm", [(LONG, SHORT, 6_000_000), (SHORT, LONG, 6_000_000)])
def test_stage_two_limit_retains_cheapest_validated_incumbent(monkeypatch, first, second, mm):
    cost = 6_000_000 if second == SHORT else 10_000_000
    result = scripted(monkeypatch, reply(0, first, -2),
                      reply(1, second, cost, mip_gap=0.5, mip_dual_bound=5_000_000))
    assert result.primary_optimal and not result.distance_optimal
    assert result.plan.evaluation.bike_mm == mm and result.stage2.mip_gap == 0.5


@pytest.mark.parametrize("second,reason", [
    (reply(0, SHORT, 6_000_000, mip_gap=0.01), "gap"),
    (reply(0, SHORT, 6_000_000, mip_dual_bound=5_999_999), "dual bound"),
    (reply(0, LONG, 10_000_000), "exceeds validated stage-one cost"),
])
def test_contradictory_proof(monkeypatch, second, reason):
    result = scripted(monkeypatch, reply(0, SHORT, -2), second)
    assert result.primary_optimal and not result.distance_optimal
    assert reason in result.stage2.issue and result.plan.evaluation.bike_mm == 6_000_000


def test_missing_result_attributes(monkeypatch):
    result = scripted(monkeypatch, OptimizeResult(status=1, message="time limit"))
    assert result.plan is None and result.stage1.mip_gap is None
    assert "vector" in result.stage1.issue


def test_integer_resolution_limits(monkeypatch):
    n = 2**54
    case = network("AB", [n, 0], [n, n], [0, n], [0, 1], n)
    result = solver.optimize(case)
    assert result.plan is None and result.stage1.status is None
    assert "numeric range" in result.stage1.issue

    # The quantities still fit in float64, but neighboring bike-mm costs do not.
    moves = 2**34
    case = network("AB", [moves, 0], [moves]*2, [0, moves], [0, 1], moves)
    replies = iter([reply(0, [moves], -moves), reply(0, [moves], float(moves * 1_000_000))])
    monkeypatch.setattr(solver, "milp", lambda **kw: next(replies))
    result = solver.optimize(case)
    assert result.primary_optimal and not result.distance_optimal
    assert "integer resolution" in result.stage2.issue


@pytest.mark.parametrize("limit", [0, -1, np.nan, np.inf, True])
def test_time_limit_argument(limit):
    with pytest.raises(ValueError, match="time_limit"):
        solver.optimize(four_stations(), time_limit=limit)
