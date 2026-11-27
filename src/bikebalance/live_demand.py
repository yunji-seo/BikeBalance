"""Prepare the frozen, validated August model without distributing raw ride records."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from zipfile import ZipFile

import pandas as pd

from . import gbfs
from .forecast import HistoricalDemand, TZ

FILENAME = "202608-bluebikes-tripdata.zip"
URL = "https://s3.amazonaws.com/hubway-data/" + FILENAME
SHA256 = "bbefb7b2d77bcd9ccaad50d1228a7226ab434c19006357a415a86f5b2dc18c23"
TRAIN_START = pd.Timestamp("2026-08-03", tz=TZ)
TRAIN_END = pd.Timestamp("2026-09-01", tz=TZ)
AVAILABLE_AT = pd.Timestamp("2026-09-10", tz=TZ)


def digest(path):
    with Path(path).open("rb") as stream:
        return sha256(stream.read()).hexdigest()


def source_file(cache_dir, existing=None, *, filename=None, url=None, sha256_digest=None):
    """Reuse only a hash-verified input; otherwise download atomically to local cache."""
    filename = FILENAME if filename is None else filename
    url = URL if url is None else url
    expected = SHA256 if sha256_digest is None else sha256_digest
    if existing is not None and Path(existing).is_file():
        if digest(existing) != expected:
            raise ValueError("Historical source hash differs; refusing unverified training data")
        return Path(existing)
    cache = Path(cache_dir)
    target = cache / filename
    if target.is_file():
        if digest(target) != expected:
            raise ValueError("Cached historical source hash differs; remove the corrupt local cache file")
        return target
    cache.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=cache, suffix=".download", delete=False) as output:
            temporary = Path(output.name)
            with urlopen(url, timeout=30) as response:
                shutil.copyfileobj(response, output)
        if digest(temporary) != expected:
            raise ValueError("Downloaded historical source hash differs")
        temporary.replace(target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return target


def station_codes():
    """Use the frozen ID/short-code mapping, after verifying its archive hashes."""
    snapshot = gbfs.load_snapshot()
    info = json.loads((gbfs.ARCHIVE / "station_information.json").read_bytes())
    directory = pd.DataFrame(info["data"]["stations"]).set_index("station_id")
    selected = directory.loc[snapshot.stations.station_id, "short_name"]
    if selected.isna().any() or not selected.is_unique:
        raise ValueError("Historical station codes must be complete and unique")
    return pd.Series(selected.index.to_numpy(), index=selected.to_numpy())


def read_trips(path, codes):
    """Same endpoint/time normalization as the validated demand study, with no extraction."""
    fields = ["ride_id", "started_at", "ended_at", "start_station_id", "end_station_id"]
    parts = []
    with ZipFile(path) as archive:
        members = [name for name in archive.namelist() if "/" not in name and name.endswith(".csv")]
        if len(members) != 1:
            raise ValueError("Expected one root trip CSV in historical archive")
        with archive.open(members[0]) as stream:
            for frame in pd.read_csv(stream, usecols=fields, dtype=str, chunksize=100_000):
                frame["origin"] = frame.start_station_id.map(codes)
                frame["destination"] = frame.end_station_id.map(codes)
                parts.append(frame.loc[frame.origin.notna() | frame.destination.notna(),
                                       ["ride_id", "started_at", "ended_at", "origin", "destination"]])
    trips = pd.concat(parts, ignore_index=True)
    for field in ("started_at", "ended_at"):
        trips[field] = pd.to_datetime(trips[field], format="mixed").dt.tz_localize(TZ).dt.tz_convert("UTC")
    return trips


def load_model(cache_dir, existing=None):
    source = source_file(cache_dir, existing)
    codes = station_codes()
    return HistoricalDemand(read_trips(source, codes), codes.values, train_start=TRAIN_START,
                            train_end=TRAIN_END, available_at=AVAILABLE_AT)
