"""Station-level observations; gap-qualified estimates never fill unknown periods."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import gbfs, live_demand
from .forecast import TZ
from .historical import _extra, load_availability
from .historical_replay import START, STOP, SOURCES

GAP_MINUTES = (2, 5, 10)


def load_archive(cache_dir, existing_dir=None):
    name = "202610-blue-bikes-stats.parquet"
    spec = json.loads(SOURCES.read_text(encoding="utf-8"))[name]
    path = live_demand.source_file(cache_dir, None if existing_dir is None else Path(existing_dir)/name,
                                  filename=name, url=spec["url"], sha256_digest=spec["sha256"])
    return load_availability(path)


def period_rows(archive, start=START, stop=STOP):
    if start >= stop:
        raise ValueError("An increasing observation period is required")
    a = archive.rows.loc[archive.rows.seen.ge(start) & archive.rows.seen.lt(stop)].copy()
    local = a.seen.dt.tz_convert(TZ)
    a["date"] = local.dt.strftime("%Y-%m-%d")
    a["hour"] = local.dt.hour
    a["day_type"] = np.where(local.dt.dayofweek.ge(5), "Weekend", "Weekday")
    a["empty"] = a.bikes.eq(0)
    a["full"] = a.free.eq(0)
    return a


def intervals(rows, gap_minutes=5):
    """Consecutive raw rows only. Right endpoint is never a substitute for a bad row."""
    if gap_minutes not in GAP_MINUTES:
        raise ValueError("Use a prespecified gap threshold: 2, 5 or 10 minutes")
    a = rows.sort_values(["station_id", "seen"], kind="stable").copy()
    following = a.groupby("station_id", sort=False).shift(-1)
    seconds = (following.seen-a.seen).dt.total_seconds()
    okay = (a.invalid.eq("") & following.invalid.eq("") & seconds.gt(0)
            & seconds.le(gap_minutes*60) & following.source_time.gt(a.source_time)
            & following.usable_capacity.eq(a.usable_capacity)
            & following.nominal_capacity.eq(a.nominal_capacity))
    result = a.loc[okay, ["station_id", "seen", "bikes", "free"]].copy()
    result["end"] = following.loc[okay, "seen"]
    result["minutes"] = seconds.loc[okay]/60
    for state, field in (("empty", "bikes"), ("full", "free")):
        result[state+"_minutes"] = result.minutes * a.loc[okay, field].eq(0)
        result[state+"_right_minutes"] = result.minutes * following.loc[okay, field].eq(0)
    return result


def duration_summary(rows, total_minutes, gap_minutes=5):
    a = intervals(rows, gap_minutes)
    admitted = float(a.minutes.sum())
    result = dict(gap_minutes=gap_minutes, intervals=len(a), admitted_minutes=admitted,
                  unknown_minutes=max(0., float(total_minutes)-admitted),
                  coverage_fraction=admitted/total_minutes if total_minutes else None)
    for state in ("empty", "full"):
        minutes = float(a[state+"_minutes"].sum())
        result[state+"_minutes"] = minutes
        result[state+"_right_minutes"] = float(a[state+"_right_minutes"].sum())
        result[("pickup" if state == "empty" else "return")+"_availability"] = (
            1-minutes/admitted if admitted else None)
    return result


def cluster_interval(rows, column, replicates=2000):
    """Ratio-of-sums bootstrap over dates, preserving within-day dependence."""
    daily = rows.groupby("date")[column].agg(["sum", "count"])
    if len(daily) < 2:
        return None
    rng = np.random.default_rng(20261127)
    draws = rng.integers(0, len(daily), size=(replicates, len(daily)))
    values = daily["sum"].to_numpy()[draws].sum(axis=1)/daily["count"].to_numpy()[draws].sum(axis=1)
    return [float(x) for x in np.quantile(values, [.025, .975])]


def point_summary(rows):
    valid = rows.loc[rows.invalid.eq("")]
    result = dict(records=len(rows), valid_records=len(valid), rejected_records=len(rows)-len(valid),
                  observed_days=int(valid.date.nunique()),
                  hours_with_valid_observations=int(valid.seen.dt.floor("h").nunique()))
    for state in ("empty", "full"):
        result[state+"_fraction"] = float(valid[state].mean()) if len(valid) else None
        result[state+"_date_cluster_interval"] = cluster_interval(valid, state)
    result["pickup_available_fraction"] = 1-result["empty_fraction"] if len(valid) else None
    result["return_available_fraction"] = 1-result["full_fraction"] if len(valid) else None
    return result


def summarize(archive, start=START, stop=STOP):
    a = period_rows(archive, start, stop)
    station_minutes = (stop-start).total_seconds()/60
    station_hours = station_minutes/60
    stations = []
    for key in archive.ids:
        g = a.loc[a.station_id.eq(key)]
        gaps = g.seen.diff().dt.total_seconds().dropna()
        row = dict(station_id=key, name=key if g.empty else g.iloc[-1]["name"], **point_summary(g))
        row.update(hours_without_valid_observations=station_hours-row["hours_with_valid_observations"],
                   valid_hour_fraction=row["hours_with_valid_observations"]/station_hours,
                   gap_median_seconds=None if gaps.empty else float(gaps.median()),
                   gap_p95_seconds=None if gaps.empty else float(gaps.quantile(.95)),
                   gap_max_seconds=None if gaps.empty else float(gaps.max()),
                   capacity_changes=int((g.usable_capacity.ne(g.usable_capacity.shift())
                                         & g.usable_capacity.shift().notna()).sum()),
                   durations=[duration_summary(g, station_minutes, gap) for gap in GAP_MINUTES])
        stations.append(row)
    valid = a.loc[a.invalid.eq("")]
    patterns = []
    for (hour, day_type), g in valid.groupby(["hour", "day_type"]):
        patterns.append(dict(hour=int(hour), day_type=day_type, records=len(g),
                             empty_fraction=float(g["empty"].mean()),
                             full_fraction=float(g.full.mean())))
    extra = a.extra.map(_extra)
    ebikes = pd.to_numeric(extra.map(lambda x:x.get("ebikes")), errors="coerce")
    nominal = pd.to_numeric(a.nominal_capacity, errors="coerce")
    above = a.usable_capacity.gt(nominal)
    repeated = a.groupby(["station_id", "source_time"])[["bikes", "free"]].nunique().max(axis=1)
    return dict(protocol="docs/availability-protocol.md", start=start.isoformat(), stop=stop.isoformat(),
                stations=stations, records=len(a), valid_records=len(valid), rejected_records=len(a)-len(valid),
                station_hours=len(archive.ids)*station_hours,
                station_hours_with_valid_observations=sum(s["hours_with_valid_observations"] for s in stations),
                rejected_reasons=a.loc[a.invalid.ne(""), "invalid"].value_counts().to_dict(),
                source_lag_seconds=(a.seen-a.source_time).dt.total_seconds().quantile([0,.5,.95,1]).to_dict(),
                capacity_semantics=dict(above_nominal=int(above.sum()),
                    below_nominal=int(a.usable_capacity.lt(nominal).sum()),
                    above_nominal_equal_to_ebike_count=int((above & (a.usable_capacity-nominal).eq(ebikes)).sum()),
                    above_nominal_without_ebikes=int((above & ebikes.eq(0)).sum()),
                    repeated_provider_times_with_different_counts=int(repeated.gt(1).sum())),
                durations=[duration_summary(a, station_minutes*len(archive.ids), gap) for gap in GAP_MINUTES],
                patterns=patterns)
