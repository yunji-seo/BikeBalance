"""Diagnose the already-explored budget reversal without tuning on October."""
import json

import numpy as np

from bikebalance.experiments import expected_counts, summarize_plan
from bikebalance.forecast import DemandPath, Journey
from bikebalance.service_dashboard import load_report, report_plans
from bikebalance.service_optimize import optimize_service
from bikebalance.simulation import replay
from bikebalance.service_optimize import after_rebalancing
from build_dashboard import demo_inputs
from fetch import HERE


def unlinked(paths):
    """Diagnostic only: turn every potential endpoint into an independent attempt."""
    result = []
    for path in paths:
        journeys = []
        for trip in path.journeys:
            if trip.origin is not None:
                journeys.append(Journey(trip.origin, None, trip.pickup_ms, trip.return_ms))
            if trip.destination is not None:
                journeys.append(Journey(None, trip.destination, trip.pickup_ms, trip.return_ms))
        result.append(DemandPath(path.horizon_ms, tuple(journeys)))
    return tuple(result)


def main():
    report = load_report()
    fit, held = demo_inputs()
    out = dict(interpretation="Exploratory August/September diagnostics; not model selection on October",
               exact_enumeration=True, training_paths=len(fit.paths), evaluation_paths=len(held.paths),
               budget_diagnostics={}, sensitivity=[], forecast_error={})
    truth = expected_counts(held.paths, fit.station_ids)
    for endpoint in ("pickups", "returns"):
        errors = [report["forecast"][k][endpoint]-truth[k][endpoint] for k in fit.station_ids]
        out["forecast_error"][endpoint] = dict(mean_station_bias=float(np.mean(errors)),
            mean_station_absolute_error=float(np.mean(np.abs(errors))),
            stations={k: {"forecast": report["forecast"][k][endpoint], "evaluation_mean": truth[k][endpoint]}
                      for k in fit.station_ids})
    for budget in (12, 20):
        s, plans = report_plans(report, budget)
        rows = report["budgets"][str(budget)]["plans"]
        paired = []
        for date, path in zip(held.historical_starts, held.paths, strict=True):
            a = replay(after_rebalancing(s, plans["Demand-aware"].transfers), path)
            b = replay(after_rebalancing(s, plans["Inventory MILP"].transfers), path)
            stations = {}
            for key in a.stations:
                ar, br = a.stations[key], b.stations[key]
                delta = ar.unmet_pickups + ar.unmet_returns - br.unmet_pickups - br.unmet_returns
                if delta:
                    stations[key] = dict(name=report["names"][key], difference=delta)
            paired.append(dict(date=date.isoformat(), difference=sum(r["difference"] for r in stations.values()),
                               stations=stations, service_canceled=a.canceled_returns,
                               inventory_canceled=b.canceled_returns))
        out["budget_diagnostics"][str(budget)] = dict(paired=paired,
            training={k: r["training_means"] for k, r in rows.items()},
            evaluation={k: r["means"] for k, r in rows.items()},
            expected_ever_empty={k: sum(v["p_ever_empty"] for v in r["station"].values()) for k, r in rows.items()},
            unlinked_evaluation={k: summarize_plan(s, p.transfers, unlinked(held.paths))["means"] for k, p in plans.items()},
            budget_checks={k: dict(budget=budget, actual_moves=p.evaluation.bikes_moved,
                net_half_l1=sum(abs(x.final_bikes-x.initial_bikes) for x in p.evaluation.stations)//2,
                total_stock=sum(x.final_bikes for x in p.evaluation.stations),
                deviation=p.evaluation.total_deviation, bike_km=p.evaluation.bike_km) for k, p in plans.items()})
        for name, paths, warm, iterations, evaluations in (
            ("even_training_windows", fit.paths[::2], True, 30, 10000),
            ("odd_training_windows", fit.paths[1::2], True, 30, 10000),
            ("no_inventory_warm_start", fit.paths, False, 30, 10000),
            ("expanded_search_limits", fit.paths, True, 60, 20000),
        ):
            result = optimize_service(s, paths, initial_plans=(plans["Inventory MILP"].transfers,) if warm else (),
                                      max_iterations=iterations, max_evaluations=evaluations)
            if result.plan is None:
                raise RuntimeError(result.message)
            row = dict(budget=budget, variant=name, fitted_paths=len(paths), status=result.status,
                       inventories_evaluated=result.inventories_evaluated,
                       training=summarize_plan(s, result.plan.transfers, fit.paths)["means"],
                       evaluation=summarize_plan(s, result.plan.transfers, held.paths)["means"],
                       bike_km=result.plan.evaluation.bike_km,
                       same_inventory_as_original=tuple(x.final_bikes for x in result.plan.evaluation.stations) ==
                           tuple(x.final_bikes for x in plans["Demand-aware"].evaluation.stations))
            out["sensitivity"].append(row)
            print(row, flush=True)
    (HERE / "reversal_results.json").write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
