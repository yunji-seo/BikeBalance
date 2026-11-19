"""Lexicographic direct-transfer MILP with independent integer plan validation."""

from dataclasses import dataclass, replace
from math import isfinite
from numbers import Real

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from .evaluate import Evaluation, Transfer, evaluate
from .scenario import Scenario


INTEGRALITY_TOL = 1e-6  # bikes
OBJECTIVE_TOL = 1e-6  # absolute units of the stage objective
MAX_EXACT_INT = 2**53 - 1  # largest integer with both neighbors distinguishable in float64


@dataclass(frozen=True)
class Candidate:
    transfers: tuple[Transfer, ...]
    evaluation: Evaluation


@dataclass(frozen=True)
class StageReport:
    """Raw SciPy evidence plus our acceptance or rejection of the incumbent."""

    status: int | None
    message: str
    fun: float | None = None
    mip_dual_bound: float | None = None
    mip_gap: float | None = None
    mip_node_count: int | None = None
    candidate: Candidate | None = None
    issue: str | None = None


@dataclass(frozen=True)
class OptimizationResult:
    q_star: int
    d_star: int
    plan: Candidate | None
    stage1: StageReport | None
    stage2: StageReport | None

    @property
    def primary_optimal(self) -> bool:
        if self.plan is None:
            return False
        score = self.plan.evaluation
        return score.bikes_moved == self.q_star and score.total_deviation == self.d_star

    @property
    def distance_optimal(self) -> bool:
        if self.q_star == 0:
            return self.primary_optimal  # The unique feasible plan moves zero bikes.
        return (self.primary_optimal and self.stage2 is not None
                and self.stage2.status == 0 and self.stage2.issue is None
                and self.stage2.candidate is self.plan)


def _validate_candidate(scenario, pairs, raw, *, distance_stage):
    x = np.asarray(getattr(raw, "x", None))
    if x.shape != (len(pairs),) or x.dtype.kind not in "iuf":
        raise ValueError("missing or malformed decision vector")
    if not np.isfinite(x).all() or (x < 0).any():
        raise ValueError("nonfinite or negative decision variable")
    rounded = np.rint(x)
    if (np.abs(x - rounded) > INTEGRALITY_TOL).any():
        raise ValueError("decision variable outside integrality tolerance")
    transfers = tuple(Transfer(a, b, int(n)) for (a, b), n in zip(pairs, rounded) if n)
    score = evaluate(scenario, transfers)
    expected = score.bike_mm if distance_stage else -score.bikes_moved
    fun = getattr(raw, "fun", None)
    if not isinstance(fun, Real) or not isfinite(fun):
        raise ValueError("missing or nonfinite reported objective")
    # Compare the nearest integer exactly, even when the float is large.
    if round(fun) != expected or abs(fun - round(fun)) > OBJECTIVE_TOL:
        raise ValueError(f"reported objective {fun} disagrees with evaluated {expected}")
    return Candidate(transfers, score)


def _run_stage(scenario, pairs, costs, constraints, options, *, q_star, d_star, distance_stage):
    try:
        raw = milp(c=costs, integrality=np.ones(len(pairs), dtype=int),
                   bounds=Bounds(0, np.inf), constraints=constraints, options=options)
    except (ValueError, RuntimeError, OverflowError) as exc:
        return StageReport(None, str(exc), issue="solver call failed")

    report = StageReport(status=raw.status, message=raw.message, fun=getattr(raw, "fun", None),
                         mip_dual_bound=getattr(raw, "mip_dual_bound", None),
                         mip_gap=getattr(raw, "mip_gap", None),
                         mip_node_count=getattr(raw, "mip_node_count", None))
    if raw.status == 2:
        return replace(report, issue="unexpected infeasibility on a known feasible model")
    if raw.status not in (0, 1):
        return replace(report, issue="solver failed")
    try:
        candidate = _validate_candidate(scenario, pairs, raw, distance_stage=distance_stage)
        score = candidate.evaluation
        if distance_stage or raw.status == 0:
            if (score.bikes_moved, score.total_deviation) != (q_star, d_star):
                raise ValueError("candidate disagrees with the analytical primary optimum")
    except ValueError as exc:
        return replace(report, issue=str(exc))

    report = replace(report, candidate=candidate)
    if raw.status == 0:
        # With zero requested relative gap, inconsistent evidence cannot certify a plan.
        if report.mip_gap is not None and report.mip_gap != 0:
            return replace(report, issue="optimal status with nonzero or invalid MIP gap")
        bound = report.mip_dual_bound
        exact = score.bike_mm if distance_stage else -score.bikes_moved
        if abs(exact) > MAX_EXACT_INT:
            return replace(report, issue="objective exceeds exact integer resolution of float64")
        if bound is not None and not (exact - 1 < bound <= exact + OBJECTIVE_TOL):
            return replace(report, issue="dual bound does not certify the integral objective")
    return report


def optimize(scenario: Scenario, *, time_limit: float | None = None) -> OptimizationResult:
    """Optimize balance, then distance. time_limit is measured in seconds per stage.

    plan is None when no solver incumbent validates. A missing stage report means
    the call was skipped. Inspect both reports before interpreting solver status.
    """
    options = {"mip_rel_gap": 0.0}
    if time_limit is not None:
        if (isinstance(time_limit, bool) or not isinstance(time_limit, Real)
                or not isfinite(time_limit) or time_limit <= 0):
            raise ValueError("time_limit must be finite and positive")
        options["time_limit"] = float(time_limit)

    supply = sum(s.surplus for s in scenario.stations)
    demand = sum(s.deficit for s in scenario.stations)
    q_star = min(scenario.budget, supply, demand)
    d_star = supply + demand - 2 * q_star
    if q_star == 0:
        return OptimizationResult(0, d_star, Candidate((), evaluate(scenario, ())), None, None)
    if q_star > MAX_EXACT_INT:
        first = StageReport(None, "movement count exceeds exact integer resolution of float64",
                            issue="model exceeds solver numeric range")
        return OptimizationResult(q_star, d_star, None, first, None)

    pairs = tuple(scenario.eligible_pairs())
    index = {s.station_id: i for i, s in enumerate(scenario.stations)}
    incidence = np.zeros((len(index), len(pairs)))
    for j, (origin, destination) in enumerate(pairs):
        incidence[index[origin], j] = 1
        incidence[index[destination], j] = 1
    # Donors and receivers are disjoint, so each station needs just one flow bound.
    # No useful flow exceeds q_star. Clip only oversized, nonbinding bounds
    # before handing them to SciPy's float64 model.
    station_limits = [min(s.surplus + s.deficit, MAX_EXACT_INT) for s in scenario.stations]
    station_constraints = LinearConstraint(incidence, 0, station_limits)
    ones = np.ones(len(pairs))
    budget = LinearConstraint(ones, 0, min(scenario.budget, MAX_EXACT_INT))
    first = _run_stage(scenario, pairs, -ones, [station_constraints, budget], options,
                       q_star=q_star, d_star=d_star, distance_stage=False)
    best = first.candidate
    if first.status != 0 or first.issue is not None or best is None:
        return OptimizationResult(q_star, d_star, best, first, None)

    fixed_count = LinearConstraint(ones, q_star, q_star)
    distance = [scenario.distance_mm[pair] for pair in pairs]
    second = _run_stage(scenario, pairs, distance, [station_constraints, fixed_count], options,
                        q_star=q_star, d_star=d_star, distance_stage=True)
    if second.candidate is not None:
        if second.candidate.evaluation.bike_mm <= best.evaluation.bike_mm:
            best = second.candidate
        elif second.status == 0:
            second = replace(second, issue="claimed distance optimum exceeds validated stage-one cost")
    return OptimizationResult(q_star, d_star, best, first, second)
