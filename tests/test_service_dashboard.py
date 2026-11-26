import json
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from bikebalance import service_dashboard as data
from bikebalance.experiments import display_candidate, expected_counts, paired_summary
from bikebalance.evaluate import Transfer
from bikebalance.forecast import DemandPath, Journey
from bikebalance.scenario import Scenario, Station


def test_service_deviation_is_to_original_targets():
    # Original target balance is perfect; a service move must worsen it by two.
    s = Scenario((Station("A", 1, 2, 1, 0, 0), Station("B", 1, 2, 1, 0, .01)), 1)
    result = display_candidate(s, (Transfer("A", "B", 1),))
    assert result.evaluation.total_deviation == 2
    assert [r.residual for r in result.evaluation.stations] == [-1, 1]


@pytest.mark.parametrize("budget,loss", [(12, 1.25), (20, 1.625)])
def test_saved_demo_reconciles_and_preserves_unfavorable_result(budget, loss):
    report = data.load_report()
    s, plans = data.report_plans(report, budget)
    rows = data.comparison_table(report, budget).set_index("Strategy")
    assert rows.loc["Demand-aware", "Simulated total"] == loss
    assert rows.loc["Inventory MILP", "Simulated total"] == 1.5
    for label, plan in plans.items():
        frame = data.station_table(report, budget, label)
        assert frame.Initial.sum() == frame["Post-transfer"].sum() == 135
        assert frame["Simulated unmet pickups"].sum() == rows.loc[label, "Simulated unmet pickups"]
        assert frame.Residual.abs().sum() == rows.loc[label, "Target deviation"]
        assert plan.evaluation.bikes_moved <= budget


@pytest.mark.parametrize("corruption", ["stock", "distance", "mean", "split", "total"])
def test_corrupt_report_rejected(tmp_path, corruption):
    report = data.load_report()
    row = report["budgets"]["20"]["plans"]["Demand-aware"]
    if corruption == "stock":
        row["inventory"][next(iter(row["inventory"]))] += 1
    elif corruption == "distance":
        row["bike_km"] += 1
    elif corruption == "mean":
        row["means"]["unmet_total"] += 1
    elif corruption == "total":
        row["paths"][0]["unmet_total"] += 1
    else:
        report["evaluation_windows"][0] = report["training_windows"][0]
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError):
        data.load_report(path)


def test_paired_interval_clusters_dates_not_station_rows():
    rows = [dict(date="a", difference=-2), dict(date="a", difference=-2),
            dict(date="b", difference=4), dict(date="b", difference=4)]
    result = paired_summary(rows)
    assert result["mean"] == 1 and result["dates"] == 2
    assert result["bootstrap_95"] == [-2, 4]
    assert result == paired_summary(rows)
    # Replicating each observation within a day doesn't create more days or narrow intervals.
    doubled = paired_summary(rows * 4)
    assert doubled["bootstrap_95"] == result["bootstrap_95"]


def test_forecast_counts_potential_returns_and_excludes_horizon_endpoint():
    path = DemandPath(10, (Journey("A", "B", 0, 5), Journey(None, "B", 2, 10)))
    assert expected_counts((path,), ("A", "B")) == {
        "A": {"pickups": 1, "returns": 0}, "B": {"pickups": 0, "returns": 1}}


def test_service_view_offline_budget_toggle_and_original_demo(monkeypatch):
    from bikebalance import gbfs
    monkeypatch.setattr(gbfs, "urlopen", lambda *a, **k: pytest.fail("unexpected network call"))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
    app.selectbox[0].select("Demand-aware comparison").run()
    assert not app.exception and len(app.get("plotly_chart")) == 2
    assert any("not observed rider failures" in i.value for i in app.info)
    table = app.dataframe[0].value.set_index("Strategy")
    assert table.loc["Demand-aware", "Simulated total"] == 1.25
    app.selectbox(key="service_budget").select(20).run()
    assert not app.exception
    assert any("reversal" in i.value for i in app.warning)
    assert app.dataframe[0].value.set_index("Strategy").loc["Demand-aware", "Simulated total"] == 1.625
    app.radio(key="service_strategy").set_value("No Action").run()
    assert any("moves no bikes" in i.value for i in app.info)
    app.selectbox[0].select("Four-station example").run()
    assert not app.exception
    assert app.session_state["comparison"].plans["MILP"].evaluation.bike_km == 6


def test_bad_service_artifact_leaves_inventory_app_available(monkeypatch):
    monkeypatch.setattr(data, "load_report", lambda: (_ for _ in ()).throw(ValueError("bad fixture")))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
    app.selectbox[0].select("Demand-aware comparison").run()
    assert not app.exception and "bad fixture" in app.error[0].value
    app.selectbox[0].select("Cambridge network").run()
    assert not app.exception and app.get("plotly_chart")
