"""Prespecified point-state validation; future observations are scoring data only."""
from collections import Counter
from time import perf_counter

import numpy as np
import pandas as pd

from .availability import cluster_interval
from .forecast import DemandPath, Journey, TZ, utc
from .historical import MAX_AGE
from .historical_replay import START, STOP
from .scenario import Scenario, Station
from .simulation import replay


def candidate_pairs(archive, issues=None, start=START, stop=STOP):
    issues = pd.date_range(start, stop, freq="h", inclusive="left") if issues is None else [utc(t) for t in issues]
    accepted, reasons = [], Counter()
    for key in archive.ids:
        group = archive.groups.get(key)
        for issue in issues:
            if group is None or group.empty:
                reasons["missing_initial"] += 1
                continue
            times = archive.times[key]
            initial_index = int(np.searchsorted(times, issue.value, side="right"))-1
            if initial_index < 0:
                reasons["missing_initial"] += 1
                continue
            initial = group.iloc[initial_index]
            if initial.invalid:
                reasons["invalid_initial"] += 1
                continue
            if not (0 <= (issue-initial.seen).total_seconds() <= MAX_AGE
                    and 0 <= (issue-initial.source_time).total_seconds() <= MAX_AGE):
                reasons["stale_initial"] += 1
                continue
            left = np.searchsorted(times, (issue+pd.Timedelta(minutes=25)).value, side="left")
            right = np.searchsorted(times, (issue+pd.Timedelta(minutes=35)).value, side="right")
            choices = np.arange(left, right)
            choices = choices[times[choices] < stop.value]
            if not len(choices):
                reasons["missing_followup"] += 1
                continue
            # Timestamp-only selection, even when the closest row is invalid.
            final_index = int(choices[np.argmin(abs(times[choices]-(issue+pd.Timedelta(minutes=30)).value))])
            final = group.iloc[final_index]
            chain = group.iloc[initial_index:final_index+1]
            if final.invalid or final.source_time <= issue:
                reasons["invalid_followup"] += 1
            elif chain.invalid.ne("").any():
                reasons["invalid_intermediate"] += 1
            elif chain.usable_capacity.nunique() != 1 or chain.nominal_capacity.nunique() != 1:
                reasons["capacity_changed"] += 1
            elif chain.source_time.diff().dt.total_seconds().lt(0).any():
                reasons["provider_clock_reversed"] += 1
            elif chain.seen.diff().dt.total_seconds().gt(MAX_AGE).any():
                reasons["unsupported_gap"] += 1
            else:
                accepted.append(dict(station_id=key, issue=issue, initial=initial, final=final))
    return accepted, dict(reasons)


def project(path, key, stop_ms):
    if not 0 < stop_ms <= path.horizon_ms:
        raise ValueError("Point prediction lies outside forecast path")
    return DemandPath(stop_ms, tuple(Journey(j.origin if j.origin == key else None,
                                           j.destination if j.destination == key else None,
                                           j.pickup_ms, j.return_ms)
                                    for j in path.journeys if key in (j.origin, j.destination)))


def predict(initial, paths, elapsed_ms):
    key, capacity = initial.station_id, int(initial.usable_capacity)
    scenario = Scenario((Station(key, int(initial.bikes), capacity, capacity//2,
                                 initial.latitude, initial.longitude),), 0)
    stocks = np.array([replay(scenario, project(p, key, elapsed_ms+1)).stations[key].remaining for p in paths])
    if not len(stocks):
        raise ValueError("Prediction requires at least one historical path")
    return dict(predicted_bikes=float(stocks.mean()), p_empty=float((stocks == 0).mean()),
                p_full=float((stocks == capacity).mean()),
                bikes_p05=float(np.quantile(stocks,.05)), bikes_p95=float(np.quantile(stocks,.95)))


def scores(rows):
    if not len(rows):
        return dict(pairs=0, dates=0)
    error = rows.predicted_bikes-rows.observed_bikes
    baseline_error = rows.initial_bikes-rows.observed_bikes
    result = dict(pairs=len(rows), dates=int(rows.date.nunique()), inventory_mae=float(error.abs().mean()),
                  inventory_rmse=float(np.sqrt((error**2).mean())), inventory_bias=float(error.mean()),
                  persistence_mae=float(baseline_error.abs().mean()),
                  persistence_rmse=float(np.sqrt((baseline_error**2).mean())))
    paired = rows[["date"]].copy()
    paired["difference"] = error.abs()-baseline_error.abs()
    result["mae_difference_interval"] = cluster_interval(paired,"difference")
    for state in ("empty", "full"):
        observed, probability, persistence = rows["observed_"+state], rows["p_"+state], rows["initial_"+state]
        result[state] = dict(observed_fraction=float(observed.mean()), predicted_probability=float(probability.mean()),
                             brier=float(((probability-observed)**2).mean()),
                             persistence_brier=float(((persistence-observed)**2).mean()))
        paired["difference"] = (probability-observed)**2-(persistence-observed)**2
        result[state]["brier_difference_interval"] = cluster_interval(paired,"difference")
        paired["difference"] = probability-observed
        result[state]["probability_minus_observed_interval"] = cluster_interval(paired,"difference")
    return result


def validate(archive, model, issues=None):
    started = perf_counter()
    if tuple(sorted(model.ids)) != archive.ids:
        raise ValueError("Forecast and availability station IDs differ")
    pairs, excluded = candidate_pairs(archive, issues)
    records = []
    # Group by issue to fit no model and build each unchanged August forecast only once.
    by_issue = {}
    for pair in pairs:
        by_issue.setdefault(pair["issue"], []).append(pair)
    for issue, batch in sorted(by_issue.items()):
        forecast = model.forecast(issue, horizon_minutes=60)
        for pair in batch:
            initial, final, key = pair["initial"], pair["final"], pair["station_id"]
            elapsed = int((final.seen-issue).total_seconds()*1000)
            provider_elapsed = int((final.source_time-issue).total_seconds()*1000)
            prediction = predict(initial, forecast.paths, elapsed)
            source_prediction = predict(initial, forecast.paths, provider_elapsed)
            local = issue.tz_convert(TZ)
            volume = float(forecast.expected.loc[key, ["pickups","returns"]].sum())
            records.append(dict(station_id=key, name=initial["name"], issue=issue.isoformat(),
                date=str(local.date()), hour=local.hour, day_type="Weekend" if local.dayofweek >= 5 else "Weekday",
                demand_band="<2" if volume < 2 else "2–<6" if volume < 6 else ">=6", forecast_hourly_endpoints=volume,
                initial_seen=initial.seen.isoformat(), initial_source=initial.source_time.isoformat(),
                followup_seen=final.seen.isoformat(), followup_source=final.source_time.isoformat(),
                initial_bikes=int(initial.bikes), observed_bikes=int(final.bikes), capacity=int(initial.usable_capacity),
                initial_empty=int(initial.bikes == 0), initial_full=int(initial.free == 0),
                observed_empty=int(final.bikes == 0), observed_full=int(final.free == 0),
                paths=len(forecast.paths), **prediction,
                **{"provider_"+k:v for k,v in source_prediction.items()}))
    rows = pd.DataFrame(records)
    grouped = {}
    if len(rows):
        for field in ("name", "hour", "day_type", "demand_band"):
            grouped[field] = [dict(group=str(key), **scores(g)) for key,g in rows.groupby(field)]
        sensitivity = rows.copy()
        for column in ("predicted_bikes", "p_empty", "p_full"):
            sensitivity[column] = rows["provider_"+column]
        clock_scores = scores(sensitivity)
    else:
        clock_scores = scores(rows)
    return dict(candidates=len(records)+sum(excluded.values()), exclusions=excluded, overall=scores(rows),
                provider_clock_sensitivity=clock_scores, groups=grouped, records=records,
                runtime_seconds=perf_counter()-started)
