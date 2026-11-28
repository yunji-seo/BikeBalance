"""Offline integration and failure tests for actual dynamic planning."""
from dataclasses import replace
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from bikebalance import gbfs, live_demand, live_planning as live, service_optimize as service
from bikebalance.experiments import summarize_plan
from bikebalance.forecast import HistoricalDemand, TZ
from bikebalance.optimize import OptimizationResult, StageReport
from bikebalance.service_optimize import validate_rebalancing

ISSUE = pd.Timestamp("2026-11-26T17:00:00Z")


@pytest.fixture
def observation():
    s = gbfs.load_snapshot()
    frame = s.stations.copy()
    frame["available_bikes"] = [0, 2] + [0] * 16
    frame["available_docks"] = 2 - frame.available_bikes
    frame["usable_capacity"] = frame["nominal_capacity"] = 2
    frame["default_target"] = 1
    frame["last_reported"] = ISSUE
    return gbfs.Snapshot(frame, "live", ISSUE.to_pydatetime(), ISSUE.to_pydatetime())


@pytest.fixture
def model(observation):
    ids = observation.stations.station_id.tolist()
    rides = pd.DataFrame({
        "ride_id": ["one", "two", "three"], "origin": [ids[0]] * 3, "destination": [None] * 3,
        "started_at": pd.date_range("2026-08-03 12:05", periods=3, freq="min", tz=TZ),
        "ended_at": pd.date_range("2026-08-03 12:10", periods=3, freq="min", tz=TZ)})
    return HistoricalDemand(rides, ids, train_start=live_demand.TRAIN_START,
                            train_end=pd.Timestamp("2026-08-04", tz=TZ),
                            available_at=live_demand.AVAILABLE_AT)


@pytest.mark.parametrize("budget", [0, 1, 2])
def test_four_dynamic_plans_conserve_stock_obey_budget_and_score_identical_paths(observation, model, budget):
    before = observation.stations.copy(deep=True)
    r = live.generate(observation, model, budget, clock=lambda: ISSUE)
    assert r.issue == ISSUE and len(r.strategies) == 4
    for strategy in r.strategies.values():
        checked = validate_rebalancing(r.scenario, strategy.plan.transfers)
        stock = checked.evaluation.stations
        assert sum(s.final_bikes for s in stock) == 2
        assert all(0 <= s.final_bikes <= 2 for s in stock)
        assert checked.evaluation.bikes_moved <= budget
        assert strategy.summary == summarize_plan(r.scenario, strategy.plan.transfers, r.forecast.paths)
        assert strategy.planning_seconds >= 0 and strategy.scoring_seconds >= 0
    aware = r.strategies["Demand-aware"].summary
    assert aware["bikes_moved"] == budget  # deliberately binding
    assert aware["means"]["unmet_pickups"] == 3 - budget
    assert r.elapsed_seconds >= sum(s.planning_seconds + s.scoring_seconds for s in r.strategies.values())
    pd.testing.assert_frame_equal(observation.stations, before)
    table = live.station_table(r, "Demand-aware")
    assert table["Post-transfer bikes"].sum() == 2
    assert table["Simulated unmet pickups"].sum() == 3 - budget
    assert table["Residual to half capacity"].abs().sum() == aware["total_deviation"]
    if budget == 0:
        assert all(s.plan.transfers == () for s in r.strategies.values())
        assert r.service_search.status == "global_bound"


@pytest.mark.parametrize("fault", ["archive", "reason", "stale", "future", "missing", "duplicate",
                                   "unknown", "negative", "docks", "capacity", "nominal"])
def test_unusable_snapshot_is_rejected_before_forecasting(observation, fault):
    s = observation
    if fault == "archive":
        s.source = "archive"
    elif fault == "reason":
        s.fallback_reason = "network unavailable"
    elif fault == "stale":
        s.stations.loc[0, "last_reported"] = ISSUE - pd.Timedelta(seconds=901)
    elif fault == "future":
        s.status_time = ISSUE + pd.Timedelta(seconds=61)
    elif fault == "missing":
        s.stations = s.stations.iloc[:-1]
    elif fault in ("duplicate", "unknown"):
        s.stations.loc[0, "station_id"] = s.stations.loc[1, "station_id"] if fault == "duplicate" else "unknown"
    else:
        field, value = {"negative": ("available_bikes", -1), "docks": ("available_docks", 8),
                        "capacity": ("usable_capacity", 0), "nominal": ("nominal_capacity", 1)}[fault]
        s.stations.loc[0, field] = value
    with pytest.raises(ValueError):
        live.generate(s, None, 12, clock=lambda: ISSUE)


def test_freshness_is_checked_again_after_computation(observation, model):
    ticks = iter([ISSUE, ISSUE + pd.Timedelta(seconds=901)])
    with pytest.raises(ValueError, match="stale"):
        live.generate(observation, model, 0, clock=lambda: next(ticks))


def test_forecast_id_mismatch_rejected(observation, model):
    model.ids = model.ids[:-1]
    with pytest.raises(ValueError, match="station IDs"):
        live.generate(observation, model, 0, clock=lambda: ISSUE)


def test_inventory_infeasibility_is_reported_not_mislabeled_as_a_plan(monkeypatch, observation, model):
    failed = OptimizationResult(1, 16, None, StageReport(2, "infeasible", issue="unexpected infeasibility"), None)
    monkeypatch.setattr(live, "optimize", lambda *a, **k: failed)
    result = live.generate(observation, model, 1, clock=lambda: ISSUE)
    inventory = result.strategies["Inventory MILP"]
    assert inventory.plan is None and inventory.summary is None
    assert inventory.status == "No validated plan"
    assert result.inventory_solver.stage1.status == 2
    assert result.strategies["Demand-aware"].plan is not None
    assert pd.isna(live.comparison_table(result).set_index("Strategy").loc["Inventory MILP", "Bikes moved"])


def test_soft_deadline_keeps_valid_no_action_and_reports_no_certificate(monkeypatch, observation, model):
    scenario = live.Scenario.from_frame(observation.stations, budget=1)
    count = iter(range(100))
    monkeypatch.setattr(service, "perf_counter", lambda: next(count))
    result = service.optimize_service(scenario, model.forecast(ISSUE).paths, time_limit=.01)
    assert result.status == "time_limit"
    assert result.plan.transfers == () and not result.global_optimal
    assert result.loss.mean_pickups == 3
    validate_rebalancing(scenario, result.plan.transfers)


@pytest.mark.parametrize("value", [0, -1, True, float("nan"), float("inf"), "2"])
def test_bad_soft_limits_are_rejected(observation, model, value):
    with pytest.raises(ValueError, match="time_limit"):
        service.optimize_service(live.Scenario.from_frame(observation.stations, budget=1),
                                 model.forecast(ISSUE).paths, time_limit=value)


@pytest.mark.parametrize("fault", [None, "stale", "incomplete", "closed", "infeasible", "offline"])
def test_gbfs_to_live_planning_admission(fault):
    docs = {name: json.loads((gbfs.ARCHIVE / f"{name}.json").read_bytes()) for name in gbfs.FEEDS}
    epoch = int(ISSUE.timestamp())
    for document in docs.values():
        document["last_updated"] = epoch
    for row in docs["station_status"]["data"]["stations"]:
        row["last_reported"] = epoch
    selected = next(row for row in docs["station_status"]["data"]["stations"]
                    if row["station_id"] in gbfs._read_cohort())
    if fault == "stale":
        selected["last_reported"] -= 901
    elif fault == "incomplete":
        docs["station_status"]["data"]["stations"].remove(selected)
    elif fault == "closed":
        selected["is_renting"] = 0
    elif fault == "infeasible":
        selected["num_bikes_available"] = 10000

    def fetch(url):
        if fault == "offline":
            raise OSError("offline fixture")
        if url == gbfs.DISCOVERY:
            return {"version": "1.1", "data": {"en": {"feeds": [
                {"name": key, "url": f"https://fixture.test/{key}"} for key in gbfs.FEEDS]}}}
        return docs[url.rsplit("/", 1)[-1]]

    snapshot = gbfs.load_snapshot(live=True, fetch=fetch, clock=lambda: epoch)
    if fault is None:
        assert live.require_live(snapshot, ISSUE) == ISSUE
    else:
        assert snapshot.source == "archive" and snapshot.fallback_reason
        with pytest.raises(ValueError, match="archived fallback"):
            live.require_live(snapshot, ISSUE)


def test_source_download_hash_cache_and_atomic_failure(monkeypatch, tmp_path):
    raw = b"verified fixture"
    monkeypatch.setattr(live_demand, "SHA256", live_demand.sha256(raw).hexdigest())
    monkeypatch.setattr(live_demand, "urlopen", lambda *a, **k: BytesIO(raw))
    result = live_demand.source_file(tmp_path)
    assert result.read_bytes() == raw and len(list(tmp_path.iterdir())) == 1
    monkeypatch.setattr(live_demand, "urlopen", lambda *a, **k: pytest.fail("cache caused download"))
    assert live_demand.source_file(tmp_path) == result
    result.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="hash differs"):
        live_demand.source_file(tmp_path)
    with pytest.raises(ValueError, match="hash differs"):
        live_demand.source_file(tmp_path / "other", existing=result)
    monkeypatch.setattr(live_demand, "urlopen", lambda *a, **k: BytesIO(b"wrong download"))
    failed_dir = tmp_path / "failed"
    with pytest.raises(ValueError, match="hash differs"):
        live_demand.source_file(failed_dir)
    assert list(failed_dir.iterdir()) == []


def test_parser_preserves_internal_and_external_links_and_training_cutoff(tmp_path):
    path = tmp_path / "source.zip"
    csv = ("ride_id,started_at,ended_at,start_station_id,end_station_id\n"
           "internal,2026-08-03 12:01:00,2026-08-03 12:11:00,X,Y\n"
           "external,2026-08-03 12:02:00,2026-08-03 12:12:00,X,Z\n"
           "outside,2026-08-03 12:00:00,2026-08-03 12:01:00,Z,W\n"
           "future,2026-09-01 12:00:00,2026-09-01 12:11:00,Y,X\n")
    with ZipFile(path, "w") as archive:
        archive.writestr("trips.csv", csv)
    t = live_demand.read_trips(path, pd.Series({"X": "A", "Y": "B"}))
    assert len(t) == 3 and pd.isna(t.set_index("ride_id").loc["external", "destination"])
    model = HistoricalDemand(t, ["A", "B"], train_start=live_demand.TRAIN_START,
                             train_end=live_demand.TRAIN_END, available_at=live_demand.AVAILABLE_AT)
    assert len(model.pickups) == 2
    f = model.forecast(ISSUE)
    assert all(start + pd.Timedelta(hours=1) <= model.end <= model.available_at <= f.issue
               for start in f.historical_starts)
    assert any(j.origin == "A" and j.destination == "B" for p in f.paths for j in p.journeys)


@pytest.mark.parametrize("issue", ["2026-11-26 12:17:31", "2026-11-27 23:30", "2026-11-29 23:30"])
def test_live_clock_windows_and_day_type_boundaries(model, issue):
    # Expand the empty historical coverage to the frozen full-August interval.
    model.end = live_demand.TRAIN_END
    current = pd.Timestamp(issue, tz=TZ)
    f = model.forecast(current)
    for start in f.historical_starts:
        a = pd.date_range(start, periods=60, freq="min").tz_convert(TZ)
        b = pd.date_range(current, periods=60, freq="min")
        assert list(zip(a.hour, a.minute, a.dayofweek >= 5)) == list(zip(b.hour, b.minute, b.dayofweek >= 5))


def test_unsupported_dst_transition_stops_explicitly(model):
    model.end = live_demand.TRAIN_END
    with pytest.raises(ValueError, match="no complete matching"):
        model.forecast("2026-11-01T01:30:00-04:00")


def test_dashboard_repeated_interactions_invalidate_and_preserve_modes(monkeypatch, observation, model):
    import live_view
    original = gbfs.load_snapshot
    calls = []

    def fetch(*, live=False, **kwargs):
        calls.append(live)
        return observation if live else original(**kwargs)

    monkeypatch.setattr(gbfs, "load_snapshot", fetch)
    monkeypatch.setattr(live, "now", lambda: ISSUE)
    monkeypatch.setattr(live_view, "get_model", lambda: model)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
    app.selectbox[0].select("Live Planning").run()
    assert not app.exception and calls == [False]
    app.button(key="live_refresh").click().run()
    assert not app.exception and calls == [False, True]
    app.number_input(key="live_budget").set_value(0).run()
    app.button(key="live_generate").click().run()
    assert not app.exception
    assert app.session_state["live_result"].scenario.budget == 0
    assert len(app.get("plotly_chart")) == 2
    assert not any("Map unavailable" in item.value for item in app.warning)
    assert any("moves no bikes" in item.value for item in app.info)
    app.radio(key="live_strategy").set_value("No Action").run()
    assert calls == [False, True]  # radio reruns do not fetch or regenerate
    app.number_input(key="live_budget").set_value(1).run()
    assert "live_result" not in app.session_state
    assert any("Inputs changed" in item.value for item in app.info)
    app.button(key="live_generate").click().run()
    assert not app.exception and app.session_state["live_result"].scenario.budget == 1
    app.button(key="live_refresh").click().run()
    assert not app.exception and "live_result" not in app.session_state
    assert calls == [False, True, True]
    # A later outage removes the current result and explicitly disables planning.
    monkeypatch.setattr(gbfs, "load_snapshot", lambda **k: replace(original(), fallback_reason="fixture outage"))
    app.button(key="live_refresh").click().run()
    assert not app.exception and app.button(key="live_generate").disabled
    assert any("NOT LIVE" in item.value for item in app.error)
    app.selectbox[0].select("Four-station example").run()
    assert not app.exception and app.session_state["comparison"].plans["MILP"].evaluation.bike_km == 6
    app.selectbox[0].select("Demand-aware comparison").run()
    assert not app.exception
    assert app.dataframe[0].value.set_index("Strategy").loc["Demand-aware", "Simulated total"] == 1.25


def test_dashboard_expired_observation_clears_result(monkeypatch, observation, model):
    import live_view
    monkeypatch.setattr(gbfs, "load_snapshot", lambda **k: observation)
    monkeypatch.setattr(live, "now", lambda: ISSUE)
    monkeypatch.setattr(live_view, "get_model", lambda: model)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
    app.selectbox[0].select("Live Planning").run()
    app.button(key="live_refresh").click().run()
    app.number_input(key="live_budget").set_value(0).run()
    app.button(key="live_generate").click().run()
    assert "live_result" in app.session_state
    monkeypatch.setattr(live, "now", lambda: ISSUE + pd.Timedelta(seconds=901))
    app.run()
    assert not app.exception and "live_result" not in app.session_state
    assert app.button(key="live_generate").disabled
    assert any("stale" in item.value for item in app.warning)
