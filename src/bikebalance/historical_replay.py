"""Historical replay with pre-issue forecasts and strictly evaluation-only observed trips."""
from dataclasses import dataclass
import json
from pathlib import Path
from time import perf_counter

import pandas as pd

from . import gbfs, live_demand, live_planning
from .experiments import expected_counts
from .forecast import HistoricalDemand, TZ, utc
from .historical import load_availability, legacy_times
from .scenario import Scenario

SOURCES = gbfs.DATA / "replay_sources.json"
START = pd.Timestamp("2026-10-01", tz=TZ).tz_convert("UTC")
STOP = pd.Timestamp("2026-10-29", tz=TZ).tz_convert("UTC")


class ObservedTrips:
    """Index actual linked rides once; never expose this index as an optimization forecast."""
    def __init__(self, trips, station_ids):
        if trips.empty:
            raise ValueError("Observed trip source is empty")
        self.ids = tuple(sorted(station_ids))
        end = trips.ended_at.max() + pd.Timedelta(milliseconds=1)
        self._index = HistoricalDemand(trips, self.ids,
            train_start=trips.ended_at.min()-pd.Timedelta(milliseconds=1), train_end=end, available_at=end)

    def path(self, issue):
        issue = utc(issue)
        if not START <= issue or issue + pd.Timedelta(hours=1) > STOP:
            raise ValueError("Replay horizon lies outside the frozen October evaluation period")
        # Exact actual source time; no matching different dates or random resampling.
        return self._index._path(issue, 60 * 60_000)


@dataclass(frozen=True)
class ReplayData:
    archive: object
    calendar: pd.DataFrame
    model: HistoricalDemand
    trips: ObservedTrips
    quality: dict
    preparation_seconds: float


def audit(archive):
    full = archive.calendar()
    legacy = archive.calendar(legacy_times())
    ranking = []
    for key in archive.ids:
        calendar = archive.subset([key]).calendar()
        rows = archive.groups.get(key)
        name = key if rows is None else rows.iloc[-1]["name"]
        ranking.append(dict(station_id=key, name=name, eligible_times=int(calendar.eligible.sum())))
    ranking.sort(key=lambda row: (-row["eligible_times"], row["station_id"]))
    ids = tuple(sorted(row["station_id"] for row in ranking[:4]))
    restricted = archive.subset(ids)
    calendar = restricted.calendar()
    report = archive.quality()
    report.update(
        full_network_candidates=len(full), full_network_eligible=int(full.eligible.sum()),
        legacy_candidates=len(legacy), legacy_eligible=int(legacy.eligible.sum()),
        rejection_combinations=full.reasons.value_counts().to_dict(),
        full_network_issue_counts={k: int(full[k].gt(0).sum())
                                  for k in ("missing", "stale", "invalid", "unstable_capacity")},
        full_network_synchronized=int((full.collector_spread_seconds.le(600)
                                       & full.provider_spread_seconds.le(600)).sum()),
        ranking=ranking, selected_ids=list(ids),
        restricted_eligible=int(calendar.eligible.sum()),
        eligible_calendar=calendar.loc[calendar.eligible].to_dict("records"),
        restriction="Fixed top four by individual qualifying availability coverage; selected before trip outcomes",
        protocol="docs/historical-replay-protocol.md")
    return restricted, calendar, report


def load_data(cache_dir, existing_dir=None):
    started = perf_counter()
    specs = json.loads(SOURCES.read_text(encoding="utf-8"))
    paths = {}
    for filename, spec in specs.items():
        existing = None if existing_dir is None else Path(existing_dir) / filename
        paths[filename] = live_demand.source_file(cache_dir, existing, filename=filename,
                                                 url=spec["url"], sha256_digest=spec["sha256"])
    archive, calendar, quality = audit(load_availability(paths["202610-blue-bikes-stats.parquet"]))
    if not calendar.eligible.any():
        raise ValueError("No eligible restricted replay times under the frozen reconstruction rules")
    ids = archive.ids
    codes = live_demand.station_codes()
    codes = codes.loc[codes.isin(ids)]
    august_path = live_demand.source_file(cache_dir, None if existing_dir is None else Path(existing_dir)/live_demand.FILENAME)
    model = HistoricalDemand(live_demand.read_trips(august_path, codes), ids,
                             train_start=live_demand.TRAIN_START, train_end=live_demand.TRAIN_END,
                             available_at=live_demand.AVAILABLE_AT)
    observed = ObservedTrips(live_demand.read_trips(paths["202610-bluebikes-tripdata.zip"], codes), ids)
    quality["input_hashes"] = {name: spec["sha256"] for name, spec in specs.items()}
    quality["training_hash"] = live_demand.SHA256
    return ReplayData(archive, calendar, model, observed, quality, perf_counter()-started)


@dataclass(frozen=True)
class HistoricalSnapshot:
    stations: pd.DataFrame
    source: str = "historical"


@dataclass(frozen=True)
class ReplayResult:
    issue: pd.Timestamp
    snapshot: HistoricalSnapshot
    reconstruction: object
    scenario: Scenario
    forecast: object
    observed_path: object
    observed_counts: dict
    strategies: dict
    inventory_solver: object
    service_search: object
    subsequent_capacity_changed: tuple[str, ...]
    elapsed_seconds: float


def generate(data, issue, budget):
    started = perf_counter()
    issue = utc(issue)
    eligible = set(data.calendar.loc[data.calendar.eligible, "issue_utc"])
    if issue.isoformat() not in eligible:
        raise ValueError("Select an eligible time from the audited historical calendar")
    reconstruction = data.archive.reconstruct(issue)
    if not reconstruction.eligible:
        raise ValueError("Historical state rejected: " + "; ".join(reconstruction.reasons))
    if tuple(sorted(data.model.ids)) != data.archive.ids or data.trips.ids != data.archive.ids:
        raise ValueError("Forecast/evaluation cohort differs from reconstructed station IDs")
    scenario = Scenario.from_frame(reconstruction.stations, budget=budget)
    forecast = data.model.forecast(issue, horizon_minutes=60)
    path = data.trips.path(issue)
    strategies, inventory, service = live_planning.compare_paths(scenario, forecast.paths, (path,))
    # Future availability is a diagnostic only: never alters stock, eligibility, forecast or plan.
    changed = []
    for row in reconstruction.stations.itertuples():
        later = data.archive.groups[row.station_id]
        later = later.loc[later.seen.gt(issue) & later.seen.lt(issue+pd.Timedelta(hours=1))]
        if (later.usable_capacity.ne(row.usable_capacity) | later.nominal_capacity.ne(row.nominal_capacity)).any():
            changed.append(row.station_id)
    snapshot = HistoricalSnapshot(reconstruction.stations.copy(deep=True))
    return ReplayResult(issue, snapshot, reconstruction, scenario, forecast, path,
                        expected_counts((path,), data.archive.ids), strategies, inventory, service,
                        tuple(changed), perf_counter()-started)
