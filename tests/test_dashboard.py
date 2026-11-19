"""Run dashboard workflows with real models and local data using Streamlit AppTest."""

from dataclasses import replace
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from bikebalance import charts, dashboard, gbfs
from bikebalance.demo import four_station_frame
from bikebalance.evaluate import evaluate
from bikebalance.optimize import StageReport, optimize
from bikebalance.scenario import Scenario


APP = Path(__file__).resolve().parents[1] / "app.py"


def open_app():
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception
    return app


def comparison_html(app):
    return next((e.proto.body for e in app.get("html") if "<table " in e.proto.body), "")


def test_archive_works_offline_and_budget_invalidates_results(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("archive workflow attempted a network request")
    monkeypatch.setattr(gbfs, "urlopen", forbidden)
    app = open_app()
    assert "Archived snapshot · 18 stations" in app.caption[0].value
    assert "24 Oct 2026, 17:53:54 UTC" in app.caption[0].value
    assert app.get("plotly_chart")
    app.number_input[0].set_value(20).run()
    assert any("outdated" in w.value for w in app.warning)
    assert not app.get("plotly_chart") and not comparison_html(app)
    app.button(key="run").click().run()
    result = app.session_state["comparison"]
    assert result.scenario.budget == 20
    assert (result.solver.plan.evaluation.bikes_moved, result.solver.plan.evaluation.total_deviation) == (14, 51)
    assert "<td>2.052329</td>" in comparison_html(app)


def test_editor_uses_ids_and_blocks_invalid_target(monkeypatch):
    seen = []
    compare = dashboard.compare
    def observe(case):
        seen.append(case)
        return compare(case)
    monkeypatch.setattr(dashboard, "compare", observe)
    app = open_app()
    snapshot = app.session_state["snapshot"]
    first = snapshot.stations.sort_values("name").iloc[0]
    # AppTest exposes the data editor's structured widget state.
    def edit(value):
        app.session_state["targets_1"] = {"edited_rows": {0: {"Target": value}},
                                          "added_rows": [], "deleted_rows": []}
        app.run()
    edit(int(first.usable_capacity) + 1)
    assert first["name"] in app.error[0].value and app.button(key="run").disabled
    assert len(seen) == 1 and not comparison_html(app)
    edit(0)
    assert not app.error and any("outdated" in w.value for w in app.warning)
    # The browser sends the current data-editor state alongside the button event.
    # AppTest has no data-editor driver, so submit that widget state explicitly.
    app.session_state["targets_1"] = {"edited_rows": {0: {"Target": 0}},
                                      "added_rows": [], "deleted_rows": []}
    app.button(key="run").click().run()
    assert len(seen) == 2
    assert next(s.target for s in seen[-1].stations if s.station_id == first.station_id) == 0


def test_switch_to_schematic_and_inspect_strategies():
    app = open_app()
    app.selectbox[0].select("Four-station example").run()
    assert app.number_input[0].value == 2
    assert app.tabs[0].label == "Line schematic"
    result = app.session_state["comparison"]
    assert result.plans["Greedy"].evaluation.bike_km == 10
    assert result.plans["MILP"].evaluation.bike_km == 6
    html = comparison_html(app)
    assert html.index("<td>MILP</td>") < html.index("<td>Greedy</td>") < html.index("<td>No Action</td>")
    app.radio[0].set_value("Greedy").run()
    rows = app.dataframe[1].value
    assert list(zip(rows.Origin, rows.Destination)) == [("Station A", "Station X"), ("Station B", "Station Y")]
    app.checkbox[0].check().run()
    assert any("Every station meets" in m.value for m in app.success)
    app.radio[0].set_value("No Action").run()
    assert any("moves no bikes" in m.value for m in app.info)
    app.selectbox[0].select("Cambridge network").run()
    assert app.number_input[0].value == 12 and app.tabs[0].label == "Station map"


def test_plans_share_scenario_and_display_scored_inventories(monkeypatch):
    case = Scenario.from_frame(four_station_frame(), budget=2, targets={"X": 2})
    calls = []
    def observe(fn):
        def wrapped(scenario):
            calls.append(scenario)
            return fn(scenario)
        return wrapped
    for name in ("no_action", "greedy", "optimize"):
        monkeypatch.setattr(dashboard, name, observe(getattr(dashboard, name)))
    result = dashboard.compare(case)
    assert len(calls) == 3 and all(s is case for s in calls)
    names = {s.station_id: s.station_id for s in case.stations}
    for name, deviation, moved, km, count, _ in dashboard.comparison_rows(result):
        plan = result.plans[name]
        score = evaluate(case, plan.transfers)
        assert (deviation, moved, km, count) == (score.total_deviation, score.bikes_moved,
                                                  f"{score.bike_km:.6f}", len(plan.transfers))
        tables = dashboard.station_table(case, plan, names).set_index("Station")
        moves = dashboard.transfer_table(case, plan, names)
        reconstructed = tables.Initial.copy()
        for row in moves.itertuples():
            reconstructed[row.Origin] -= row.Bikes
            reconstructed[row.Destination] += row.Bikes
        assert reconstructed.equals(tables.Final)
        assert (tables.Final - tables.Target).equals(tables.Residual)


@pytest.mark.parametrize("missing", [False, True])
def test_solver_limit_display(monkeypatch, missing):
    def limited(case):
        solved = optimize(case)
        return replace(solved, plan=None if missing else solved.plan,
                       stage2=StageReport(1, "Time limit reached"))
    monkeypatch.setattr(dashboard, "optimize", limited)
    app = open_app()
    expected = "No validated plan" if missing else "Balance proven · distance unproven"
    assert expected in comparison_html(app)
    assert any("Time limit reached" in x.value for x in app.text)
    assert ("MILP" in app.radio[0].options) != missing


def test_live_fallback_and_source_reset(monkeypatch):
    archive = gbfs.load_snapshot()
    def load(*, live=False):
        return replace(archive, fallback_reason="stale station record" if live else None)
    monkeypatch.setattr(gbfs, "load_snapshot", load)
    app = open_app()
    app.number_input[0].set_value(2).run()
    next(b for b in app.button if b.label == "Try live Bluebikes data").click().run()
    assert "Archived snapshot" in app.caption[0].value
    assert any("stale station record" in w.value for w in app.warning)
    assert app.number_input[0].value == 12 and not app.exception


def test_live_success_and_explicit_archive_restore(monkeypatch):
    archive = gbfs.load_snapshot()
    monkeypatch.setattr(gbfs, "load_snapshot", lambda *, live=False: replace(
        archive, source="live" if live else "archive"))
    app = open_app()
    next(b for b in app.button if b.label == "Try live Bluebikes data").click().run()
    assert "Live snapshot" in app.caption[0].value
    next(b for b in app.button if b.label == "Load saved snapshot").click().run()
    assert "Archived snapshot" in app.caption[0].value


def test_unavailable_map_leaves_tables(monkeypatch):
    def broken():
        raise OSError("street file unavailable")
    monkeypatch.setattr(charts, "_streets", broken)
    app = open_app()
    assert any("Visualization unavailable" in w.value for w in app.warning)
    assert not app.get("plotly_chart")
    assert len(app.dataframe[1].value) == 5 and len(app.dataframe[2].value) == 18


def test_failed_sources_clear_previous_results_and_allow_retry(monkeypatch):
    archive = gbfs.load_snapshot()
    def load(*, live=False):
        if live:
            raise gbfs.SnapshotError("live unavailable and archive checksum mismatch")
        return archive
    monkeypatch.setattr(gbfs, "load_snapshot", load)
    app = open_app()
    next(b for b in app.button if b.label == "Try live Bluebikes data").click().run()
    assert "checksum mismatch" in app.error[0].value
    assert not app.get("plotly_chart") and not comparison_html(app)
    next(b for b in app.button if b.label == "Load saved snapshot").click().run()
    assert comparison_html(app) and not app.error


def test_zero_budget_reports_analytical_certification():
    app = open_app()
    app.number_input[0].set_value(0).run()
    app.button(key="run").click().run()
    assert app.session_state["comparison"].solver.distance_optimal
    assert all("Certified analytically" in row.value for row in app.text)
    assert "Balance and distance proven" in comparison_html(app)
    assert any("moves no bikes" in m.value for m in app.info)
