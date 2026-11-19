"""Compare three plans on disjoint historical demand windows with identical stock."""
import json
from time import perf_counter

import pandas as pd

from bikebalance.forecast import DemandPath, HistoricalDemand, Journey
from bikebalance.gbfs import load_snapshot
from bikebalance.optimize import optimize
from bikebalance.scenario import Scenario, Station
from bikebalance.service_optimize import after_rebalancing, optimize_service, validate_rebalancing
from bikebalance.simulation import simulate
from demand_study import read_trips
from fetch import HERE, MANIFEST
from pilot import cohort


def compare_plan(scenario, transfers, optimization_paths, evaluation_paths):
    plan = validate_rebalancing(scenario, transfers)
    after = after_rebalancing(scenario, plan.transfers)
    output = {
        "bikes_moved": plan.evaluation.bikes_moved,
        "bike_km": plan.evaluation.bike_km,
        "transfers": [vars(t) for t in plan.transfers],
        "post_rebalancing_inventory": {s.station_id: s.initial_bikes for s in after.stations},
    }
    for label, paths in (("optimization", optimization_paths), ("evaluation", evaluation_paths)):
        risk = simulate(after, paths)
        pickups = risk.network.loc["unmet_pickups", "mean"]
        returns = risk.network.loc["unmet_returns", "mean"]
        output[label] = {
            "unmet_pickups": pickups, "unmet_returns": returns, "unmet_total": pickups+returns,
            "expected_stations_ever_empty": risk.station.p_ever_empty.sum(),
            "expected_stations_ever_full": risk.station.p_ever_full.sum(),
            "per_station": risk.station[["unmet_pickups", "unmet_returns", "p_ever_empty",
                                        "p_ever_full", "remaining"]].to_dict("index"),
            "path_losses": risk.runs[["unmet_pickups", "unmet_returns"]].to_dict("records"),
        }
    return output


def small_examples():
    examples = {}
    for name, stocks, requests in (
        ("service_improves", (1, 1), (Journey("A", None, 0, 100), Journey("A", None, 1, 101))),
        ("inventory_equally_effective", (0, 2), (Journey("A", None, 0, 100),)),
        ("linked_return", (0, 2), (Journey("A", "B", 0, 100),)),
    ):
        scenario = Scenario(tuple(Station(k, n, 2, 1, 0, i/100)
                                  for i, (k, n) in enumerate(zip("AB", stocks))), 1)
        paths = (DemandPath(1000, requests),)
        inventory = optimize(scenario)
        service = optimize_service(scenario, paths, initial_plans=(inventory.plan.transfers,))
        examples[name] = {
            label: compare_plan(scenario, transfers, paths, paths)
            for label, transfers in (("No Action", ()), ("Inventory MILP", inventory.plan.transfers),
                                     ("Demand-aware", service.plan.transfers))
        }
    return examples


def main():
    setup = json.loads((HERE / "service_scenario.json").read_text())
    recipe = json.loads((HERE / setup["demand_recipe"]).read_text())
    manifest = json.loads(MANIFEST.read_text())
    stations = cohort()
    codes = stations.set_index("short_name").station_id
    trips = pd.concat([read_trips(name, codes, manifest) for name in
                       ("202608-bluebikes-tripdata.zip", "202609-bluebikes-tripdata.csv")], ignore_index=True)
    model = HistoricalDemand(trips, codes.values, train_start=recipe["training_start"],
                             train_end=recipe["training_end"], available_at=recipe["model_available_at"])
    forecast = model.forecast(recipe["issue_utc"], recipe["horizon_minutes"])
    cutoff = pd.Timestamp(setup["optimization_window_stop"])
    optimization = tuple(p for t, p in zip(forecast.historical_starts, forecast.paths) if t < cutoff)
    evaluation = tuple(p for t, p in zip(forecast.historical_starts, forecast.paths) if t >= cutoff)
    if not optimization or not evaluation:
        raise ValueError("need disjoint nonempty optimization and evaluation windows")
    snapshot = load_snapshot()
    if pd.Timestamp(recipe["issue_utc"]) != snapshot.status_time:
        raise ValueError("scenario issue differs from snapshot time")
    report = {
        "scenario": setup, "issue_utc": recipe["issue_utc"],
        "optimization_windows": [t.isoformat() for t in forecast.historical_starts if t < cutoff],
        "evaluation_windows": [t.isoformat() for t in forecast.historical_starts if t >= cutoff],
        "station_names": stations.set_index("station_id").name.to_dict(),
        "initial_station_data": snapshot.stations.set_index("station_id")[
            ["available_bikes", "usable_capacity", "default_target"]].to_dict("index"),
        "small_examples": small_examples(),
        "budgets": {},
    }
    for budget in setup["movement_budgets"]:
        scenario = Scenario.from_frame(snapshot.stations, budget=budget)
        start = perf_counter()
        inventory = optimize(scenario)
        inventory_seconds = perf_counter() - start
        if not inventory.distance_optimal:
            raise RuntimeError("comparison requires a validated inventory optimum")
        service = optimize_service(
            scenario, optimization, initial_plans=(inventory.plan.transfers,),
            max_iterations=setup["max_iterations"], max_evaluations=setup["max_evaluations"],
            routing_time_limit=setup["routing_time_limit"],
        )
        if service.plan is None:
            raise RuntimeError(f"service search produced no valid candidate: {service.message}")
        summaries = {}
        plans = [
            ("No Action", (), "fixed_plan", "Feasible reference", 0.0),
            ("Inventory MILP", inventory.plan.transfers, "inventory_optimal",
             "Certified balance and distance for the original target model", inventory_seconds),
            ("Demand-aware", service.plan.transfers, service.status, service.message, service.elapsed_seconds),
        ]
        for label, transfers, status, message, seconds in plans:
            summary = compare_plan(scenario, transfers, optimization, evaluation)
            summary.update(status=status, message=message, planning_seconds=round(seconds, 4))
            summaries[label] = summary
        summaries["Demand-aware"]["search"] = {
            "iterations": service.iterations, "inventories_evaluated": service.inventories_evaluated,
            "routing_calls": service.routing_calls, "global_optimal": service.global_optimal,
        }
        report["budgets"][str(budget)] = summaries
        print(f"Budget {budget}", flush=True)
        for name, row in summaries.items():
            print(name, "optimization", row["optimization"]["unmet_total"],
                  "evaluation", row["evaluation"]["unmet_total"],
                  "bike-km", row["bike_km"], "seconds", row["planning_seconds"], row["status"], flush=True)
    (HERE / "service_results.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
