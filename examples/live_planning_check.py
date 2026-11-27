"""Real-feed smoke check; writes aggregate evidence, never treats fallback as live."""
import argparse
import json
from pathlib import Path
from time import perf_counter

from bikebalance import gbfs, live_demand, live_planning
from bikebalance.service_optimize import validate_rebalancing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".bikebalance/live-verification.json"))
    parser.add_argument("--budgets", nargs="+", type=int, default=[0, 12, 20])
    args = parser.parse_args()
    started = perf_counter()
    model = live_demand.load_model(".bikebalance", Path("analysis/raw") / live_demand.FILENAME)
    model_seconds = perf_counter() - started
    started = perf_counter()
    snapshot = gbfs.load_snapshot(live=True)
    live_planning.require_live(snapshot, live_planning.now())
    retrieval_seconds = perf_counter() - started
    output = {"status_time_utc": str(snapshot.status_time), "station_count": len(snapshot.stations),
              "observed_bikes": int(snapshot.stations.available_bikes.sum()),
              "observed_docks": int(snapshot.stations.available_docks.sum()),
              "oldest_observation_utc": str(snapshot.stations.last_reported.min()),
              "model_sha256": live_demand.SHA256, "model_seconds": model_seconds,
              "retrieval_seconds": retrieval_seconds, "runs": []}
    for budget in args.budgets:
        result = live_planning.generate(snapshot, model, budget)
        for strategy in result.strategies.values():
            if strategy.plan is not None:
                checked = validate_rebalancing(result.scenario, strategy.plan.transfers)
                assert checked.evaluation.bikes_moved <= budget
                assert sum(s.initial_bikes for s in checked.evaluation.stations) == sum(
                    s.final_bikes for s in checked.evaluation.stations)
        output["runs"].append({
            "budget": budget, "issue_utc": str(result.issue), "completed_utc": str(result.completed),
            "paths": len(result.forecast.paths), "total_seconds": result.elapsed_seconds,
            "comparison": live_planning.comparison_table(result).to_dict("records"),
            "service_iterations": result.service_search.iterations,
            "service_evaluations": result.service_search.inventories_evaluated,
            "service_global_optimal": result.service_search.global_optimal})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(output, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
