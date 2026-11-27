"""Live workflow: validated observation -> current forecast -> four independent plans."""
from dataclasses import dataclass
from time import perf_counter

import pandas as pd

from . import gbfs
from .baselines import greedy, no_action
from .dashboard import certification
from .experiments import display_candidate, summarize_plan
from .forecast import Forecast, utc
from .optimize import Candidate, OptimizationResult, optimize
from .scenario import Scenario, nonnegative_int
from .service_optimize import ServiceOptimization, optimize_service

SERVICE_SECONDS = 12.0


def now():
    return pd.Timestamp.now(tz="UTC").floor("s")


def require_live(snapshot, issue):
    """Recheck normalized snapshot at use time; archived fallback is never plannable."""
    issue = utc(issue)
    if snapshot.source != "live" or snapshot.fallback_reason is not None:
        raise ValueError("Live planning requires a complete live feed; archived fallback cannot be used")
    frame = snapshot.stations
    if len(frame) != 18 or not frame.station_id.is_unique or set(frame.station_id) != gbfs._read_cohort():
        raise ValueError("Live snapshot must contain exactly the 18 selected station IDs")
    stamps = [snapshot.status_time, *frame.last_reported]
    for value in stamps:
        age = (issue - utc(value)).total_seconds()
        if not -gbfs.CLOCK_SKEW <= age <= gbfs.MAX_AGE:
            raise ValueError("Live observations are stale or in the future; refresh inventories")
    if (utc(snapshot.information_time) - issue).total_seconds() > gbfs.CLOCK_SKEW:
        raise ValueError("Station directory timestamp is in the future")
    for row in frame.itertuples():
        bikes = nonnegative_int(row.available_bikes, "available bikes")
        docks = nonnegative_int(row.available_docks, "available docks")
        usable = nonnegative_int(row.usable_capacity, "usable capacity")
        if usable <= 0 or bikes + docks != usable:
            raise ValueError("Infeasible observed bikes, docks or usable capacity")
        if pd.notna(row.nominal_capacity) and usable > nonnegative_int(row.nominal_capacity, "nominal capacity"):
            raise ValueError("Usable capacity exceeds nominal capacity")
    Scenario.from_frame(frame, budget=0)  # independent schema/coordinate/stock checks
    return issue


@dataclass(frozen=True)
class Strategy:
    plan: Candidate | None
    summary: dict | None
    status: str
    planning_seconds: float
    scoring_seconds: float


@dataclass(frozen=True)
class LivePlanning:
    issue: pd.Timestamp
    completed: pd.Timestamp
    snapshot: gbfs.Snapshot
    scenario: Scenario
    forecast: Forecast
    strategies: dict[str, Strategy]
    inventory_solver: OptimizationResult
    service_search: ServiceOptimization
    elapsed_seconds: float


def generate(snapshot, model, budget, *, clock=None, service_time_limit=SERVICE_SECONDS):
    started = perf_counter()
    clock = now if clock is None else clock
    issue = require_live(snapshot, clock())
    scenario = Scenario.from_frame(snapshot.stations, budget=budget)
    if tuple(sorted(model.ids)) != tuple(s.station_id for s in scenario.stations):
        raise ValueError("Forecast model station IDs differ from live cohort")
    forecast = model.forecast(issue, horizon_minutes=60)
    strategies, inventory, service = compare_paths(scenario, forecast.paths, forecast.paths,
                                                    service_time_limit=service_time_limit)
    completed = utc(clock())
    require_live(snapshot, completed)  # discard result if its observations expired during the solve
    frozen_snapshot = gbfs.Snapshot(snapshot.stations.copy(deep=True), snapshot.source,
                                    snapshot.information_time, snapshot.status_time)
    return LivePlanning(issue, completed, frozen_snapshot, scenario, forecast, strategies,
                        inventory, service, perf_counter() - started)


def compare_paths(scenario, optimization_paths, evaluation_paths, *, service_time_limit=SERVICE_SECONDS):
    """Generate policies from forecast paths only; independently score on common evaluation paths."""
    paths = tuple(evaluation_paths)
    strategies = {}

    def add(label, transfers, status, elapsed):
        tick = perf_counter()
        plan = summary = None
        if transfers is not None:
            plan = display_candidate(scenario, transfers)
            summary = summarize_plan(scenario, plan.transfers, paths)
        strategies[label] = Strategy(plan, summary, status, elapsed, perf_counter() - tick)

    for label, method in (("No Action", no_action), ("Greedy", greedy)):
        tick = perf_counter()
        transfers = method(scenario)
        add(label, transfers, "Validated baseline", perf_counter() - tick)

    tick = perf_counter()
    inventory = optimize(scenario, time_limit=2.0)
    add("Inventory MILP", None if inventory.plan is None else inventory.plan.transfers,
        certification(inventory), perf_counter() - tick)
    warm = [s.plan.transfers for label, s in strategies.items() if label != "No Action" and s.plan]
    tick = perf_counter()
    service = optimize_service(scenario, optimization_paths, initial_plans=warm, time_limit=service_time_limit)
    add("Demand-aware", None if service.plan is None else service.plan.transfers,
        service.status + ": " + service.message, perf_counter() - tick)
    return strategies, inventory, service


def comparison_table(result):
    rows = []
    for label, strategy in result.strategies.items():
        summary = strategy.summary
        row = {"Strategy": label, "Status": strategy.status,
               "Planning (s)": strategy.planning_seconds, "Scoring (s)": strategy.scoring_seconds}
        for title, key in (("Inventory imbalance", "total_deviation"),
                           ("Bikes moved", "bikes_moved"), ("Bike-km", "bike_km")):
            row[title] = None if summary is None else summary[key]
        for title, key in (("Simulated unmet pickups", "unmet_pickups"),
                           ("Simulated unmet returns", "unmet_returns"),
                           ("Simulated total", "unmet_total")):
            row[title] = None if summary is None else summary["means"][key]
        rows.append(row)
    order = ["Strategy", "Simulated unmet pickups", "Simulated unmet returns", "Simulated total",
             "Inventory imbalance", "Bikes moved", "Bike-km", "Planning (s)", "Scoring (s)", "Status"]
    return pd.DataFrame(rows)[order]


def station_table(result, label):
    summary = result.strategies[label].summary
    if summary is None:
        raise ValueError("No validated plan for this strategy")
    frame = result.snapshot.stations.set_index("station_id").copy()
    frame["Forecast pickups"] = result.forecast.expected.pickups
    frame["Forecast returns"] = result.forecast.expected.returns
    frame["Post-transfer bikes"] = pd.Series(summary["inventory"])
    frame["Post-transfer docks"] = frame.usable_capacity - frame["Post-transfer bikes"]
    frame["Residual to half capacity"] = frame["Post-transfer bikes"] - frame.default_target
    for field in ("unmet_pickups", "unmet_returns"):
        frame["Simulated " + field.replace("_", " ")] = pd.Series(
            {key: value[field] for key, value in summary["station"].items()})
    return frame.reset_index()
