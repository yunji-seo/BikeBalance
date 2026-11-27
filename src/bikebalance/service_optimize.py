"""Lexicographic local search on the full coupled simulation of fixed demand paths."""
from dataclasses import dataclass, replace
from math import isfinite
from numbers import Real
from time import perf_counter

from .evaluate import Transfer, evaluate
from .forecast import DemandPath
from .optimize import Candidate, optimize
from .scenario import Scenario, nonnegative_int
from .simulation import replay


def validate_rebalancing(scenario: Scenario, transfers) -> Candidate:
    """Validate direct net-donor/net-receiver moves, independent of half-full targets.

    Reconstruct the destination inventory, then reuse evaluate() with that vector
    as routing targets. A station that both sends and receives necessarily violates
    those direct-transfer eligibility checks. The returned deviation is to routing
    targets, so it is zero for a valid plan.
    """
    records = tuple(transfers)
    final = {s.station_id: s.initial_bikes for s in scenario.stations}
    pairs = set()
    for record in records:
        if not isinstance(record, Transfer):
            raise ValueError("expected Transfer records")
        if record.origin not in final or record.destination not in final:
            raise ValueError("unknown transfer endpoint")
        pair = (record.origin, record.destination)
        if pair in pairs:
            raise ValueError("combine duplicate transfer pairs")
        pairs.add(pair)
        quantity = nonnegative_int(record.bikes, "transfer quantity")
        final[record.origin] -= quantity
        final[record.destination] += quantity
    score = evaluate(scenario.with_targets(final), records)
    return Candidate(records, score)


def after_rebalancing(scenario: Scenario, transfers) -> Scenario:
    """Return validated post-move stock, retaining the original display targets."""
    checked = validate_rebalancing(scenario, transfers)
    final = {s.station_id: s.final_bikes for s in checked.evaluation.stations}
    return replace(scenario, stations=tuple(replace(s, initial_bikes=final[s.station_id])
                                            for s in scenario.stations))


@dataclass(frozen=True)
class ServiceLoss:
    """Exact integer sums over equally weighted paths; divide by path_count for means."""
    pickup_sum: int
    return_sum: int
    path_count: int

    @property
    def total(self):
        return self.pickup_sum + self.return_sum

    @property
    def mean_pickups(self):
        return self.pickup_sum / self.path_count

    @property
    def mean_returns(self):
        return self.return_sum / self.path_count


def _fixed_paths(scenario, paths):
    fixed = tuple(paths)
    if not fixed or not all(isinstance(p, DemandPath) for p in fixed):
        raise ValueError("supply at least one DemandPath")
    if len({p.horizon_ms for p in fixed}) != 1:
        raise ValueError("all paths must have the same horizon")
    ids = {s.station_id for s in scenario.stations}
    if any(key is not None and key not in ids for p in fixed for j in p.journeys
           for key in (j.origin, j.destination)):
        raise ValueError("demand path has an unknown station")
    return fixed


def _loss(scenario, paths):
    pickups = returns = 0
    for path in paths:
        run = replay(scenario, path)
        pickups += sum(s.unmet_pickups for s in run.stations.values())
        returns += sum(s.unmet_returns for s in run.stations.values())
    return ServiceLoss(pickups, returns, len(paths))


def score_plan(scenario: Scenario, transfers, paths) -> ServiceLoss:
    """Independent plan assessment on optimization or held-out paths."""
    fixed = _fixed_paths(scenario, paths)
    return _loss(after_rebalancing(scenario, transfers), fixed)


@dataclass(frozen=True)
class ServiceOptimization:
    plan: Candidate | None
    loss: ServiceLoss | None
    status: str
    message: str
    iterations: int
    inventories_evaluated: int
    routing_calls: int
    elapsed_seconds: float
    global_optimal: bool = False


class _SearchStop(Exception):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def optimize_service(
    scenario: Scenario, paths, *, initial_plans=(), max_iterations=30,
    max_evaluations=10_000, routing_time_limit=2.0, time_limit=None,
) -> ServiceOptimization:
    """Best-improvement one-bike search using fixed, equally weighted network paths.

    Each candidate y satisfies sum(y)=sum(b), 0<=y<=capacity and
    sum(max(y-b,0))<=budget. Its service objective is the exact total of pickup
    and return failures. Distance breaks exact service ties. initial_plans are
    optional feasible warm starts; No Action is always considered.

    A complete final neighborhood certifies only a one-bike local optimum.
    Budget zero, or zero loss at zero distance, allows a global certificate.
    Limits and backend failures return the best fully validated incumbent.
    Optional wall time is checked between evaluations/routing calls, after first
    assessing No Action. An active simulation or bounded routing call may finish
    after this soft deadline. None preserves the original unlimited behavior.
    """
    max_iterations = nonnegative_int(max_iterations, "max_iterations")
    max_evaluations = nonnegative_int(max_evaluations, "max_evaluations")
    if max_evaluations == 0:
        raise ValueError("max_evaluations must be positive")
    if time_limit is not None and (isinstance(time_limit, bool) or not isinstance(time_limit, Real)
                                   or not isfinite(time_limit) or time_limit <= 0):
        raise ValueError("time_limit must be finite and positive")
    # Let the established optimizer validate its time-limit option, even at B=0.
    optimize(scenario.with_budget(0), time_limit=routing_time_limit)
    fixed = _fixed_paths(scenario, paths)
    starts = [validate_rebalancing(scenario, ())]
    starts.extend(validate_rebalancing(scenario, plan) for plan in initial_plans)
    initial = tuple(s.initial_bikes for s in scenario.stations)
    capacities = tuple(s.usable_capacity for s in scenario.stations)
    ids = tuple(s.station_id for s in scenario.stations)
    losses, routes = {}, {initial: starts[0]}
    best_plan = best_loss = None
    best_stock = initial
    iterations = routing_calls = 0
    started = perf_counter()

    def check_time():
        if best_plan is not None and time_limit is not None and perf_counter() - started >= time_limit:
            raise _SearchStop("time_limit", "wall-time limit reached; best validated incumbent returned")

    def result(status, message, *, certified=False):
        return ServiceOptimization(best_plan, best_loss, status, message, iterations,
                                   len(losses), routing_calls, perf_counter() - started, certified)

    def assess(stock):
        if stock not in losses:
            if len(losses) >= max_evaluations:
                raise _SearchStop("evaluation_limit", "inventory evaluation limit reached")
            candidate = replace(scenario, stations=tuple(replace(s, initial_bikes=n)
                                for s, n in zip(scenario.stations, stock, strict=True)))
            try:
                losses[stock] = _loss(candidate, fixed)
            except (ValueError, RuntimeError, OverflowError) as exc:
                raise _SearchStop("simulation_failure", str(exc)) from exc
        return losses[stock]

    def route(stock):
        nonlocal routing_calls
        if stock not in routes:
            check_time()
            routing_calls += 1
            target = scenario.with_targets(dict(zip(ids, stock, strict=True)))
            try:
                routed = optimize(target, time_limit=routing_time_limit)
            except (ValueError, RuntimeError, OverflowError) as exc:
                raise _SearchStop("routing_failure", str(exc)) from exc
            if not routed.distance_optimal:
                stage = routed.stage2 or routed.stage1
                detail = "missing certified plan" if stage is None else f"{stage.message}; {stage.issue}"
                raise _SearchStop("routing_failure", detail)
            try:
                checked = validate_rebalancing(scenario, routed.plan.transfers)
            except ValueError as exc:
                raise _SearchStop("routing_failure", f"invalid routing incumbent: {exc}") from exc
            if tuple(s.final_bikes for s in checked.evaluation.stations) != stock:
                raise _SearchStop("routing_failure", "routing result differs from requested inventory")
            routes[stock] = checked
        return routes[stock]

    def consider(stock):
        nonlocal best_plan, best_loss, best_stock
        check_time()
        loss = assess(stock)
        if best_loss is not None and loss.total > best_loss.total:
            return
        plan = route(stock)
        objective = (loss.total, plan.evaluation.bike_mm)
        if best_plan is None or objective < (best_loss.total, best_plan.evaluation.bike_mm):
            best_plan, best_loss, best_stock = plan, loss, stock

    try:
        for plan in starts:
            consider(tuple(s.final_bikes for s in plan.evaluation.stations))
        if scenario.budget == 0 or (best_loss.total == 0 and best_plan.evaluation.bike_mm == 0):
            return result("global_bound", "unique feasible stock or zero loss and distance lower bounds", certified=True)
        for _ in range(max_iterations):
            current = best_stock
            for origin, available in enumerate(current):
                if not available:
                    continue
                for destination, capacity in enumerate(capacities):
                    if origin == destination or current[destination] == capacity:
                        continue
                    stock = list(current)
                    stock[origin] -= 1
                    stock[destination] += 1
                    moved = sum(max(n - b, 0) for n, b in zip(stock, initial, strict=True))
                    if moved <= scenario.budget:
                        consider(tuple(stock))
            iterations += 1
            if best_loss.total == 0 and best_plan.evaluation.bike_mm == 0:
                return result("global_bound", "zero loss and distance lower bounds attained", certified=True)
            if best_stock == current:
                return result("local_optimum", "no improving feasible one-bike inventory exchange")
        return result("iteration_limit", "search iteration limit reached")
    except _SearchStop as exc:
        return result(exc.status, str(exc))
