"""Read a complete GBFS 1.1 snapshot or fall back to the verified archive."""

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from http.client import HTTPException
import json
from pathlib import Path
from time import time
from urllib.parse import urlsplit
from urllib.request import urlopen

import pandas as pd


DATA = Path(__file__).parent / "data"
ARCHIVE = DATA / "snapshots" / "2026-10-24"
DISCOVERY = "https://gbfs.bluebikes.com/gbfs/gbfs.json"
FEEDS = ("station_information", "station_status")
MAX_AGE = 15 * 60
CLOCK_SKEW = 60


class SnapshotError(ValueError):
    """The source cannot supply a complete, trustworthy cohort."""


@dataclass
class Snapshot:
    stations: pd.DataFrame
    source: str
    information_time: datetime
    status_time: datetime
    fallback_reason: str | None = None


def _integer(value, field):
    # Check before pandas can coerce nulls, floats or booleans to numeric values.
    if type(value) is not int or value < 0:
        raise SnapshotError(f"{field}: expected a nonnegative integer")
    return value


def _epoch(value, field):
    _integer(value, field)
    if not 0 < value <= 253402300799:
        raise SnapshotError(f"{field}: expected a positive Unix timestamp in seconds")
    return value


def _utc(epoch):
    return datetime.fromtimestamp(epoch, tz=timezone.utc)


def _age(epoch, reference, field, *, require_fresh=True):
    age = reference - epoch
    if age < -CLOCK_SKEW:
        raise SnapshotError(f"{field}: timestamp is in the future")
    if require_fresh and age > MAX_AGE:
        raise SnapshotError(f"{field}: stale by age ({int(age)} seconds)")


def _payload(document, label):
    if not isinstance(document, dict) or document.get("version") != "1.1":
        raise SnapshotError(f"{label}: expected GBFS version 1.1")
    data = document.get("data")
    if not isinstance(data, dict):
        raise SnapshotError(f"{label}: missing data object")
    return data


def _selected(document, name, ids):
    records = _payload(document, name).get("stations")
    if not isinstance(records, list):
        raise SnapshotError(f"{name}: missing stations array")
    selected = {}
    for row in records:
        if not isinstance(row, dict) or not isinstance(row.get("station_id"), str):
            raise SnapshotError(f"{name}: invalid station_id")
        key = row["station_id"]
        if key in ids:
            if key in selected:
                raise SnapshotError(f"{name}: duplicate station_id {key}")
            selected[key] = row
    missing = ids - selected.keys()
    if missing:
        raise SnapshotError(f"{name}: missing selected IDs {', '.join(sorted(missing))}")
    return selected


def _coordinate(value, limit, field):
    if type(value) not in (int, float) or not -limit <= value <= limit:
        raise SnapshotError(f"{field}: coordinate outside [-{limit}, {limit}]")
    return value


def _physical(row, status, key):
    if row.get("station_type") != "classic" or row.get("region_id") != "8":
        raise SnapshotError(f"{key}: expected a Cambridge classic docking station")
    for record in (row, status):
        for field in ("is_virtual_station", "is_valet_station", "valet_status"):
            if record.get(field):
                raise SnapshotError(f"{key}: unsupported {field}")
        for field in ("vehicle_docks_available", "vehicle_docks_capacity"):
            if record.get(field):
                raise SnapshotError(f"{key}: verify dock compatibility for {field}")
    for field in ("is_installed", "is_renting", "is_returning"):
        if _integer(status.get(field), f"{key} {field}") != 1:
            raise SnapshotError(f"{key}: {field} must equal 1")


def _station(row, status, key, reference, status_time):
    _physical(row, status, key)
    name = row.get("name")
    if not isinstance(name, str) or not name.strip():
        raise SnapshotError(f"{key}: missing station name")

    def count(record, field):
        return _integer(record.get(field), f"{key} {field}")

    bikes = count(status, "num_bikes_available")
    docks = count(status, "num_docks_available")
    usable = bikes + docks
    if usable == 0:
        raise SnapshotError(f"{key}: zero usable capacity")
    nominal = count(row, "capacity") if "capacity" in row else None
    if nominal is not None and usable > nominal:
        raise SnapshotError(f"{key}: usable capacity {usable} exceeds nominal {nominal}")
    optional = {
        field: count(status, field) if field in status else None
        for field in ("num_bikes_disabled", "num_docks_disabled", "num_ebikes_available")
    }
    ebikes = optional["num_ebikes_available"]
    if ebikes is not None and ebikes > bikes:
        raise SnapshotError(f"{key}: num_ebikes_available exceeds available bikes")
    reported = _epoch(status.get("last_reported"), f"{key} last_reported")
    _age(reported, reference, f"{key} last_reported")
    _age(reported, status_time, f"{key} last_reported vs status feed", require_fresh=False)
    return {
        "station_id": key, "name": name,
        "lat": _coordinate(row.get("lat"), 90, f"{key} lat"),
        "lon": _coordinate(row.get("lon"), 180, f"{key} lon"),
        "available_bikes": bikes, "available_docks": docks, "usable_capacity": usable,
        "default_target": usable // 2, "nominal_capacity": nominal,
        **optional, "last_reported": _utc(reported),
    }


def _normalize(info, status, ids, *, source, now):
    information = _selected(info, FEEDS[0], ids)
    inventory = _selected(status, FEEDS[1], ids)
    info_time = _epoch(info.get("last_updated"), "station_information.last_updated")
    status_time = _epoch(status.get("last_updated"), "station_status.last_updated")
    reference = status_time if source == "archive" else now
    _age(info_time, reference, "station_information.last_updated", require_fresh=False)
    _age(status_time, reference, "station_status.last_updated")
    # Keyed one-to-one join, ordered by opaque string ID, independent of feed order.
    rows = [_station(information[k], inventory[k], k, reference, status_time) for k in sorted(ids)]
    stations = pd.DataFrame.from_records(rows)
    stations = stations.astype({
        field: "Int64" for field in (
            "nominal_capacity", "num_bikes_disabled", "num_docks_disabled", "num_ebikes_available"
        )
    })
    return Snapshot(stations, source, _utc(info_time), _utc(status_time))


def _read_cohort():
    cohort = pd.read_csv(DATA / "cambridge_stations.csv", dtype=str, keep_default_na=False)
    ids = cohort["station_id"]
    if len(ids) != 18 or not ids.is_unique or ids.str.strip().eq("").any():
        raise SnapshotError("cohort: expected exactly 18 unique nonempty IDs")
    return set(ids)


def _get_json(url):
    with urlopen(url, timeout=10) as response:
        return json.loads(response.read())


def _live_pair(fetch):
    feeds = _payload(fetch(DISCOVERY), "discovery").get("en")
    if not isinstance(feeds, dict) or not isinstance(feeds.get("feeds"), list):
        raise SnapshotError("discovery: missing English feed list")
    urls = {}
    for item in feeds["feeds"]:
        if not isinstance(item, dict):
            raise SnapshotError("discovery: invalid feed entry")
        name = item.get("name")
        if name in FEEDS:
            url = item.get("url")
            if not isinstance(url, str) or urlsplit(url).scheme != "https" or not urlsplit(url).hostname:
                raise SnapshotError(f"discovery: invalid HTTPS URL for {name}")
            if name in urls:
                raise SnapshotError(f"discovery: duplicate {name}")
            urls[name] = url
    for name in FEEDS:
        if name not in urls:
            raise SnapshotError(f"discovery: missing {name}")
    return tuple(fetch(urls[name]) for name in FEEDS)


def _archive_pair(directory):
    manifest = json.loads((directory / "manifest.json").read_bytes())
    if not isinstance(manifest, dict) or not isinstance(manifest.get("feeds"), dict):
        raise SnapshotError("invalid archive manifest")
    pair = []
    for name in FEEDS:
        raw = (directory / f"{name}.json").read_bytes()
        entry = manifest["feeds"].get(name)
        if not isinstance(entry, dict) or sha256(raw).hexdigest() != entry.get("sha256"):
            raise SnapshotError(f"{name}: archive checksum mismatch")
        document = json.loads(raw)
        if not isinstance(document, dict) or document.get("last_updated") != entry.get("last_updated"):
            raise SnapshotError(f"{name}: archive timestamp mismatch")
        pair.append(document)
    return pair


def load_snapshot(*, live=False, fetch=_get_json, clock=time, archive=ARCHIVE):
    """Load the packaged archive by default, or try live then the whole archive.

    fetch(url) returns decoded JSON. clock() returns Unix seconds after both
    downloads. A fallback preserves the live error in Snapshot.fallback_reason.
    """
    try:
        ids = _read_cohort()
    except (ValueError, KeyError, OSError) as exc:
        raise SnapshotError(f"frozen cohort unavailable: {exc}") from exc
    reason = None
    if live:
        try:
            info, status = _live_pair(fetch)
            return _normalize(info, status, ids, source="live", now=clock())
        except (ValueError, OSError, HTTPException) as exc:
            reason = f"{type(exc).__name__}: {exc}"
    try:
        info, status = _archive_pair(Path(archive))
        snapshot = _normalize(info, status, ids, source="archive", now=None)
    except (ValueError, OSError) as exc:
        prefix = f"live failed ({reason}); " if reason else ""
        raise SnapshotError(f"{prefix}archive failed ({exc})") from exc
    snapshot.fallback_reason = reason
    return snapshot
