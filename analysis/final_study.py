"""Frozen October evaluation. No evaluation paths enter candidate selection."""
import json
from dataclasses import asdict

import numpy as np
import pandas as pd

from bikebalance.baselines import greedy
from bikebalance.experiments import expected_counts, paired_summary, summarize_plan
from bikebalance.forecast import HistoricalDemand, TZ
from bikebalance.gbfs import load_snapshot
from bikebalance.optimize import optimize
from bikebalance.scenario import Scenario
from bikebalance.service_optimize import optimize_service
from demand_study import observation_check, read_trips
from fetch import HERE, MANIFEST, RAW, digest
from pilot import availability, cohort


def main():
    # The documented final-only workflow does not run pilot.py first.
    (HERE / "local").mkdir(exist_ok=True)
    manifest = json.loads(MANIFEST.read_text())
    fresh = json.loads((HERE / "final_inputs.json").read_text())
    for name, spec in fresh.items():
        if digest(RAW / name) != spec["sha256"]:
            raise ValueError(f"Source revision: {name}")
    stations = cohort()
    codes = stations.set_index("short_name").station_id
    aug = read_trips("202608-bluebikes-tripdata.zip", codes, manifest)
    october_name, = [name for name in fresh if "tripdata" in name]
    oct_trips = read_trips(october_name, codes, fresh)
    start, stop = pd.Timestamp("2026-10-01", tz=TZ), pd.Timestamp("2026-10-29", tz=TZ)
    training = HistoricalDemand(aug, codes.values, train_start=pd.Timestamp("2026-08-03", tz=TZ),
                                train_end=pd.Timestamp("2026-09-01", tz=TZ),
                                available_at=pd.Timestamp("2026-09-10", tz=TZ))
    # An evaluation-only path library. Never supplied to optimize_service.
    evaluation = HistoricalDemand(oct_trips, codes.values, train_start=start, train_end=stop,
                                  available_at=pd.Timestamp("2026-11-26", tz=TZ))
    base = Scenario.from_frame(load_snapshot().stations, budget=12)
    report = dict(protocol="DEVELOPMENT.md at d47e624", input_hashes={k: v["sha256"] for k, v in fresh.items()},
                  training_start=training.start.isoformat(), training_end=training.end.isoformat(),
                  evaluation_start=start.isoformat(), evaluation_end=stop.isoformat(),
                  interpretation="Counterfactual replay against fixed October 24 stock; not actual rider failures",
                  groups={}, paired={}, paired_records=[], forecast_accuracy=[], observations={})
    errors = []
    for day_type, date in (("weekday", "2026-11-27"), ("weekend", "2026-11-28")):
        for clock in ("08:00:00", "13:53:54", "17:00:00"):
            key = f"{day_type}_{clock}"
            issue = pd.Timestamp(f"{date} {clock}", tz=TZ)
            fit = training.forecast(issue)
            held = evaluation.forecast(issue)
            if max(fit.historical_starts) >= min(held.historical_starts):
                raise ValueError("training/evaluation overlap")
            forecast = expected_counts(fit.paths, fit.station_ids)
            for source, path in zip(held.historical_starts, held.paths, strict=True):
                truth = expected_counts((path,), fit.station_ids)
                for station in fit.station_ids:
                    for endpoint in ("pickups", "returns"):
                        errors.append(dict(group=key, endpoint=endpoint,
                            error=abs(forecast[station][endpoint]-truth[station][endpoint]),
                            baseline_error=abs(training.hourly_average.loc[station, endpoint]-truth[station][endpoint])))
            group = dict(training_windows=[t.isoformat() for t in fit.historical_starts],
                         evaluation_windows=[t.isoformat() for t in held.historical_starts], budgets={})
            for budget in (12, 20):
                s = base.with_budget(budget)
                inventory = optimize(s)
                if not inventory.distance_optimal:
                    raise RuntimeError("uncertified inventory comparison")
                service = optimize_service(s, fit.paths, initial_plans=(inventory.plan.transfers,))
                if service.plan is None:
                    raise RuntimeError(service.message)
                rows = {}
                for label, transfers in (("No Action", ()), ("Greedy", greedy(s)),
                                         ("Inventory MILP", inventory.plan.transfers),
                                         ("Demand-aware", service.plan.transfers)):
                    rows[label] = summarize_plan(s, transfers, held.paths)
                    rows[label]["training_means"] = summarize_plan(s, transfers, fit.paths)["means"]
                group["budgets"][str(budget)] = dict(plans=rows,
                    search={k: v for k, v in asdict(service).items() if k not in ("plan", "loss")})
                for date_stamp, a, b in zip(held.historical_starts, rows["Demand-aware"]["paths"],
                                           rows["Inventory MILP"]["paths"], strict=True):
                    report["paired_records"].append(dict(date=str(date_stamp.tz_convert(TZ).date()),
                        group=key, budget=budget, difference=a["unmet_total"]-b["unmet_total"],
                        pickup_difference=a["unmet_pickups"]-b["unmet_pickups"],
                        return_difference=a["unmet_returns"]-b["unmet_returns"]))
                print(key, budget, service.status, {k: v["means"]["unmet_total"] for k, v in rows.items()}, flush=True)
            report["groups"][key] = group
            # Recoverable progress without publishing partial results as final.
            (HERE / "local/final_progress.json").write_text(json.dumps(report, indent=2) + "\n")
    frame = pd.DataFrame(errors)
    report["forecast_accuracy"] = frame.groupby(["group", "endpoint"]).agg(
        station_periods=("error", "size"), clock_mae=("error", "mean"),
        station_average_mae=("baseline_error", "mean")).reset_index().to_dict("records")
    for budget in (12, 20):
        records = [r for r in report["paired_records"] if r["budget"] == budget]
        report["paired"][str(budget)] = paired_summary(records)
    report["paired"]["all"] = paired_summary(report["paired_records"])
    qc = {}
    obs = availability(stations, qc, months=("202610",), start=start-pd.Timedelta(hours=1), stop=stop)
    hours = pd.date_range(start-pd.Timedelta(hours=1), stop, freq="h", inclusive="left").tz_convert("UTC")
    grid = pd.MultiIndex.from_product([codes.values, hours], names=["station_id", "hour_utc"])
    panel = obs.reindex(grid).reset_index().merge(stations, validate="many_to_one")
    report["observations"] = {"quality": qc, **observation_check(panel, training, start, stop)}
    report["observations"]["meaning"] = "Point-state validation at eligible provider times; not rider failures or counterfactual plan validation"
    output = HERE / "final_results.json"
    output.write_text(json.dumps(report, indent=2) + "\n")
    publish_summary(report)
    print("Paired summaries", report["paired"], "Observations", report["observations"], flush=True)


def publish_summary(report):
    """Small packaged analytical summary; no individual trips or station database."""
    comparisons = []
    for budget in (12, 20):
        losses = {label: [] for label in ("No Action", "Inventory MILP", "Demand-aware")}
        for group in report["groups"].values():
            for label in losses:
                losses[label].extend(row["unmet_total"] for row in group["budgets"][str(budget)]["plans"][label]["paths"])
        p = report["paired"][str(budget)]
        comparisons.append({"Budget": budget, "No Action losses": float(np.mean(losses["No Action"])),
                            "Inventory MILP losses": float(np.mean(losses["Inventory MILP"])),
                            "Demand-aware losses": float(np.mean(losses["Demand-aware"])),
                            "Paired difference": p["mean"],
                            "95% date-bootstrap": f"[{p['bootstrap_95'][0]:.3f}, {p['bootstrap_95'][1]:.3f}]",
                            "Worse periods": p["worse"], "Periods": p["periods"]})
    summary = dict(comparison=comparisons, observations=report["observations"],
                   protocol=report["protocol"], input_hashes=report["input_hashes"])
    (HERE.parent / "src/bikebalance/data/final_validation.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
