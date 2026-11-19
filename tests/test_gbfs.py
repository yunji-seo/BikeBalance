"""Offline acceptance tests through the loader's public entry point."""

from datetime import datetime, timezone
import json
import shutil

import pandas as pd
import pytest

from bikebalance import gbfs


STAMP = 1792864434
MASS_AVE = "986068c4-d11a-465a-b8d0-bd0960c57f51"
NUMERIC_ID = "2241260819676115550"
INFO, STATUS = gbfs.FEEDS


@pytest.fixture
def feeds():
    # Keep all raw types exactly as encoded in the real GBFS 1.1 capture.
    documents = {
        name: json.loads((gbfs.ARCHIVE / f"{name}.json").read_bytes())
        for name in gbfs.FEEDS
    }
    documents["discovery"] = {
        "version": "1.1",
        "data": {"en": {"feeds": [
            {"name": name, "url": f"https://example.test/{name}"}
            for name in gbfs.FEEDS
        ]}},
    }
    return documents


def live(documents, now=STAMP):
    def fetch(url):
        if url == gbfs.DISCOVERY:
            return documents["discovery"]
        return documents[url.rsplit("/", 1)[1]]

    return gbfs.load_snapshot(live=True, fetch=fetch, clock=lambda: now)


def record(documents, feed, key=MASS_AVE):
    return next(r for r in documents[feed]["data"]["stations"] if r["station_id"] == key)


def check_fallback(result, reason):
    assert result.source == "archive"
    assert reason in result.fallback_reason
    archive = gbfs.load_snapshot()
    assert (result.status_time, result.information_time) == (archive.status_time, archive.information_time)
    pd.testing.assert_frame_equal(result.stations, archive.stations)


def test_archived_capture():
    result = gbfs.load_snapshot(fetch=lambda url: pytest.fail("offline mode made a request"))
    assert result.source == "archive"
    assert result.fallback_reason is None
    assert result.status_time == result.information_time == datetime(2026, 10, 24, 17, 53, 54, tzinfo=timezone.utc)
    frame = result.stations.set_index("station_id")
    cohort = pd.read_csv(gbfs.DATA / "cambridge_stations.csv", dtype=str)
    assert len(frame) == len(cohort) == 18
    assert frame.index.is_unique and frame.index.is_monotonic_increasing
    assert frame.index.tolist() == sorted(cohort.station_id)
    assert cohort.municipality.eq("Cambridge").all() and cohort.station_type.eq("classic").all()
    assert NUMERIC_ID in frame.index
    row = frame.loc[MASS_AVE]
    assert (row.available_bikes, row.available_docks, row.usable_capacity) == (9, 4, 13)
    assert (row.nominal_capacity, row.default_target, row.num_bikes_disabled) == (15, 6, 1)
    assert (frame.usable_capacity == frame.available_bikes + frame.available_docks).all()
    assert (frame.default_target == frame.usable_capacity // 2).all()
    assert (frame.available_bikes - frame.default_target).abs().sum() == 79


def test_live_joins_by_id_and_ignores_feed_order(feeds):
    feeds[INFO]["data"]["stations"].reverse()
    result = live(feeds)
    assert result.source == "live" and result.fallback_reason is None
    pd.testing.assert_frame_equal(result.stations, gbfs.load_snapshot().stations)


@pytest.mark.parametrize("bikes,docks", [(0, 10), (10, 0), (9, 4)])
def test_inventory_boundaries_and_ebike_subcount(feeds, bikes, docks):
    status = record(feeds, STATUS)
    status.update(num_bikes_available=bikes, num_docks_available=docks, num_ebikes_available=min(2, bikes))
    del record(feeds, INFO)["capacity"]
    del status["num_bikes_disabled"]
    result = live(feeds)
    assert result.source == "live"
    row = result.stations.set_index("station_id").loc[MASS_AVE]
    assert row.usable_capacity == bikes + docks
    assert pd.isna(row.nominal_capacity) and pd.isna(row.num_bikes_disabled)


@pytest.mark.parametrize("feed,field,value", [
    (STATUS, "num_bikes_available", -1),
    (STATUS, "num_docks_available", 2.5),
    (STATUS, "num_bikes_available", True),
    (STATUS, "num_ebikes_available", 10),
    (STATUS, "num_bikes_disabled", "1"),
    (INFO, "capacity", 12),
    (INFO, "lat", float("nan")),
    (INFO, "lon", 181),
    (INFO, "name", "  "),
    (INFO, "region_id", "4"),
    (INFO, "station_type", "virtual"),
    (INFO, "is_virtual_station", True),
    (INFO, "is_valet_station", True),
    (STATUS, "vehicle_docks_available", [{"vehicle_type_ids": ["electric"]}]),
    (STATUS, "is_installed", 0),
    (STATUS, "is_returning", 0),
    (STATUS, "is_renting", 0),
    (STATUS, "last_reported", "yesterday"),
    (STATUS, "last_reported", STAMP - 901),
    (STATUS, "last_reported", STAMP + 61),
])
def test_invalid_selected_record_rejects_entire_pair(feeds, feed, field, value):
    # A good row in the live payload differs from the archive. It must also roll back.
    record(feeds, STATUS, NUMERIC_ID)["num_docks_available"] = 12
    record(feeds, feed)[field] = value
    check_fallback(live(feeds), MASS_AVE)


@pytest.mark.parametrize("feed,field", [
    (INFO, "lat"), (INFO, "lon"), (INFO, "station_type"),
    (STATUS, "is_returning"), (STATUS, "num_docks_available"), (STATUS, "last_reported"),
])
def test_required_field_missing(feeds, feed, field):
    del record(feeds, feed)[field]
    check_fallback(live(feeds), MASS_AVE)


@pytest.mark.parametrize("feed", [INFO, STATUS])
@pytest.mark.parametrize("defect", ["missing", "duplicate"])
def test_one_to_one_membership(feeds, feed, defect):
    rows = feeds[feed]["data"]["stations"]
    row = record(feeds, feed)
    if defect == "missing":
        rows.remove(row)
    else:
        rows.append(row.copy())
    result = live(feeds)
    check_fallback(result, MASS_AVE)
    assert defect in result.fallback_reason


def test_zero_usable(feeds):
    record(feeds, STATUS).update(num_bikes_available=0, num_docks_available=0)
    check_fallback(live(feeds), "zero usable capacity")


def test_information_can_be_old(feeds):
    feeds[INFO]["last_updated"] -= 30 * 86400
    assert live(feeds).source == "live"


def test_exact_freshness_boundaries(feeds):
    for row in feeds[STATUS]["data"]["stations"]:
        row["last_reported"] = STAMP
    assert live(feeds, now=STAMP + 900).source == "live"
    check_fallback(live(feeds, now=STAMP + 901), "station_status.last_updated")
    record(feeds, STATUS)["last_reported"] = STAMP - 900
    assert live(feeds).source == "live"
    record(feeds, STATUS)["last_reported"] = STAMP + 60
    assert live(feeds).source == "live"


@pytest.mark.parametrize("feed,stamp", [
    (INFO, None), (STATUS, -1), (INFO, STAMP + 61), (STATUS, STAMP + 61),
    (STATUS, STAMP * 1000),
])
def test_invalid_feed_time(feeds, feed, stamp):
    feeds[feed]["last_updated"] = stamp
    check_fallback(live(feeds), f"{feed}.last_updated")


@pytest.mark.parametrize("feed", ["discovery", INFO, STATUS])
def test_schema_version(feeds, feed):
    feeds[feed]["version"] = "3.0"
    check_fallback(live(feeds), "version")


def test_missing_discovery_endpoint(feeds):
    feeds["discovery"]["data"]["en"]["feeds"].pop()
    check_fallback(live(feeds), "missing station_status")


def test_transport_failure():
    def timeout(url):
        raise TimeoutError("test feed timed out")

    check_fallback(gbfs.load_snapshot(live=True, fetch=timeout), "test feed timed out")


def test_corrupt_archive_and_live_failure(tmp_path):
    shutil.copytree(gbfs.ARCHIVE, tmp_path / "capture")
    (tmp_path / "capture" / "station_status.json").write_bytes(b"{}")
    with pytest.raises(gbfs.SnapshotError, match="checksum mismatch"):
        gbfs.load_snapshot(archive=tmp_path / "capture")

    def bad_json(url):
        return json.loads("{")

    with pytest.raises(gbfs.SnapshotError, match="live failed.*JSONDecodeError.*archive failed"):
        gbfs.load_snapshot(live=True, fetch=bad_json, archive=tmp_path / "capture")
