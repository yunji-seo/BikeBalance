"""Recompute the preselected midpoint example as an offline analytical artifact."""
import json
from dataclasses import asdict

import pandas as pd

from bikebalance.baselines import greedy
from bikebalance.experiments import expected_counts, summarize_plan, paired_summary
from bikebalance.forecast import HistoricalDemand
from bikebalance.gbfs import load_snapshot
from bikebalance.optimize import optimize
from bikebalance.scenario import Scenario
from bikebalance.service_optimize import optimize_service
from demand_study import read_trips
from fetch import HERE, MANIFEST
from pilot import cohort

OUTPUT = HERE.parent / "src/bikebalance/data/service_demo.json"


def demo_inputs():
    codes = cohort().set_index("short_name").station_id
    manifest = json.loads(MANIFEST.read_text())
    forecasts = []
    for filename, start, stop, available in (
        ("202608-bluebikes-tripdata.zip", "2026-08-03", "2026-09-01", "2026-09-10"),
        ("202609-bluebikes-tripdata.csv", "2026-09-01", "2026-09-28", "2026-10-06"),
    ):
        trips = read_trips(filename, codes, manifest)
        model = HistoricalDemand(trips, codes.values, train_start=pd.Timestamp(start, tz="America/New_York"),
                                 train_end=pd.Timestamp(stop, tz="America/New_York"),
                                 available_at=pd.Timestamp(available, tz="America/New_York"))
        forecasts.append(model.forecast("2026-10-24T17:53:54Z"))
    return forecasts


def main():
    training, evaluation = demo_inputs()
    snapshot = load_snapshot()
    base = Scenario.from_frame(snapshot.stations, budget=12)
    report = dict(schema_version=1, issue_utc=snapshot.status_time.isoformat(), horizon_minutes=60,
                  label="Preselected midpoint example · exploratory counterfactual replay",
                  stations=[asdict(s) for s in base.stations],
                  names=snapshot.stations.set_index("station_id").name.to_dict(),
                  training_windows=[t.isoformat() for t in training.historical_starts],
                  evaluation_windows=[t.isoformat() for t in evaluation.historical_starts],
                  forecast=expected_counts(training.paths, training.station_ids),
                  observed_check=json.loads((HERE / "demand_results.json").read_text())["observed_check"],
                  input_hashes={k: v["sha256"] for k, v in json.loads(MANIFEST.read_text()).items()},
                  budgets={})
    for budget in (12, 20):
        s = base.with_budget(budget)
        inventory = optimize(s)
        if not inventory.distance_optimal:
            raise RuntimeError("inventory optimum not certified")
        service = optimize_service(s, training.paths, initial_plans=(inventory.plan.transfers,))
        if service.plan is None:
            raise RuntimeError(service.message)
        plans = {"No Action": (), "Greedy": greedy(s), "Inventory MILP": inventory.plan.transfers,
                 "Demand-aware": service.plan.transfers}
        rows = {}
        for name, transfers in plans.items():
            row = summarize_plan(s, transfers, evaluation.paths)
            row["training_means"] = summarize_plan(s, transfers, training.paths)["means"]
            row["status"] = (service.status if name == "Demand-aware" else
                             "balance_and_distance_proven" if name == "Inventory MILP" else "validated_baseline")
            rows[name] = row
        rows["Demand-aware"]["search"] = {k: v for k, v in asdict(service).items() if k not in ("plan", "loss")}
        pairs = [dict(date=str(t.date()), difference=a["unmet_total"]-b["unmet_total"])
                 for t, a, b in zip(evaluation.historical_starts, rows["Demand-aware"]["paths"],
                                     rows["Inventory MILP"]["paths"], strict=True)]
        report["budgets"][str(budget)] = dict(plans=rows, paired=paired_summary(pairs))
        print(budget, {k: r["means"] for k, r in rows.items()}, flush=True)
    OUTPUT.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
