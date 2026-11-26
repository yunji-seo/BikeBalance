"""Build the eight-week Cambridge pilot. Run from any directory after fetch.py."""
import json
from contextlib import contextmanager
from zipfile import ZipFile

import numpy as np
import pandas as pd

from fetch import HERE, MANIFEST, MONTHS, RAW, digest

DATA = HERE.parent / "src/bikebalance/data"
LOCAL = HERE / "local"
TZ = "America/New_York"
START = pd.Timestamp("2026-08-03", tz=TZ)
STOP = pd.Timestamp("2026-09-28", tz=TZ)
HOURS = pd.date_range(START, STOP, freq="h", inclusive="left").tz_convert("UTC")
KEY = ["station_id", "hour_utc"]


def cohort():
    stations = pd.read_csv(DATA / "cambridge_stations.csv", dtype={"station_id": str})
    info = json.loads((DATA / "snapshots/2026-10-24/station_information.json").read_bytes())
    directory = pd.DataFrame(info["data"]["stations"])
    stations = stations.merge(directory[["station_id", "short_name"]], on="station_id",
                              how="left", validate="one_to_one")
    assert len(stations) == 18 and stations.short_name.notna().all()
    assert stations.short_name.is_unique
    return stations


@contextmanager
def trip_stream(path):
    if path.suffix == ".zip":
        with ZipFile(path) as archive:
            member, = [n for n in archive.namelist() if "/" not in n and n.endswith(".csv")]
            with archive.open(member) as stream:
                yield stream
    else:
        with path.open("rb") as stream:
            yield stream


def trips(stations, qc):
    codes = stations.set_index("short_name").station_id
    pieces = []
    missing_ids = {"start": 0, "end": 0}
    ambiguous_names = {"start": 0, "end": 0}
    raw_count = 0
    for month in MONTHS:
        with trip_stream(next(RAW.glob(f"{month}-bluebikes-tripdata.*"))) as stream:
            for part in pd.read_csv(stream, chunksize=80_000, dtype={"start_station_id": str,
                                                                      "end_station_id": str}):
                raw_count += len(part)
                for side in missing_ids:
                    missing_ids[side] += int(part[f"{side}_station_id"].isna().sum())
                    ambiguous_names[side] += int((part[f"{side}_station_name"].isin(stations.name)
                                                  & ~part[f"{side}_station_id"].isin(codes.index)).sum())
                mask = part.start_station_id.isin(codes.index) | part.end_station_id.isin(codes.index)
                pieces.append(part.loc[mask].copy())
    t = pd.concat(pieces, ignore_index=True)
    qc.update(network_rows=raw_count, network_missing_endpoint_ids=missing_ids,
              network_cohort_name_without_cohort_code=ambiguous_names,
              cohort_candidate_rows=len(t), exact_duplicate_rows=int(t.duplicated().sum()))
    t = t.drop_duplicates().copy()
    if t.ride_id.isna().any() or t.ride_id.duplicated().any():
        raise ValueError("Missing or conflicting ride IDs in the cohort")
    for col in ["started_at", "ended_at"]:
        t[col] = pd.to_datetime(t[col], format="mixed", errors="coerce").dt.tz_localize(TZ).dt.tz_convert("UTC")
    bad = t.started_at.isna() | t.ended_at.isna() | (t.ended_at <= t.started_at)
    qc["invalid_trip_times_excluded"] = int(bad.sum())
    t = t.loc[~bad].copy()
    totals = []
    for side, col, label in [("start", "started_at", "departures"), ("end", "ended_at", "arrivals")]:
        key = t[f"{side}_station_id"]
        t[side] = key.map(codes)
        valid = t[side].notna() & t[col].between(START, STOP, inclusive="left")
        e = t.loc[valid, [side, col]].copy()
        e.columns = KEY
        e.hour_utc = e.hour_utc.dt.floor("h")
        totals.append(e.groupby(KEY).size().rename(label))
        # Audit known codes with different reported names (no automatic name-based joins).
        names = key.map(stations.set_index("short_name").name)
        qc[f"{side}_name_disagreements"] = int((valid & t[f"{side}_station_name"].ne(names)).sum())
    window = t.loc[t.started_at.between(START, STOP, inclusive="left")].copy()
    window["boundary"] = np.select(
        [window.start_station_id.isna() | window.end_station_id.isna(),
         window.start.notna() & window.end.notna(), window.start.notna()],
        ["unknown endpoint", "internal", "outbound"], default="inbound")
    qc["od_by_departure_window"] = window.boundary.value_counts().to_dict()
    # Keep both endpoints, including external IDs and same-station loops.
    od = window.groupby(["boundary", "start_station_id", "start_station_name",
                         "end_station_id", "end_station_name"], dropna=False).size().rename("rides")
    assert od.sum() == len(window)
    city = pd.read_json(RAW / "cambridge-check.json").set_index("start_station_id").rides
    sample = window.started_at.dt.tz_convert(TZ).dt.strftime("%Y-%m-%d").eq("2026-09-14")
    check = window.loc[sample].groupby("start_station_id").size().reindex(codes.index, fill_value=0)
    diff = check - city.reindex(codes.index, fill_value=0)
    qc.update(city_check_operator_departures=int(check.sum()), city_check_abs_discrepancy=int(diff.abs().sum()),
              city_check_discrepant_codes=diff[diff.ne(0)].to_dict())
    return pd.concat(totals, axis=1), od.reset_index().sort_values("rides", ascending=False)


def availability(stations, qc, *, months=MONTHS, start=START, stop=STOP):
    files = [RAW / f"{m}-blue-bikes-stats.parquet" for m in months]
    frames = [pd.read_parquet(p, filters=[("nuid", "in", stations.station_id.tolist())]) for p in files]
    a = pd.concat(frames, ignore_index=True).rename(columns={"nuid": "station_id"})
    a["seen"] = pd.to_datetime(a.timestamp, utc=True)
    a = a.loc[a.seen.between(start, stop, inclusive="left")].copy()
    qc["archive_names_disagree"] = int(a.name.ne(a.station_id.map(stations.set_index("station_id").name)).sum())
    extra = pd.DataFrame.from_records(a.extra.map(json.loads).tolist(), index=a.index)
    assert extra.uid.eq(a.station_id).all() and a.tag.eq("blue-bikes").all()
    a["source_time"] = pd.to_datetime(extra.last_updated, format="mixed", utc=True, errors="coerce")
    age = (a.seen - a.source_time).dt.total_seconds()
    good = (age.between(0, 900) & extra.renting.eq(1) & extra.returning.eq(1)
            & extra.virtual.eq(False) & a.bikes.ge(0) & a.free.ge(0))
    qc.update(archive_change_rows=len(a), rejected_status_rows=int((~good).sum()),
              stale_or_unknown_age=int((~age.between(0, 900)).sum()),
              restricted_or_unknown_service=int((~(extra.renting.eq(1) & extra.returning.eq(1))).sum()))
    a = a.loc[good].sort_values("seen").copy()
    # Count observations when visible in the archive, retaining the source clock separately.
    assert not a.duplicated(["station_id", "seen"]).any()
    a["hour_utc"] = a.seen.dt.floor("h")
    a["empty"] = a.bikes.eq(0)
    a["full"] = a.free.eq(0)
    qc.update(valid_status_rows=len(a), stations_with_status=a.station_id.nunique(),
              archive_empty_records=int(a["empty"].sum()),
              archive_full_records=int(a.full.sum()))
    grouped = a.groupby(KEY)
    last = grouped.tail(1).set_index(KEY)[["bikes", "free", "seen", "source_time"]]
    return last.rename(columns={"bikes": "last_bikes", "free": "last_free"}).join(
        grouped.agg(status_changes=("seen", "size"), observed_empty=("empty", "any"),
                    observed_full=("full", "any")))


def prior_weather(qc):
    w = pd.read_csv(RAW / "weather.csv", na_values="M")
    assert w.station.eq("BOS").all()
    w["weather_time"] = pd.to_datetime(w.valid, utc=True)
    w["precip_trace"] = w.p01i.eq("T").where(w.p01i.notna())
    w["precip_in"] = pd.to_numeric(w.p01i.replace("T", "0"))
    w = w[["weather_time", "tmpf", "sknt", "precip_in", "precip_trace"]].sort_values("weather_time")
    reports = w.groupby("weather_time")
    if reports.nunique().gt(1).any().any():
        raise ValueError("Contradictory observations at the same weather timestamp")
    qc["weather_duplicate_times_coalesced"] = int(w.weather_time.duplicated().sum())
    w = reports.first().reset_index()
    return pd.merge_asof(pd.DataFrame({"hour_utc": HOURS}), w, left_on="hour_utc",
                         right_on="weather_time", direction="backward", allow_exact_matches=False,
                         tolerance=pd.Timedelta("90min")).set_index("hour_utc")


def main():
    LOCAL.mkdir(exist_ok=True)
    for name, spec in json.loads(MANIFEST.read_text()).items():
        if digest(RAW / name) != spec["sha256"]:
            raise ValueError(f"Input checksum mismatch: {name}")
    s = cohort()
    qc = {}
    counts, od = trips(s, qc)
    grid = pd.MultiIndex.from_product([s.station_id, HOURS], names=KEY)
    p = counts.reindex(grid).fillna(0).astype(int)
    assert (p.sum() == counts.sum()).all() and p.index.is_unique
    p["net_arrivals"] = p.arrivals - p.departures
    p = p.join(availability(s, qc)).join(prior_weather(qc), on="hour_utc").reset_index()
    p = p.merge(s, validate="many_to_one").sort_values(KEY, ignore_index=True)
    p.status_changes = p.status_changes.fillna(0).astype(int)
    p["last_usable_capacity"] = p.last_bikes + p.last_free
    for col in ["observed_empty", "observed_full"]:
        p[col] = p[col].astype("boolean")
    local = p.hour_utc.dt.tz_convert(TZ)
    p["hour"] = local.dt.hour
    p["weekday"] = local.dt.weekday
    date = local.dt.date.astype(str)
    p["fall_classes_started"] = date.ge("2026-09-09")
    p["labor_day"] = date.eq("2026-09-07")
    p["registration_day"] = date.eq("2026-09-08")
    assert len(p) == 18 * 56 * 24
    assert p.groupby("station_id").size().eq(56 * 24).all()
    assert p["seen"].dropna().dt.floor("h").eq(p.loc[p.seen.notna(), "hour_utc"]).all()
    assert p.observed_empty.isna().equals(p.status_changes.eq(0))
    assert p.observed_full.isna().equals(p.status_changes.eq(0))
    assert p.loc[p.last_bikes.eq(0), "observed_empty"].all()
    assert p.loc[p.last_free.eq(0), "observed_full"].all()
    qc.update(station_hours=len(p), departures=int(p.departures.sum()), arrivals=int(p.arrivals.sum()),
              hours_with_status=int(p.last_bikes.notna().sum()), hours_with_empty=int(p.observed_empty.sum()),
              hours_with_full=int(p.observed_full.sum()), hours_with_weather=int(p.weather_time.notna().sum()),
              hours_with_precip=int(p.precip_in.notna().sum()),
              stations_with_departures=p.loc[p.departures.gt(0), "station_id"].nunique(),
              stations_with_arrivals=p.loc[p.arrivals.gt(0), "station_id"].nunique())
    p.to_parquet(LOCAL / "station_hour.parquet", index=False)
    od.to_parquet(LOCAL / "od.parquet", index=False)
    (HERE / "quality.json").write_text(json.dumps(qc, indent=2) + "\n")


if __name__ == "__main__":
    main()
