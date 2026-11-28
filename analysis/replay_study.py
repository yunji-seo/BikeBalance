"""Execute every prespecified eligible date, including unfavorable counterfactual results."""
from dataclasses import asdict
import json
from pathlib import Path
from time import perf_counter

import pandas as pd

from bikebalance import gbfs, live_planning
from bikebalance.experiments import paired_summary
from bikebalance.forecast import TZ
from bikebalance.historical_replay import load_data, generate
from bikebalance.scenario import Scenario

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def main():
    data = load_data(ROOT / ".bikebalance", HERE / "raw")
    calendar = data.calendar.loc[data.calendar.eligible].copy()
    calendar["local"] = pd.to_datetime(calendar.issue_utc).dt.tz_convert(TZ)
    calendar["date"] = calendar.local.dt.strftime("%Y-%m-%d")
    calendar["distance"] = (calendar.local - (calendar.local.dt.normalize()
                            + pd.Timedelta(hours=13, minutes=53, seconds=54))).abs()
    selected = calendar.sort_values(["distance", "issue_utc"]).groupby("date", sort=True).head(1)
    selected = selected.sort_values("issue_utc")
    base = gbfs.load_snapshot().stations
    base = base.loc[base.station_id.isin(data.archive.ids)].copy()
    records, paired = [], {"actual": {12: [], 20: []}, "fixed": {12: [], 20: []}}
    started = perf_counter()
    for issue in selected.issue_utc:
        for budget in (12, 20):
            result = generate(data, issue, budget)
            fixed_s = Scenario.from_frame(base, budget=budget)
            tick = perf_counter()
            fixed, fixed_inventory, fixed_search = live_planning.compare_paths(
                fixed_s, result.forecast.paths, (result.observed_path,))
            fixed_seconds = perf_counter()-tick
            row = dict(issue_utc=issue, date=str(result.issue.tz_convert(TZ).date()), budget=budget,
                       observation_max_age=result.reconstruction.max_age_seconds,
                       collector_spread=result.reconstruction.collector_spread_seconds,
                       provider_spread=result.reconstruction.provider_spread_seconds,
                       actual_total_bikes=sum(s.initial_bikes for s in result.scenario.stations),
                       actual_total_capacity=sum(s.usable_capacity for s in result.scenario.stations),
                       fixed_total_bikes=sum(s.initial_bikes for s in fixed_s.stations),
                       fixed_total_capacity=sum(s.usable_capacity for s in fixed_s.stations),
                       subsequent_capacity_changed=list(result.subsequent_capacity_changed),
                       observed_counts=result.observed_counts,
                       forecast=result.forecast.expected.to_dict("index"),
                       actual_seconds=result.elapsed_seconds, fixed_seconds=fixed_seconds,
                       actual={k: asdict(v) | {"plan": None} for k,v in result.strategies.items()},
                       fixed={k: asdict(v) | {"plan": None} for k,v in fixed.items()},
                       actual_search={k:v for k,v in asdict(result.service_search).items() if k not in ("plan","loss")},
                       fixed_search={k:v for k,v in asdict(fixed_search).items() if k not in ("plan","loss")})
            for condition, strategies in (("actual", result.strategies), ("fixed", fixed)):
                a, b = strategies["Demand-aware"].summary, strategies["Inventory MILP"].summary
                if a is None or b is None:
                    raise RuntimeError("Missing validated plan; retain failure before summarizing")
                paired[condition][budget].append(dict(date=row["date"],
                    difference=a["means"]["unmet_total"]-b["means"]["unmet_total"]))
            records.append(row)
            print(issue, budget, "actual/fixed service-minus-MILP",
                  paired["actual"][budget][-1]["difference"], paired["fixed"][budget][-1]["difference"],
                  f"{result.elapsed_seconds:.3f}s", flush=True)
    summaries = {condition:{str(b):paired_summary(rows) for b,rows in budgets.items()}
                 for condition,budgets in paired.items()}
    report = dict(protocol="docs/historical-replay-protocol.md", cohort=list(data.archive.ids),
                  coverage=data.quality, preparation_seconds=data.preparation_seconds,
                  experiment_seconds=perf_counter()-started, summaries=summaries, records=records,
                  interpretation="Coverage-selected four-station subset; actual observed trips, simulated counterfactual failures")
    # All results are analytical summaries; no individual historical ride records.
    # Keep the original seven-date evidence, including its unfavorable case.
    output = HERE / "replay_audit_results.json"
    output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    (gbfs.DATA/"replay_quality.json").write_text(json.dumps(data.quality,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    brief = dict(summaries=summaries, periods=len(selected), budgets=[12,20], cohort=list(data.archive.ids),
                 rows=[dict(issue_utc=r["issue_utc"],budget=r["budget"],
                            actual_total_bikes=r["actual_total_bikes"],
                            actual_total_capacity=r["actual_total_capacity"],
                            actual_seconds=r["actual_seconds"],capacity_changed=len(r["subsequent_capacity_changed"]),
                            actual_difference=r["actual"]["Demand-aware"]["summary"]["means"]["unmet_total"]
                            -r["actual"]["Inventory MILP"]["summary"]["means"]["unmet_total"],
                            fixed_difference=r["fixed"]["Demand-aware"]["summary"]["means"]["unmet_total"]
                            -r["fixed"]["Inventory MILP"]["summary"]["means"]["unmet_total"]) for r in records])
    (gbfs.DATA/"replay_audit_summary.json").write_text(json.dumps(brief,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(summaries,indent=2),flush=True)


if __name__ == "__main__":
    main()
