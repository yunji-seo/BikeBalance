import json

import pytest

from bikebalance import recipe
from bikebalance.demo import four_station_frame
from bikebalance.optimize import optimize
from bikebalance.scenario import Scenario


def test_recipe_replays_edited_targets_budget_and_objectives():
    base = Scenario.from_frame(four_station_frame(), budget=2)
    edited = base.with_budget(1).with_targets({"X": 2})
    restored = recipe.loads(recipe.dumps(edited), base)
    assert restored == edited
    assert optimize(restored).plan.evaluation == optimize(edited).plan.evaluation


@pytest.mark.parametrize("field", ["initial_bikes", "usable_capacity", "lat", "station_id"])
def test_recipe_rejects_different_snapshot(field):
    base = Scenario.from_frame(four_station_frame(), budget=2)
    record = json.loads(recipe.dumps(base))
    record["stations"][0][field] = "unknown" if field == "station_id" else 1
    with pytest.raises(ValueError):
        recipe.loads(json.dumps(record), base)


@pytest.mark.parametrize("payload", ["not json", "{}", "null", "[]"])
def test_recipe_malformed(payload):
    with pytest.raises(ValueError):
        recipe.loads(payload, Scenario.from_frame(four_station_frame(), budget=2))


def test_uploaded_recipe_applies_budget_targets_and_reruns(monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    import streamlit as st
    from streamlit.testing.v1 import AppTest
    from bikebalance.gbfs import load_snapshot
    base = Scenario.from_frame(load_snapshot().stations, budget=20)
    edited = base.with_targets({base.stations[0].station_id: 0})
    monkeypatch.setattr(st, "file_uploader", lambda *a, **k: SimpleNamespace(getvalue=lambda: recipe.dumps(edited)))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
    next(b for b in app.button if b.label == "Apply saved scenario").click().run()
    assert not app.exception
    assert app.session_state["comparison"].scenario == edited
    assert app.number_input[0].value == 20
