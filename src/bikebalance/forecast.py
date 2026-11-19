"""Empirical station demand forecasts and linked trip paths from matching past windows."""
from dataclasses import dataclass
from numbers import Integral

import numpy as np
import pandas as pd

from .scenario import nonnegative_int

TZ = "America/New_York"
MINUTE_MS = 60_000


def utc(value):
    stamp = pd.Timestamp(value)
    if pd.isna(stamp) or stamp.tzinfo is None or stamp.microsecond % 1000 or stamp.nanosecond:
        raise ValueError("expected a timezone-aware timestamp on the millisecond grid")
    return stamp.tz_convert("UTC")


@dataclass(frozen=True)
class Journey:
    """Relative event times in milliseconds. None is an endpoint outside modeled stock."""
    origin: str | None
    destination: str | None
    pickup_ms: int
    return_ms: int

    def __post_init__(self):
        if self.origin is None and self.destination is None:
            raise ValueError("journey needs a modeled endpoint")
        for key in (self.origin, self.destination):
            if key is not None and (not isinstance(key, str) or not key.strip()):
                raise ValueError("invalid endpoint")
        if any(isinstance(t, bool) or not isinstance(t, Integral)
               for t in (self.pickup_ms, self.return_ms)) or self.return_ms <= self.pickup_ms:
            raise ValueError("journey needs integer times and positive duration")


@dataclass(frozen=True)
class DemandPath:
    horizon_ms: int
    journeys: tuple[Journey, ...]

    def __post_init__(self):
        if not nonnegative_int(self.horizon_ms, "horizon_ms"):
            raise ValueError("horizon must be positive")
        object.__setattr__(self, "journeys", tuple(self.journeys))
        if not all(isinstance(j, Journey) for j in self.journeys):
            raise ValueError("expected Journey records")


@dataclass(frozen=True)
class Forecast:
    issue: pd.Timestamp
    station_ids: tuple[str, ...]
    historical_starts: tuple[pd.Timestamp, ...]
    paths: tuple[DemandPath, ...]
    expected: pd.DataFrame  # station-indexed potential pickups and returns over the horizon

    def sample(self, repetitions, seed):
        """Draw whole, equally weighted network paths with replacement."""
        n = nonnegative_int(repetitions, "repetitions")
        if not n:
            raise ValueError("at least one replication is required")
        rng = np.random.Generator(np.random.PCG64(nonnegative_int(seed, "seed")))
        return tuple(self.paths[i] for i in rng.integers(len(self.paths), size=n))


def _clock_signature(start, length):
    # Check each real clock-hour boundary, including across DST and local midnight.
    ticks = pd.date_range(start.floor("h"), (start + length - pd.Timedelta(milliseconds=1)).floor("h"), freq="h")
    local = ticks.tz_convert(TZ)
    return tuple(zip(local.hour, local.dayofweek >= 5))


class HistoricalDemand:
    """Fit on completed rides from files released by available_at; no live features."""

    def __init__(self, trips, station_ids, *, train_start, train_end, available_at):
        self.start, self.end, self.available_at = map(utc, (train_start, train_end, available_at))
        if not self.start < self.end <= self.available_at:
            raise ValueError("require train_start < train_end <= available_at")
        ids = tuple(station_ids)
        if not ids or any(not isinstance(k, str) or not k.strip() for k in ids) or len(set(ids)) != len(ids):
            raise ValueError("expected distinct nonempty string station IDs")
        self.ids = tuple(sorted(ids))
        times = {}
        for col in ("started_at", "ended_at"):
            if not isinstance(trips[col].dtype, pd.DatetimeTZDtype) or trips[col].isna().any():
                raise ValueError(f"{col} must contain aware timestamps")
            times[col] = trips[col].dt.tz_convert("UTC")
        keep = times["ended_at"].between(self.start, self.end, inclusive="left")
        t = trips.loc[keep].sort_values("ride_id").copy()
        if t.ride_id.isna().any() or not t.ride_id.is_unique or (t.ended_at <= t.started_at).any():
            raise ValueError("invalid historical ride ID or duration")
        for col in ("origin", "destination"):
            if not t[col].dropna().isin(self.ids).all():
                raise ValueError("normalize out-of-cohort endpoints to None")
        if (t.origin.isna() & t.destination.isna()).any():
            raise ValueError("historical ride needs at least one cohort endpoint")
        self.origins = t.origin.astype(object).where(t.origin.notna(), None).tolist()
        self.destinations = t.destination.astype(object).where(t.destination.notna(), None).tolist()
        for col in ("started_at", "ended_at"):
            if (t[col].dt.as_unit("ns").astype("int64") % 1_000_000).any():
                raise ValueError("expected millisecond trip timestamps")
        self.pickups = t.started_at.dt.as_unit("ms").astype("int64").to_numpy()
        self.returns = t.ended_at.dt.as_unit("ms").astype("int64").to_numpy()
        self.pick_order = np.argsort(self.pickups)
        self.return_order = np.argsort(self.returns)
        self.sorted_pick = self.pickups[self.pick_order]
        self.sorted_return = self.returns[self.return_order]
        self.internal = np.flatnonzero((t.origin.notna() & t.destination.notna()).to_numpy())
        self.internal_pick = self.pickups[self.internal]
        self.internal_return = self.returns[self.internal]
        counts = pd.DataFrame({"pickups": t.loc[t.started_at >= self.start, "origin"].value_counts(),
                               "returns": t.destination.value_counts()})
        self.hourly_average = counts.reindex(self.ids).fillna(0) / ((self.end - self.start).total_seconds() / 3600)

    def _path(self, start, duration):
        a = start.value // 1_000_000
        bounds = [a, a + duration]
        i, j = np.searchsorted(self.sorted_pick, bounds)
        k, l = np.searchsorted(self.sorted_return, bounds)
        records = []
        # Internal rides already in flight that span the whole window still carry a bike.
        through = self.internal[(self.internal_pick < a) & (self.internal_return >= bounds[1])]
        touched = np.union1d(self.pick_order[i:j], self.return_order[k:l])
        for idx in np.union1d(touched, through):
            u, v = self.origins[idx], self.destinations[idx]
            p, r = int(self.pickups[idx] - a), int(self.returns[idx] - a)
            if ((u is not None and 0 <= p < duration) or (v is not None and 0 <= r < duration)
                    or (u is not None and v is not None and p < 0 and r >= duration)):
                records.append(Journey(u, v, p, r))
        return DemandPath(duration, tuple(records))

    def forecast(self, issue, horizon_minutes=60):
        issue = utc(issue)
        minutes = nonnegative_int(horizon_minutes, "horizon_minutes")
        if not minutes or issue < self.available_at:
            raise ValueError("positive horizon and a model available by issue time required")
        length = pd.Timedelta(minutes=minutes)
        signature = _clock_signature(issue, length)
        wall = issue.tz_convert(TZ).tz_localize(None)
        days = pd.date_range(self.start.tz_convert(TZ).date(), self.end.tz_convert(TZ).date())
        local_starts = days + (wall - wall.normalize())
        # Both folds of a repeated hour are legitimate historical windows.
        starts = set()
        for fold in (True, False):
            dates = local_starts.tz_localize(TZ, ambiguous=fold, nonexistent="NaT").dropna()
            starts.update(dates.tz_convert("UTC"))
        matches = tuple(s for s in sorted(starts) if self.start <= s and s + length <= self.end
                        and _clock_signature(s, length) == signature)
        if not matches:
            raise ValueError("no complete matching historical window for this horizon and clock pattern")
        paths = tuple(self._path(s, minutes * MINUTE_MS) for s in matches)
        totals = {key: [0, 0] for key in self.ids}
        for path in paths:
            for trip in path.journeys:
                if trip.origin is not None and 0 <= trip.pickup_ms < path.horizon_ms:
                    totals[trip.origin][0] += 1
                if trip.destination is not None and 0 <= trip.return_ms < path.horizon_ms:
                    totals[trip.destination][1] += 1
        expected = pd.DataFrame.from_dict(totals, orient="index", columns=["pickups", "returns"]) / len(matches)
        expected.index.name = "station_id"
        return Forecast(issue, self.ids, matches, paths, expected)


def backtest(model, observations, *, validation_start, test_start, stop):
    """Score a frozen model on disjoint, complete station-hour grids using MAE."""
    first, split, end = map(utc, (validation_start, test_start, stop))
    if not model.available_at <= first < split < end or any(t != t.floor("h") for t in (first, split, end)):
        raise ValueError("expected ordered hourly cutoffs after model availability")
    actual = observations.set_index(["hour_utc", "station_id"])[["departures", "arrivals"]]
    actual.columns = ["pickups", "returns"]
    results = []
    for label, a, b in (("validation", first, split), ("test", split, end)):
        times = pd.date_range(a, b, freq="h", inclusive="left")
        grid = pd.MultiIndex.from_product([times, model.ids], names=actual.index.names)
        truth = actual.reindex(grid)
        if truth.isna().any().any() or (truth < 0).any().any():
            raise ValueError("incomplete or invalid scoring grid")
        errors = {"station_average": np.zeros(2), "station_clock": np.zeros(2)}
        for issue in times:
            y = truth.loc[issue].to_numpy()
            for name, frame in (("station_average", model.hourly_average),
                                ("station_clock", model.forecast(issue).expected)):
                errors[name] += np.abs(frame.loc[list(model.ids)].to_numpy() - y).sum(axis=0)
        for name, total in errors.items():
            results.append(dict(split=label, model=name, station_hours=len(grid),
                                pickup_mae=total[0] / len(grid), return_mae=total[1] / len(grid)))
    return pd.DataFrame(results)
