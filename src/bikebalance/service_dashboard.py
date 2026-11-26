"""Load and reconcile the saved service experiment for offline presentation."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .evaluate import Transfer
from .experiments import display_candidate
from .scenario import Scenario, Station

DATA = Path(__file__).parent / "data"


def load_report(path=None):
    report = json.loads((path or DATA / "service_demo.json").read_bytes())
    if report["schema_version"] != 1:
        raise ValueError("unsupported service report")
    train = [pd.Timestamp(t) for t in report["training_windows"]]
    held = [pd.Timestamp(t) for t in report["evaluation_windows"]]
    if not train or not held or max(train) >= min(held):
        raise ValueError("overlapping training and evaluation periods")
    for budget in report["budgets"]:
        scenario, plans = report_plans(report, int(budget))
        if set(report["names"]) != {s.station_id for s in scenario.stations}:
            raise ValueError("station names do not match report")
        for label, plan in plans.items():
            saved = report["budgets"][budget]["plans"][label]
            if (saved["bikes_moved"] != plan.evaluation.bikes_moved
                    or saved["total_deviation"] != plan.evaluation.total_deviation
                    or not np.isclose(saved["bike_km"], plan.evaluation.bike_km, atol=1e-9, rtol=0)
                    or saved["inventory"] != {s.station_id: s.final_bikes for s in plan.evaluation.stations}):
                raise ValueError("saved metrics do not reconcile with validated transfers")
            losses = pd.DataFrame(saved["paths"])
            if len(losses) != len(held) or (losses < 0).any().any() or not np.isfinite(losses).all().all():
                raise ValueError("invalid evaluation losses")
            if not np.array_equal(losses.unmet_total, losses.unmet_pickups + losses.unmet_returns):
                raise ValueError("unreconciled total losses")
            for metric in losses:
                if not np.isclose(losses[metric].mean(), saved["means"][metric]):
                    raise ValueError("saved loss mean differs from path means")
    return report


def report_plans(report, budget):
    scenario = Scenario(tuple(Station(**s) for s in report["stations"]), budget)
    plans = {label: display_candidate(scenario, tuple(Transfer(**t) for t in row["transfers"]))
             for label, row in report["budgets"][str(budget)]["plans"].items()}
    return scenario, plans


def comparison_table(report, budget):
    return pd.DataFrame([{
        "Strategy": label, "Target deviation": r["total_deviation"],
        "Simulated unmet pickups": r["means"]["unmet_pickups"],
        "Simulated unmet returns": r["means"]["unmet_returns"],
        "Simulated total": r["means"]["unmet_total"], "Bike-km": r["bike_km"],
        "Bikes moved": r["bikes_moved"], "Budget": budget,
    } for label, r in report["budgets"][str(budget)]["plans"].items()])


def station_table(report, budget, strategy):
    scenario, plans = report_plans(report, budget)
    row = report["budgets"][str(budget)]["plans"][strategy]
    caps = {s.station_id: s.usable_capacity for s in scenario.stations}
    return pd.DataFrame([{
        "Station": report["names"][s.station_id], "Initial": s.initial_bikes,
        "Post-transfer": s.final_bikes, "Target": s.target, "Capacity": caps[s.station_id],
        "Residual": s.residual,
        "Forecast pickups": report["forecast"][s.station_id]["pickups"],
        "Forecast returns": report["forecast"][s.station_id]["returns"],
        "Simulated unmet pickups": row["station"][s.station_id]["unmet_pickups"],
        "Simulated unmet returns": row["station"][s.station_id]["unmet_returns"],
        "Expected end inventory": row["station"][s.station_id]["remaining"],
    } for s in plans[strategy].evaluation.stations]).sort_values("Station")
