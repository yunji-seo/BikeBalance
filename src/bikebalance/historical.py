"""Strict as-of reconstruction from CityBikes change records; no inventory imputation."""
from dataclasses import dataclass
import json
from numbers import Integral
from pathlib import Path

import numpy as np
import pandas as pd

from . import gbfs
from .forecast import TZ, utc

MAX_AGE = 900
MAX_SPREAD = 600
STABILITY_SECONDS = 900


def candidate_times():
    days = pd.date_range("2026-10-01", "2026-10-28", tz=TZ)
    return tuple(day + pd.Timedelta(minutes=minute) for day in days for minute in range(360, 1320, 15))


def legacy_times():
    return tuple(day + pd.Timedelta(hours=h, minutes=m, seconds=s)
                 for day in pd.date_range("2026-10-01", "2026-10-28", tz=TZ)
                 for h, m, s in ((8, 0, 0), (13, 53, 54), (17, 0, 0)))


def _extra(value):
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, dict) else {}
    except (TypeError, ValueError, UnicodeDecodeError):
        return {}


def _integer(value):
    return isinstance(value, Integral) and not isinstance(value, (bool, np.bool_)) and value >= 0


def normalize(raw, station_ids):
    """Retain invalid records so a later invalid observation blocks earlier valid stock."""
    required = {"nuid", "tag", "timestamp", "extra", "bikes", "free", "latitude", "longitude", "name"}
    if not required <= set(raw):
        raise ValueError("Historical availability schema is incomplete")
    a = raw.loc[raw.nuid.isin(station_ids)].reset_index(drop=True).copy()
    a["station_id"] = a.nuid
    a["seen"] = pd.to_datetime(a.timestamp, utc=True, errors="coerce")
    if a.seen.isna().any():
        raise ValueError("Unknown collector timestamps prevent safe as-of reconstruction")
    extra = pd.DataFrame(a.extra.map(_extra).tolist(), index=a.index, dtype=object)
    for field in ("uid", "last_updated", "renting", "returning", "virtual", "slots"):
        if field not in extra:
            extra[field] = None
    a["source_time"] = pd.to_datetime(extra.last_updated, format="mixed", utc=True, errors="coerce")
    a["nominal_capacity"] = extra.slots
    a["usable_capacity"] = pd.to_numeric(a.bikes, errors="coerce") + pd.to_numeric(a.free, errors="coerce")
    lag = (a.seen - a.source_time).dt.total_seconds()
    integer = a.bikes.map(_integer) & a.free.map(_integer) & extra.slots.map(_integer)
    reasons = {
        "identity": ~extra.uid.eq(a.station_id) | ~a.tag.eq("blue-bikes"),
        "service": ~(extra.renting.eq(1) & extra.returning.eq(1) & extra.virtual.eq(False)),
        "physical": ~(integer & a.usable_capacity.gt(0) & a.usable_capacity.le(pd.to_numeric(extra.slots, errors="coerce"))),
        "coordinates": ~(pd.to_numeric(a.latitude, errors="coerce").between(-90, 90)
                         & pd.to_numeric(a.longitude, errors="coerce").between(-180, 180)),
        "name": ~a.name.map(lambda x: isinstance(x, str) and bool(x.strip())),
        "provider_time": ~lag.between(0, MAX_AGE),
    }
    a["invalid"] = ""
    for key, mask in reasons.items():
        a.loc[mask, "invalid"] += key + ";"
    # Identical duplicates are harmless. Conflicting same-collection rows are ambiguous.
    compare = ["station_id", "seen", "source_time", "bikes", "free", "nominal_capacity",
               "latitude", "longitude", "name", "invalid"]
    a = a.drop_duplicates(compare).sort_values(["station_id", "seen"], kind="stable")
    conflict = a.duplicated(["station_id", "seen"], keep=False)
    a.loc[conflict, "invalid"] = a.loc[conflict, "invalid"] + ";conflicting_collection"
    return a.reset_index(drop=True)


@dataclass(frozen=True)
class Reconstruction:
    issue: pd.Timestamp
    stations: pd.DataFrame
    eligible: bool
    reasons: tuple[str, ...]
    missing: int
    stale: int
    invalid: int
    unstable_capacity: int
    collector_spread_seconds: float | None
    provider_spread_seconds: float | None
    max_age_seconds: float | None


class AvailabilityArchive:
    def __init__(self, raw, station_ids=None):
        self.ids = tuple(sorted(gbfs._read_cohort() if station_ids is None else station_ids))
        if not self.ids or len(set(self.ids)) != len(self.ids):
            raise ValueError("Distinct cohort station IDs required")
        self.rows = normalize(raw, self.ids)
        self.groups = {key: group.reset_index(drop=True) for key, group in self.rows.groupby("station_id")}
        for group in self.groups.values():
            changed = group[["usable_capacity", "nominal_capacity"]].ne(
                group[["usable_capacity", "nominal_capacity"]].shift()).any(axis=1)
            # A change is first known at the NEW observation, not the preceding
            # one. Backdating it across a long gap could admit a recent change.
            changed.iloc[0] = False  # the first observation has no comparator
            group["capacity_change_seen"] = group.seen.where(changed).ffill()
        self.times = {key: group.seen.dt.as_unit("ns").astype("int64").to_numpy()
                      for key, group in self.groups.items()}

    def subset(self, station_ids):
        ids = tuple(sorted(station_ids))
        if not ids or len(set(ids)) != len(ids) or not set(ids) <= set(self.ids):
            raise ValueError("Subset must contain distinct known cohort IDs")
        result = object.__new__(AvailabilityArchive)
        result.ids = ids
        result.rows = self.rows.loc[self.rows.station_id.isin(ids)].copy()
        result.groups = {k: self.groups[k].copy() for k in ids if k in self.groups}
        result.times = {k: self.times[k].copy() for k in ids if k in self.times}
        return result

    def reconstruct(self, issue):
        issue = utc(issue)
        latest, unstable = [], 0
        for key in self.ids:
            if key not in self.groups:
                continue
            group, times = self.groups[key], self.times[key]
            right = int(np.searchsorted(times, issue.value, side="right"))
            if not right:
                continue
            row = group.iloc[right-1]
            latest.append(row)
            if pd.notna(row.capacity_change_seen) and row.capacity_change_seen >= issue - pd.Timedelta(seconds=STABILITY_SECONDS):
                unstable += 1
        missing = len(self.ids) - len(latest)
        frame = pd.DataFrame(latest)
        stale = invalid = 0
        collector_spread = provider_spread = max_age = None
        reasons = []
        if missing:
            reasons.append("missing")
        if not frame.empty:
            ages = (issue - frame.source_time).dt.total_seconds()
            collect_ages = (issue - frame.seen).dt.total_seconds()
            stale = int((~ages.between(0, MAX_AGE) | ~collect_ages.between(0, MAX_AGE)).sum())
            invalid = int(frame.invalid.ne("").sum())
            collector_spread = float((frame.seen.max() - frame.seen.min()).total_seconds())
            provider_spread = float((frame.source_time.max() - frame.source_time.min()).total_seconds())
            max_age = None if ages.isna().all() else float(ages.max())
            if stale:
                reasons.append("stale_or_future")
            if invalid:
                reasons.append("invalid_latest")
            if collector_spread > MAX_SPREAD or provider_spread > MAX_SPREAD:
                reasons.append("unsynchronized")
        if unstable:
            reasons.append("capacity_changed_before_issue")
        if not reasons:
            frame = frame.rename(columns={"bikes": "available_bikes", "free": "available_docks",
                                           "latitude": "lat", "longitude": "lon"})
            frame["default_target"] = frame.usable_capacity // 2
            frame["last_reported"] = frame.source_time
            frame = frame.sort_values("station_id").reset_index(drop=True)
        return Reconstruction(issue, frame, not reasons, tuple(reasons), missing, stale, invalid, unstable,
                              collector_spread, provider_spread, max_age)

    def calendar(self, issues=None):
        # Vectorized as-of selection, equivalent to reconstruct(), for the full candidate calendar.
        times = pd.DatetimeIndex([utc(i) for i in (candidate_times() if issues is None else issues)])
        pieces = []
        for key, group in self.groups.items():
            indices = np.searchsorted(self.times[key], times.as_unit("ns").asi8, side="right") - 1
            valid = indices >= 0
            part = group.iloc[indices[valid]].copy()
            part["issue"] = times[valid]
            pieces.append(part)
        if not pieces:
            return pd.DataFrame([dict(issue_utc=t.isoformat(), eligible=False, reasons="missing",
                                      missing=len(self.ids), stale=0, invalid=0, unstable_capacity=0,
                                      max_age_seconds=None, collector_spread_seconds=None,
                                      provider_spread_seconds=None) for t in times])
        a = pd.concat(pieces, ignore_index=True)
        a["age"] = (a.issue - a.source_time).dt.total_seconds()
        a["stale"] = (~a.age.between(0, MAX_AGE)
                      | ~(a.issue-a.seen).dt.total_seconds().between(0, MAX_AGE)).astype(int)
        a["bad"] = a.invalid.ne("").astype(int)
        a["unstable"] = a.capacity_change_seen.ge(a.issue-pd.Timedelta(seconds=STABILITY_SECONDS)).astype(int)
        grouped = a.groupby("issue")
        c = grouped.agg(count=("station_id", "size"), stale=("stale", "sum"), invalid=("bad", "sum"),
                        unstable_capacity=("unstable", "sum"), max_age_seconds=("age", "max"))
        for col, output in (("seen", "collector_spread_seconds"), ("source_time", "provider_spread_seconds")):
            c[output] = (grouped[col].max()-grouped[col].min()).dt.total_seconds()
        c = c.reindex(times)
        c["missing"] = len(self.ids) - c["count"].fillna(0).astype(int)
        for col in ("stale", "invalid", "unstable_capacity"):
            c[col] = c[col].fillna(0).astype(int)
        c["reasons"] = ""
        for label, mask in (("missing", c.missing.gt(0)), ("stale_or_future", c.stale.gt(0)),
                            ("invalid_latest", c.invalid.gt(0)),
                            ("unsynchronized", c.collector_spread_seconds.gt(MAX_SPREAD) | c.provider_spread_seconds.gt(MAX_SPREAD)),
                            ("capacity_changed_before_issue", c.unstable_capacity.gt(0))):
            c.loc[mask, "reasons"] += label + ";"
        c["reasons"] = c.reasons.str.rstrip(";")
        c["eligible"] = c.reasons.eq("")
        c["issue_utc"] = [t.isoformat() for t in times]
        return c.drop(columns="count").reset_index(drop=True)

    def quality(self):
        a = self.rows
        age = (a.seen - a.source_time).dt.total_seconds()
        repeated = a.groupby(["station_id", "source_time"])[["bikes", "free"]].nunique().max(axis=1)
        station = []
        for key in self.ids:
            g = self.groups.get(key, a.iloc[:0])
            gaps = g.seen.diff().dt.total_seconds().dropna()
            changed = g.usable_capacity.diff().ne(0) & g.usable_capacity.shift().notna()
            station.append(dict(station_id=key, records=len(g), invalid=int(g.invalid.ne("").sum()),
                                usable_capacity_min=None if g.empty else int(g.usable_capacity.min()),
                                usable_capacity_max=None if g.empty else int(g.usable_capacity.max()),
                                capacity_changes=int(changed.sum()),
                                collection_gap_median_seconds=None if gaps.empty else float(gaps.median()),
                                collection_gap_p95_seconds=None if gaps.empty else float(gaps.quantile(.95))))
        return dict(records=len(a), stations_observed=a.station_id.nunique(),
                    invalid_records=int(a.invalid.ne("").sum()),
                    invalid_reasons=a.loc[a.invalid.ne(""), "invalid"].value_counts().to_dict(),
                    collector_provider_lag_seconds=age.quantile([0, .5, .95, 1]).to_dict(),
                    repeated_provider_timestamps_with_different_stock=int(repeated.gt(1).sum()), stations=station)


def load_availability(path):
    ids = gbfs._read_cohort()
    return AvailabilityArchive(pd.read_parquet(Path(path), filters=[("nuid", "in", sorted(ids))]), ids)
