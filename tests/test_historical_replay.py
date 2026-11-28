"""Historical as-of integrity, leakage separation, physics and UI regressions (offline)."""
from dataclasses import replace
import json
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from bikebalance import gbfs, historical as hist, historical_replay as replay, live_planning as live
from bikebalance.experiments import summarize_plan
from bikebalance.forecast import HistoricalDemand, TZ, DemandPath, Journey
from bikebalance.live_demand import TRAIN_START, TRAIN_END, AVAILABLE_AT
from bikebalance.service_optimize import validate_rebalancing

ISSUE = pd.Timestamp("2026-10-08T12:00:00Z")
IDS = tuple(sorted(["f834a7d1-0de8-11e7-991c-3863bb43a7d0", "f83513a7-0de8-11e7-991c-3863bb43a7d0",
                    "0208190e-851c-417d-8bc7-1b218db97fbf", "70f20fcb-8e63-4015-9007-b97c525ab0a9"]))


def raw_row(key, seen=None, bikes=0, free=2, **extra):
    seen = ISSUE-pd.Timedelta(minutes=2) if seen is None else seen
    fields = dict(uid=key, renting=1, returning=1, virtual=False, slots=2,
                  last_updated=(seen-pd.Timedelta(seconds=10)).isoformat())
    fields.update(extra)
    return dict(nuid=key, tag="blue-bikes", timestamp=seen.tz_localize(None), extra=json.dumps(fields),
                bikes=bikes, free=free, latitude=42.36, longitude=-71.09+IDS.index(key)*.001, name=key)


@pytest.fixture
def raw():
    a = pd.DataFrame([raw_row(k, bikes=2 if i==1 else 0, free=0 if i==1 else 2) for i,k in enumerate(IDS)])
    a["timestamp"] = a.timestamp.dt.as_unit("us")  # archive precision must not be confused with ns
    return a


def make_trips(day, ids=IDS):
    return pd.DataFrame({
        "ride_id":["1","2","3"], "origin":[ids[0]]*3, "destination":[None]*3,
        "started_at":pd.date_range(day+" 08:05",periods=3,freq="min",tz=TZ),
        "ended_at":pd.date_range(day+" 08:10",periods=3,freq="min",tz=TZ)})


@pytest.fixture
def data(raw):
    archive = hist.AvailabilityArchive(raw, IDS)
    model = HistoricalDemand(make_trips("2026-08-03"), IDS, train_start=TRAIN_START,
                             train_end=pd.Timestamp("2026-08-04",tz=TZ), available_at=AVAILABLE_AT)
    trips = replay.ObservedTrips(make_trips("2026-10-08"), IDS)
    return replay.ReplayData(archive,archive.calendar([ISSUE]),model,trips,{},.01)


def test_latest_asof_uses_both_observation_clocks_and_excludes_future(raw):
    future = raw_row(IDS[0], ISSUE+pd.Timedelta(seconds=1), bikes=100, free=0)
    archive = hist.AvailabilityArchive(pd.concat([raw,pd.DataFrame([future])],ignore_index=True),IDS)
    r = archive.reconstruct(ISSUE)
    assert r.eligible and r.max_age_seconds == 130 and r.collector_spread_seconds == 0
    assert r.stations.available_bikes.sum() == 2
    assert r.stations.seen.le(ISSUE).all() and r.stations.source_time.le(ISSUE).all()
    assert archive.calendar([ISSUE]).eligible.tolist() == [True]


@pytest.mark.parametrize("change", [{"renting":0},{"returning":0},{"virtual":True},{"slots":1},
                                    {"slots":None},{"uid":"wrong"},{"last_updated":"bad time"}])
def test_invalid_latest_blocks_earlier_valid_observation(raw, change):
    row = raw_row(IDS[0], ISSUE-pd.Timedelta(seconds=20),**change)
    archive = hist.AvailabilityArchive(pd.concat([raw,pd.DataFrame([row])],ignore_index=True),IDS)
    r = archive.reconstruct(ISSUE)
    assert not r.eligible and r.invalid == 1 and "invalid_latest" in r.reasons
    assert not archive.calendar([ISSUE]).eligible.iloc[0]


@pytest.mark.parametrize("age,eligible", [(900,True),(901,False)])
def test_provider_freshness_boundary(raw, age, eligible):
    fields = json.loads(raw.loc[0,"extra"])
    fields["last_updated"] = (ISSUE-pd.Timedelta(seconds=age)).isoformat()
    raw.loc[0,"extra"] = json.dumps(fields)
    # Equalize clocks across the network so freshness is the only changing criterion.
    for i in raw.index:
        e = json.loads(raw.loc[i,"extra"])
        e["last_updated"] = fields["last_updated"]
        raw.loc[i,"extra"] = json.dumps(e)
    r = hist.AvailabilityArchive(raw,IDS).reconstruct(ISSUE)
    assert r.eligible == eligible


def test_future_provider_timestamp_and_missing_station_rejected(raw):
    fields = json.loads(raw.loc[0,"extra"])
    fields["last_updated"] = (ISSUE+pd.Timedelta(seconds=1)).isoformat()
    raw.loc[0,"extra"] = json.dumps(fields)
    r = hist.AvailabilityArchive(raw.iloc[:-1],IDS).reconstruct(ISSUE)
    assert not r.eligible and r.missing == 1 and r.stale == 1 and r.invalid == 1


def test_unknown_collection_time_fails_closed(raw):
    raw.loc[0,"timestamp"] = pd.NaT
    with pytest.raises(ValueError,match="collector timestamps"):
        hist.AvailabilityArchive(raw,IDS)


def test_latest_counts_and_capacity_must_be_integers(raw):
    raw["bikes"] = raw.bikes.astype(object)
    raw.loc[0,"bikes"] = True
    assert hist.AvailabilityArchive(raw,IDS).reconstruct(ISSUE).invalid == 1


def test_missing_optional_field_does_not_coerce_other_rows_to_invalid_floats(raw):
    fields=json.loads(raw.loc[0,"extra"])
    fields.pop("slots")
    raw.loc[0,"extra"]=json.dumps(fields)
    r=hist.AvailabilityArchive(raw,IDS).reconstruct(ISSUE)
    assert r.invalid == 1


def test_conflicting_duplicate_collection_rejected_but_identical_duplicate_safe(raw):
    duplicate=pd.concat([raw,raw.iloc[[0]]],ignore_index=True)
    assert hist.AvailabilityArchive(duplicate,IDS).reconstruct(ISSUE).eligible
    duplicate.loc[len(duplicate)-1,"bikes"]=1
    duplicate.loc[len(duplicate)-1,"free"]=1
    assert not hist.AvailabilityArchive(duplicate,IDS).reconstruct(ISSUE).eligible


def test_network_spread_gate_even_with_fresh_observations(raw):
    old=raw_row(IDS[0],ISSUE-pd.Timedelta(seconds=850))
    raw=pd.concat([raw.iloc[1:],pd.DataFrame([old])],ignore_index=True)
    r=hist.AvailabilityArchive(raw,IDS).reconstruct(ISSUE)
    assert r.stale == 0 and "unsynchronized" in r.reasons


def test_capacity_change_before_issue_rejected_future_change_only_diagnostic(raw,data):
    old=raw_row(IDS[0],ISSUE-pd.Timedelta(minutes=10),bikes=0,free=1)
    before=hist.AvailabilityArchive(pd.concat([raw,pd.DataFrame([old])],ignore_index=True),IDS)
    assert "capacity_changed_before_issue" in before.reconstruct(ISSUE).reasons
    later=raw_row(IDS[0],ISSUE+pd.Timedelta(minutes=10),bikes=0,free=1)
    after=hist.AvailabilityArchive(pd.concat([raw,pd.DataFrame([later])],ignore_index=True),IDS)
    assert after.reconstruct(ISSUE).eligible
    actual=replay.generate(replace(data,archive=after),ISSUE,1)
    original=replay.generate(data,ISSUE,1)
    assert actual.subsequent_capacity_changed == (IDS[0],)
    for key in original.strategies:
        assert original.strategies[key].plan == actual.strategies[key].plan


def test_vector_calendar_agrees_with_independent_single_issue_path(raw):
    changes=[raw_row(IDS[0],ISSUE-pd.Timedelta(minutes=10),free=1),
             raw_row(IDS[1],ISSUE+pd.Timedelta(minutes=2),renting=0),
             raw_row(IDS[0],ISSUE+pd.Timedelta(minutes=3),free=1)]
    archive=hist.AvailabilityArchive(pd.concat([raw,pd.DataFrame(changes)],ignore_index=True),IDS)
    times=[ISSUE+pd.Timedelta(minutes=m) for m in (-30,-10,-1,0,2,5,20)]
    calendar=archive.calendar(times)
    for record,issue in zip(calendar.to_dict("records"),times):
        r=archive.reconstruct(issue)
        assert record["eligible"] == r.eligible
        assert record["reasons"] == ";".join(r.reasons)
        assert [record[k] for k in ("missing","stale","invalid","unstable_capacity")] == [
            r.missing,r.stale,r.invalid,r.unstable_capacity]


@pytest.mark.parametrize("change_age,rejected", [(120, True), (900, True), (901, False)])
def test_capacity_change_is_dated_at_detection_after_long_gap(raw, change_age, rejected):
    key = IDS[0]
    old = raw_row(key, ISSUE-pd.Timedelta(minutes=45), free=1)
    changed = raw_row(key, ISSUE-pd.Timedelta(seconds=change_age), free=2)
    # A fresh, unchanged observation must not erase the last detected change.
    fresh = raw_row(key, ISSUE-pd.Timedelta(seconds=30), free=2)
    records = pd.concat([raw.loc[raw.nuid.ne(key)], pd.DataFrame([old, changed, fresh])], ignore_index=True)
    archive = hist.AvailabilityArchive(records, IDS)
    result = archive.reconstruct(ISSUE)
    assert ("capacity_changed_before_issue" in result.reasons) == rejected
    assert archive.calendar([ISSUE]).eligible.iloc[0] == (not rejected)


def test_no_matching_station_is_unknown_not_zero_inventory(raw):
    archive=hist.AvailabilityArchive(raw.iloc[:0],IDS)
    assert archive.reconstruct(ISSUE).missing == 4
    assert not archive.calendar([ISSUE]).eligible.iloc[0]


@pytest.mark.parametrize("budget",[0,1,2])
def test_replay_budget_conservation_same_actual_path_and_binding_budget(data,budget):
    r=replay.generate(data,ISSUE,budget)
    assert r.forecast.issue == ISSUE and r.scenario.budget == budget
    for strategy in r.strategies.values():
        checked=validate_rebalancing(r.scenario,strategy.plan.transfers)
        assert checked.evaluation.bikes_moved <= budget
        assert sum(s.final_bikes for s in checked.evaluation.stations) == 2
        assert all(0<=s.final_bikes<=2 for s in checked.evaluation.stations)
        assert strategy.summary == summarize_plan(r.scenario,strategy.plan.transfers,(r.observed_path,))
    assert r.strategies["Demand-aware"].summary["bikes_moved"] == budget
    assert r.strategies["Demand-aware"].summary["means"]["unmet_total"] == 3-budget
    if budget==0:
        assert all(s.plan.transfers==() for s in r.strategies.values())
        assert r.service_search.global_optimal


def test_actual_future_trips_cannot_change_forecast_or_policy_selection(data):
    a=replay.generate(data,ISSUE,1)
    changed=make_trips("2026-10-08")
    changed["origin"]=IDS[1]
    b=replay.generate(replace(data,trips=replay.ObservedTrips(changed,IDS)),ISSUE,1)
    assert a.forecast.paths == b.forecast.paths
    for label in a.strategies:
        assert a.strategies[label].plan == b.strategies[label].plan
    assert a.strategies["No Action"].summary["means"] != b.strategies["No Action"].summary["means"]


def test_observed_trip_exact_time_and_linked_cancellation(data):
    trips=make_trips("2026-10-08")
    trips["destination"]=IDS[1]
    r=replay.generate(replace(data,trips=replay.ObservedTrips(trips,IDS)),ISSUE,0)
    assert r.observed_counts[IDS[0]]["pickups"] == 3
    assert r.observed_counts[IDS[1]]["returns"] == 3
    assert r.strategies["No Action"].summary["canceled_returns"] == 3
    assert r.strategies["No Action"].summary["means"]["unmet_returns"] == 0


def test_no_historical_substitution_and_pre_issue_model_required(data):
    with pytest.raises(ValueError,match="eligible time"):
        replay.generate(data,ISSUE+pd.Timedelta(minutes=1),1)
    data.model.available_at=ISSUE+pd.Timedelta(days=1)
    with pytest.raises(ValueError,match="available"):
        replay.generate(data,ISSUE,1)


def test_observed_path_preserves_inflight_and_half_open_endpoint(data):
    trips=make_trips("2026-10-08").iloc[:2].copy()
    trips["origin"]=IDS[0]
    trips["destination"]=IDS[1]
    trips["started_at"]=[ISSUE-pd.Timedelta(minutes=2),ISSUE+pd.Timedelta(minutes=59)]
    trips["ended_at"]=[ISSUE+pd.Timedelta(minutes=2),ISSUE+pd.Timedelta(minutes=60)]
    path=replay.ObservedTrips(trips,IDS).path(ISSUE)
    assert len(path.journeys)==2
    assert path.journeys[0].pickup_ms<0 and path.journeys[1].return_ms==path.horizon_ms
    with pytest.raises(ValueError,match="outside"):
        data.trips.path("2026-10-29T23:30:00Z")


def test_saved_audit_and_all_unfavorable_results_are_retained():
    quality=json.loads((gbfs.DATA/"replay_quality.json").read_text())
    summary=json.loads((gbfs.DATA/"replay_summary.json").read_text())
    assert quality["full_network_eligible"] == quality["legacy_eligible"] == 0
    assert quality["restricted_eligible"] == 4
    assert set(quality["selected_ids"]) == set(IDS)
    assert set(quality["selected_ids"]) == {r["station_id"] for r in quality["ranking"][:4]}
    assert len(summary["rows"]) == 14
    assert {r["budget"] for r in summary["rows"]} == {12,20}
    assert summary["summaries"]["actual"]["12"]["worse"] == 1
    assert summary["summaries"]["actual"]["12"]["better"] == 0
    assert summary["summaries"]["fixed"]["12"]["worse"] == 1


def test_dashboard_replay_changes_invalidate_and_legacy_modes_survive(monkeypatch,data,raw):
    import historical_view
    # Two known eligible dates to exercise date/time changes without any network.
    other=ISSUE+pd.Timedelta(days=1)
    shifted=raw.copy()
    shifted["timestamp"]=shifted.timestamp+pd.Timedelta(days=1)
    for i,value in shifted.extra.items():
        e=json.loads(value)
        e["last_updated"]=(pd.Timestamp(e["last_updated"])+pd.Timedelta(days=1)).isoformat()
        shifted.loc[i,"extra"]=json.dumps(e)
    archive=hist.AvailabilityArchive(pd.concat([raw,shifted],ignore_index=True),IDS)
    data=replace(data,archive=archive,calendar=archive.calendar([ISSUE,other]))
    calls=[]
    monkeypatch.setattr(historical_view,"get_data",lambda:(calls.append(1) or data))
    monkeypatch.setattr(gbfs,"urlopen",lambda *a,**k:pytest.fail("unexpected network"))
    app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"),default_timeout=30).run()
    app.sidebar.selectbox[0].select("Historical Replay").run()
    assert not app.exception and not calls
    assert any("RESTRICTED FOUR-STATION" in w.value for w in app.warning)
    app.button(key="replay_load").click().run()
    app.number_input(key="replay_budget").set_value(0).run()
    app.button(key="replay_generate").click().run()
    assert not app.exception and len(app.get("plotly_chart"))==2
    assert app.session_state["replay_result"].scenario.budget==0
    app.radio(key="replay_strategy").set_value("No Action").run()
    assert calls==[1]
    app.number_input(key="replay_budget").set_value(1).run()
    assert "replay_result" not in app.session_state
    assert any("Inputs changed" in item.value for item in app.info)
    app.button(key="replay_generate").click().run()
    assert not app.exception and app.session_state["replay_result"].scenario.budget==1
    app.selectbox(key="replay_date").select("2026-10-09").run()
    assert "replay_result" not in app.session_state
    app.button(key="replay_generate").click().run()
    assert app.session_state["replay_result"].issue==other and not app.exception
    app.sidebar.selectbox[0].select("Four-station example").run()
    assert app.session_state["comparison"].plans["MILP"].evaluation.bike_km==6
    app.sidebar.selectbox[0].select("Live Planning").run()
    assert not app.exception and app.button(key="live_refresh")
    app.sidebar.selectbox[0].select("Demand-aware comparison").run()
    assert app.dataframe[0].value.set_index("Strategy").loc["Demand-aware","Simulated total"]==1.25


def test_dashboard_bad_historical_source_stays_retryable(monkeypatch):
    import historical_view
    monkeypatch.setattr(historical_view,"get_data",lambda:(_ for _ in ()).throw(ValueError("source hash differs")))
    app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"),default_timeout=30).run()
    app.sidebar.selectbox[0].select("Historical Replay").run()
    app.button(key="replay_load").click().run()
    assert not app.exception and any("hash differs" in e.value for e in app.error)
    assert not app.button(key="replay_load").disabled
    assert not any(b.label=="Generate replay plans" for b in app.button)
    app.run()
    assert any("hash differs" in e.value for e in app.error)
