"""Presentation data for one run. All planning and scoring use the core package."""

from dataclasses import dataclass

import pandas as pd

from .baselines import greedy, no_action
from .evaluate import evaluate
from .optimize import Candidate, OptimizationResult, optimize
from .scenario import MM_PER_KM, Scenario


@dataclass
class Comparison:
    scenario: Scenario
    plans: dict[str, Candidate]
    solver: OptimizationResult


def compare(scenario: Scenario) -> Comparison:
    plans = {}
    for label, strategy in [("No Action", no_action), ("Greedy", greedy)]:
        transfers = strategy(scenario)
        plans[label] = Candidate(transfers, evaluate(scenario, transfers))
    solver = optimize(scenario)
    if solver.plan is not None:
        # The optimizer has already passed this candidate through the shared evaluator.
        plans["MILP"] = solver.plan
    return Comparison(scenario, plans, solver)


def certification(solver: OptimizationResult) -> str:
    if solver.plan is None:
        return "No validated plan"
    if solver.distance_optimal:
        return "Balance and distance proven"
    if solver.primary_optimal:
        return "Balance proven · distance unproven"
    return "Feasible · optimality unproven"


def comparison_rows(result: Comparison):
    def objective(item):
        score = item[1].evaluation
        return score.total_deviation, score.bike_mm

    rows = []
    for label, plan in sorted(result.plans.items(), key=objective):
        score = plan.evaluation
        rows.append((label, score.total_deviation, score.bikes_moved, f"{score.bike_km:.6f}",
                     len(plan.transfers), certification(result.solver) if label == "MILP" else "Validated baseline"))
    if result.solver.plan is None:
        rows.append(("MILP", None, None, None, None, certification(result.solver)))
    return rows


def station_table(scenario, plan, names):
    capacities = {s.station_id: s.usable_capacity for s in scenario.stations}
    return pd.DataFrame([{
        "Station": names[s.station_id], "Initial": s.initial_bikes, "Target": s.target,
        "Final": s.final_bikes, "Capacity": capacities[s.station_id], "Residual": s.residual,
    } for s in plan.evaluation.stations]).sort_values("Station")


def transfer_table(scenario, plan, names):
    return pd.DataFrame([{
        "Origin": names[t.origin], "Destination": names[t.destination], "Bikes": t.bikes,
        "Distance (km)": scenario.distance_mm[t.origin, t.destination] / MM_PER_KM,
    } for t in plan.transfers], columns=["Origin", "Destination", "Bikes", "Distance (km)"])
