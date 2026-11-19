"""Reproduce the forecast holdout, observation check and saved Cambridge risk scenario."""
import json
from dataclasses import replace

import numpy as np
import pandas as pd

from bikebalance.forecast import DemandPath, HistoricalDemand, Journey, TZ, backtest
from bikebalance.gbfs import ARCHIVE, load_snapshot
from bikebalance.scenario import Scenario, Station
from bikebalance.simulation import replay, simulate
from fetch import HERE, MANIFEST, RAW, digest
from pilot import LOCAL, START, STOP, cohort, trip_stream


def read_trips(filename, codes, manifest):
    path = RAW / filename
    if digest(path) != manifest[filename]["sha256"]:
        raise ValueError(f"Input hash differs: {filename}")
    parts = []
    cols = ["ride_id", "started_at", "ended_at", "start_station_id", "end_station_id"]
    with trip_stream(path) as stream:
        for t in pd.read_csv(stream, usecols=cols, dtype=str, chunksize=100_000):
            t["origin"] = t.start_station_id.map(codes)
            t["destination"] = t.end_station_id.map(codes)
            parts.append(t.loc[t.origin.notna() | t.destination.notna(),
                               ["ride_id", "started_at", "ended_at", "origin", "destination"]])
    result = pd.concat(parts, ignore_index=True)
    for col in ["started_at", "ended_at"]:
        result[col] = pd.to_datetime(result[col], format="mixed").dt.tz_localize(TZ).dt.tz_convert("UTC")
    return result


def observation_check(panel, model, start, end):
    """Score final state at the observed provider time on eligible station-hours."""
    panel = panel.sort_values(["station_id", "hour_utc"]).copy()
    fields = ["hour_utc", "seen", "source_time", "last_bikes", "last_free"]
    prior = panel.groupby("station_id")[fields].shift().add_prefix("prior_")
    p = panel.join(prior)
    issue = p.hour_utc
    p = p.loc[issue.between(start, end, inclusive="left") & issue.dt.tz_convert(TZ).dt.hour.isin([8, 17])]
    denominator = len(p)
    good = ((p.hour_utc - p.prior_hour_utc).eq(pd.Timedelta(hours=1))
            & p.prior_seen.lt(p.hour_utc)
            & (p.hour_utc - p.prior_source_time).dt.total_seconds().between(0, 900)
            & p.source_time.gt(p.hour_utc) & p.seen.lt(p.hour_utc + pd.Timedelta(hours=1))
            & (p.prior_last_bikes + p.prior_last_free).eq(p.last_bikes + p.last_free)
            & (p.last_bikes + p.last_free).gt(0))
    comparisons = []
    for issue, group in p.loc[good].groupby("hour_utc"):
        forecast = model.forecast(issue)
        for row in group.itertuples():
            key = row.station_id
            cap = int(row.last_bikes + row.last_free)
            station = Station(key, int(row.prior_last_bikes), cap, cap // 2, row.directory_lat, row.directory_lon)
            # Project to one station: other stations' contemporaneous stocks are unknown.
            scenario = Scenario((station,), 0)
            stop_ms = (row.source_time - issue).value // 1_000_000 + 1
            final = []
            for path in forecast.paths:
                local = tuple(replace(j, origin=key if j.origin == key else None,
                                      destination=key if j.destination == key else None)
                              for j in path.journeys if key in (j.origin, j.destination))
                final.append(replay(scenario, DemandPath(stop_ms, local)).stations[key].remaining)
            for state in ("empty", "full"):
                bound = 0 if state == "empty" else cap
                observed = int(row.last_bikes == bound)
                prob = np.mean(np.array(final) == bound)
                persist = int(station.initial_bikes == bound)
                comparisons.append(dict(state=state, observed=observed, predicted=prob,
                                        brier=(prob-observed)**2, persistence_brier=(persist-observed)**2))
    if not comparisons:
        return {"eligible_pairs": 0, "candidate_pairs": denominator}
    frame = pd.DataFrame(comparisons)
    return dict(eligible_pairs=len(frame)//2, candidate_pairs=denominator,
                results=frame.groupby("state").mean().round(4).to_dict("index"))


def hand_example():
    s = Scenario((Station("A", 0, 1, 0, 0, 0), Station("B", 1, 1, 0, 0, 0)), 0)
    trips = (Journey("A", "B", 0, 8), Journey(None, "A", -1, 5),
             Journey("A", "B", 10, 20), Journey("B", None, 25, 40))
    run = replay(s, DemandPath(30, trips))
    return {k: vars(v) for k, v in run.stations.items()}


def main():
    recipe = json.loads((HERE / "demand_scenario.json").read_text())
    manifest = json.loads(MANIFEST.read_text())
    snapshot = load_snapshot()
    if recipe["snapshot"] != ARCHIVE.name or pd.Timestamp(recipe["issue_utc"]) != snapshot.status_time:
        raise ValueError("saved scenario and archived snapshot timestamps differ")
    s = Scenario.from_frame(snapshot.stations, budget=0)
    codes = cohort().set_index("short_name").station_id
    aug = read_trips("202608-bluebikes-tripdata.zip", codes, manifest)
    val, test = pd.Timestamp("2026-09-10", tz=TZ), pd.Timestamp("2026-09-14", tz=TZ)
    model = HistoricalDemand(aug, codes.values, train_start=START,
                             train_end=pd.Timestamp("2026-09-01", tz=TZ), available_at=val)
    panel = pd.read_parquet(LOCAL / "station_hour.parquet")
    accuracy = backtest(model, panel, validation_start=val, test_start=test, stop=STOP)
    check = observation_check(panel, model, test, STOP)
    sep = read_trips("202609-bluebikes-tripdata.csv", codes, manifest)
    final = HistoricalDemand(pd.concat([aug, sep], ignore_index=True), codes.values,
                             train_start=recipe["training_start"], train_end=recipe["training_end"],
                             available_at=recipe["model_available_at"])
    forecast = final.forecast(recipe["issue_utc"], recipe["horizon_minutes"])
    risk = simulate(s, forecast.sample(recipe["replications"], recipe["seed"]))
    exact_mean = simulate(s, forecast.paths).network["mean"]
    station = forecast.expected.add_prefix("forecast_").join(risk.station)
    station.insert(0, "name", snapshot.stations.set_index("station_id").name)
    station.to_csv(LOCAL / "demand_risk.csv", float_format="%.5f")
    report = dict(accuracy=accuracy.round(4).to_dict("records"), observed_check=check,
                  example=hand_example(), historical_windows=len(forecast.paths),
                  forecast=forecast.expected.sum().round(4).to_dict(),
                  exact_path_means=exact_mean.to_dict(),
                  network=risk.network.round(4).to_dict("index"),
                  simulated_counts=risk.runs.mean().round(4).to_dict(),
                  stations=station[["name", "unmet_pickups", "unmet_returns", "p_ever_empty",
                                    "p_ever_full", "remaining"]].round(4).to_dict("index"))
    (HERE / "demand_results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(accuracy.to_string(index=False), risk.network.to_string(), sep="\n")


if __name__ == "__main__":
    main()
