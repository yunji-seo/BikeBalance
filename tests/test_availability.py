"""Admission, unknown time, final-state prediction and repeatable dashboard checks."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from bikebalance import availability as av, availability_validation as val, gbfs
from bikebalance.forecast import DemandPath, Journey
from bikebalance.historical import AvailabilityArchive

ISSUE = pd.Timestamp("2026-10-08T12:00:00Z")
ROOT = Path(__file__).resolve().parents[1]


def row(minute, bikes=1, free=1, **extra):
    seen = ISSUE+pd.Timedelta(minutes=minute)
    fields = dict(uid="A",renting=1,returning=1,virtual=False,slots=2,
                  last_updated=(seen-pd.Timedelta(seconds=10)).isoformat())
    fields.update(extra)
    return dict(nuid="A",tag="blue-bikes",timestamp=seen.tz_localize(None),extra=json.dumps(fields),
                bikes=bikes,free=free,latitude=42.36,longitude=-71.09,name="Station A")


def archive(records):
    raw = pd.DataFrame(records)
    raw["timestamp"] = raw.timestamp.dt.as_unit("us")
    return AvailabilityArchive(raw,["A"])


def chain():
    return [row(t) for t in (-1, 5, 10, 15, 20, 25, 30)]


def model(paths=None):
    paths = (DemandPath(3_600_000,(Journey("A",None,300_000,360_000),)),) if paths is None else paths
    calls = []
    def forecast(issue, horizon_minutes):
        calls.append((issue,horizon_minutes))
        return SimpleNamespace(paths=paths, expected=pd.DataFrame({"pickups":[1.],"returns":[0.]},index=["A"]))
    return SimpleNamespace(ids=("A",),forecast=forecast,calls=calls)


def test_point_records_keep_invalid_and_exclude_end_boundary():
    a = archive([row(0,0,2),row(1,3,0),row(2,1,1)])
    rows = av.period_rows(a,ISSUE,ISSUE+pd.Timedelta(minutes=2))
    result = av.point_summary(rows)
    assert result["records"] == 2 and result["valid_records"] == 1
    assert result["empty_fraction"] == 1 and result["pickup_available_fraction"] == 0
    assert result["empty_date_cluster_interval"] is None


def test_quality_audit_handles_malformed_metadata_without_dropping_rejected_rows():
    malformed = row(1)
    malformed["extra"] = "not JSON"
    a = archive([row(0),malformed,row(2,slots="invalid")])
    result = av.summarize(a,ISSUE,ISSUE+pd.Timedelta(hours=1))
    assert result["records"] == 3 and result["valid_records"] == 1 and result["rejected_records"] == 2
    assert result["durations"][1]["admitted_minutes"] == 0


def test_duration_uses_consecutive_raw_rows_and_leaves_edges_unknown():
    a = archive([row(0,0,2),row(2,1,1),row(3,3,0),row(4),row(6,2,0)])
    result = av.duration_summary(a.rows,1440,2)
    assert result["admitted_minutes"] == 4 and result["unknown_minutes"] == 1436
    assert result["empty_minutes"] == 2 and result["empty_right_minutes"] == 0
    assert result["full_minutes"] == 0 and result["full_right_minutes"] == 2


@pytest.mark.parametrize("gap,minutes",[(2,0),(5,4),(10,4)])
def test_duration_gap_sensitivity(gap,minutes):
    assert av.duration_summary(archive([row(0),row(4)]).rows,10,gap)["admitted_minutes"] == minutes


@pytest.mark.parametrize("other",[row(2,free=0),row(2,slots=3),row(2,last_updated=(ISSUE-pd.Timedelta(seconds=10)).isoformat())])
def test_duration_rejects_capacity_or_nonadvancing_provider(other):
    assert av.intervals(archive([row(0),other]).rows).empty


def test_no_admitted_interval_has_no_availability_rate():
    result = av.duration_summary(archive([row(0),row(20)]).rows,1440)
    assert result["pickup_availability"] is None and result["unknown_minutes"] == 1440
    with pytest.raises(ValueError,match="threshold"):
        av.intervals(archive([row(0)]).rows,15)


def test_candidate_pair_asof_and_clock_precision():
    pairs,excluded = val.candidate_pairs(archive(chain()),[ISSUE])
    assert len(pairs) == 1 and not excluded
    assert pairs[0]["initial"].seen == ISSUE-pd.Timedelta(minutes=1)
    assert pairs[0]["final"].seen == ISSUE+pd.Timedelta(minutes=30)


@pytest.mark.parametrize("records,reason",[
    ([row(-1),row(0,renting=0)]+chain()[1:],"invalid_initial"),
    ([row(-16)]+chain()[1:],"stale_initial"),
    (chain()+[row(30,returning=0)],"invalid_followup"),
    (chain()+[row(12,renting=0)],"invalid_intermediate"),
    (chain()+[row(12,free=0)],"capacity_changed"),
    ([row(-1),row(30)],"unsupported_gap"),
    ([row(-1),row(24)],"missing_followup"),
    ([row(1),row(30)],"missing_initial"),
    (chain()+[row(12,last_updated=(ISSUE+pd.Timedelta(minutes=9)).isoformat())],"provider_clock_reversed"),
])
def test_candidate_exclusions_do_not_search_for_better_stock(records,reason):
    pairs,excluded = val.candidate_pairs(archive(records),[ISSUE])
    assert not pairs and excluded == {reason:1}


def test_nearest_time_tie_selects_earlier_without_using_outcomes():
    records = chain()[:-1]+[row(29,0,2),row(31,2,0)]
    pair = val.candidate_pairs(archive(records),[ISSUE])[0][0]
    assert pair["final"].bikes == 0 and pair["final"].seen.minute == 29


def test_final_state_is_not_ever_empty_and_includes_exact_event_time():
    initial = archive([row(-1,0,2)]).rows.iloc[0]
    path = DemandPath(3_600_000,(Journey(None,"A",0,1_800_000),))
    before = val.predict(initial,(path,),1_799_999)
    at = val.predict(initial,(path,),1_800_000)
    assert before["p_empty"] == 1 and at["p_empty"] == 0 and at["predicted_bikes"] == 1


def test_station_projection_preserves_same_station_link_and_external_flows():
    path = DemandPath(3_600_000,(Journey("A","A",1,5),Journey("B","A",2,6),Journey("B","C",1,7)))
    projected = val.project(path,"A",10)
    assert projected.journeys == (Journey("A","A",1,5),Journey(None,"A",2,6))
    initial = archive([row(-1,0,2)]).rows.iloc[0]
    assert val.predict(initial,(path,),9)["predicted_bikes"] == 1  # failed self-trip cancels its return
    with pytest.raises(ValueError,match="outside"):
        val.project(path,"A",3_600_001)


def test_future_stock_changes_scoring_not_prediction():
    a,b = chain(),chain()
    a[-1],b[-1] = row(30,0,2),row(30,2,0)
    m = model()
    first,second = val.validate(archive(a),m,[ISSUE]),val.validate(archive(b),m,[ISSUE])
    assert first["records"][0]["predicted_bikes"] == second["records"][0]["predicted_bikes"]
    assert first["overall"]["inventory_mae"] != second["overall"]["inventory_mae"]
    assert m.calls == [(ISSUE,60),(ISSUE,60)]


def test_empty_validation_fails_closed_and_mismatched_cohort_rejected():
    result = val.validate(archive([row(-40)]),model(),[ISSUE])
    assert result["overall"] == {"pairs":0,"dates":0} and result["records"] == []
    m = model()
    m.ids = ("B",)
    with pytest.raises(ValueError,match="IDs"):
        val.validate(archive(chain()),m,[ISSUE])


def test_date_bootstrap_is_deterministic_and_paired_scores_are_correct():
    frame = pd.DataFrame(dict(date=["a","a","b"],predicted_bikes=[0.,2.,1.],observed_bikes=[1,2,0],
         initial_bikes=[1,2,1],observed_empty=[0,0,1],observed_full=[0,1,0],initial_empty=[0,0,0],
         initial_full=[0,1,0],p_empty=[1.,0.,0.],p_full=[0.,1.,0.]))
    score = val.scores(frame)
    assert score == val.scores(frame)
    assert score["inventory_mae"] == pytest.approx(2/3)
    assert score["persistence_mae"] == pytest.approx(1/3)
    assert score["empty"]["brier"] == pytest.approx(2/3)


def test_source_hash_failure_is_not_silently_replaced(tmp_path):
    name = "202610-blue-bikes-stats.parquet"
    (tmp_path/name).write_bytes(b"bad archive")
    with pytest.raises(ValueError,match="hash|SHA|checksum"):
        av.load_archive(tmp_path/"cache",tmp_path)


def test_saved_report_reconciles_and_preserves_original_validation():
    report = json.loads((gbfs.DATA/"availability_results.json").read_text())
    q,v = report["quality"],report["validation"]
    assert report["whole_file_records"] == 109581
    assert q["records"] == q["valid_records"]+q["rejected_records"] == 98781
    assert v["candidates"] == sum(v["exclusions"].values())+len(v["records"]) == 12096
    assert len(v["records"]) == 58 and len(q["stations"]) == 18
    assert val.scores(pd.DataFrame(v["records"])) == v["overall"]
    assert report["protocol_sha256"] == hashlib.sha256(
        (ROOT/"docs/availability-protocol.md").read_text(encoding="utf-8").encode()).hexdigest()
    for d in q["durations"]:
        assert d["admitted_minutes"]+d["unknown_minutes"] == pytest.approx(18*28*1440)
        assert d["empty_minutes"] <= d["admitted_minutes"]
    assert (gbfs.DATA/"final_validation.json").is_file()


def test_dashboard_saved_results_and_repeated_station_date_gap_interactions(monkeypatch):
    import availability_view as view
    view.get_archive.clear()
    a = archive(chain())
    # Use a real cohort station key so the same controls exercise filtering and caching.
    report = json.loads((gbfs.DATA/"availability_results.json").read_text())
    key = report["quality"]["stations"][0]["station_id"]
    a.rows["station_id"] = key
    a.ids = tuple(sorted(s["station_id"] for s in report["quality"]["stations"]))
    a.groups = {key:a.rows}
    a.times = {key:a.rows.seen.dt.as_unit("ns").astype("int64").to_numpy()}
    monkeypatch.setattr(view,"get_archive",lambda:(a,.01))
    app = AppTest.from_file(str(ROOT/"app.py"),default_timeout=30).run()
    app.selectbox[0].select("Observed Availability").run()
    assert not app.exception and app.title[0].value == "Observed Availability"
    app.selectbox(key="availability_station").select(key).run()
    app.selectbox(key="availability_date").select("2026-10-08").run()
    app.button(key="availability_load").click().run()
    assert not app.exception and app.get("plotly_chart")
    app.select_slider(key="availability_gap").set_value(10).run()
    app.selectbox(key="availability_date").select("2026-10-01").run()
    assert not app.exception and any("No observations" in w.value for w in app.warning)
    app.sidebar.selectbox[0].select("Live Planning").run()
    assert not app.exception and app.title[0].value == "Live Rebalancing Planning"
    app.sidebar.selectbox[0].select("Historical Replay").run()
    assert not app.exception and app.title[0].value == "Historical Replay"
    app.sidebar.selectbox[0].select("Observed Availability").run()
    assert not app.exception


def test_dashboard_load_failure_keeps_saved_analysis(monkeypatch):
    import availability_view as view
    def fail():
        raise ValueError("checksum mismatch")
    monkeypatch.setattr(view,"get_archive",fail)
    app = AppTest.from_file(str(ROOT/"app.py"),default_timeout=30).run()
    app.selectbox[0].select("Observed Availability").run()
    app.button(key="availability_load").click().run()
    assert not app.exception and "checksum mismatch" in app.error[0].value
    assert app.dataframe and "availability_archive" not in app.session_state
    app.run()
    assert not app.exception and "checksum mismatch" in app.error[0].value


def test_dashboard_eligible_date_shortcut_is_explicit_and_needs_no_raw_source():
    app = AppTest.from_file(str(ROOT/"app.py"),default_timeout=30).run()
    app.sidebar.selectbox[0].select("Observed Availability").run()
    assert not app.exception
    app.button(key="availability_first_pair").click().run()
    assert not app.exception and app.selectbox(key="availability_date").value == "2026-10-11"
    assert app.get("plotly_chart") and "availability_archive" not in app.session_state
