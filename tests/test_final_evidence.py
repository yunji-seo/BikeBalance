"""Regression guard for the frozen evidence, including unfavorable periods."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from bikebalance.experiments import display_candidate, paired_summary
from bikebalance.evaluate import Transfer
from bikebalance.gbfs import load_snapshot
from bikebalance.scenario import Scenario

ROOT = Path(__file__).resolve().parents[1]


def test_october_evaluation_has_full_prespecified_grid_and_no_training_overlap():
    r = json.loads((ROOT / "analysis/final_results.json").read_text())
    assert len(r["groups"]) == 6
    all_dates = set()
    for name, group in r["groups"].items():
        fit = pd.to_datetime(group["training_windows"], utc=True)
        held = pd.to_datetime(group["evaluation_windows"], utc=True)
        assert max(fit) < min(held)
        assert set(fit.month) == {8} and set(held.month) == {10}
        assert len(held) == (20 if name.startswith("weekday") else 8)
        all_dates.update(held.tz_convert("America/New_York").date)
        for budget, result in group["budgets"].items():
            s = Scenario.from_frame(load_snapshot().stations, budget=int(budget))
            for row in result["plans"].values():
                candidate = display_candidate(s, tuple(Transfer(**t) for t in row["transfers"]))
                assert candidate.evaluation.total_deviation == row["total_deviation"]
                assert candidate.evaluation.bike_km == row["bike_km"]
                assert len(row["paths"]) == len(held)
                assert row["means"]["unmet_total"] == np.mean([p["unmet_total"] for p in row["paths"]])
    assert len(all_dates) == 28
    assert (min(all_dates).day, max(all_dates).day) == (1, 28)


def test_published_uncertainty_and_unfavorable_cases_reproduce():
    r = json.loads((ROOT / "analysis/final_results.json").read_text())
    summary = json.loads((ROOT / "src/bikebalance/data/final_validation.json").read_text())
    for budget, worse in ((12, 2), (20, 3)):
        records = [x for x in r["paired_records"] if x["budget"] == budget]
        computed = paired_summary(records)
        assert computed == r["paired"][str(budget)]
        assert computed["periods"] == 84 and computed["worse"] == worse
        row = next(x for x in summary["comparison"] if x["Budget"] == budget)
        assert row["Paired difference"] == computed["mean"]
    assert summary["observations"] == r["observations"]
    assert r["observations"]["eligible_pairs"] < r["observations"]["candidate_pairs"]


def test_reversal_contributions_reconcile_with_the_retained_result():
    r = json.loads((ROOT / "analysis/reversal_results.json").read_text())
    assert r["exact_enumeration"]
    for budget in ("12", "20"):
        row = r["budget_diagnostics"][budget]
        delta = np.mean([p["difference"] for p in row["paired"]])
        assert delta == row["evaluation"]["Demand-aware"]["unmet_total"] - row["evaluation"]["Inventory MILP"]["unmet_total"]
        for p in row["paired"]:
            assert p["difference"] == sum(x["difference"] for x in p["stations"].values())
        assert all(x["actual_moves"] == x["net_half_l1"] and x["total_stock"] == 135
                   for x in row["budget_checks"].values())
    assert np.mean([p["difference"] for p in r["budget_diagnostics"]["20"]["paired"]]) > 0


def test_corrected_replay_preserves_superseded_and_unfavorable_evidence():
    original = json.loads((ROOT / "analysis/replay_results.json").read_text())
    corrected = json.loads((ROOT / "analysis/replay_audit_results.json").read_text())
    brief = json.loads((ROOT / "src/bikebalance/data/replay_audit_summary.json").read_text())
    assert len(original["records"]) == 14 and len(corrected["records"]) == 8
    assert {r["date"] for r in corrected["records"]} == {
        "2026-10-01", "2026-10-06", "2026-10-09", "2026-10-17"}
    assert original["summaries"]["actual"]["12"]["worse"] == 1
    assert brief["summaries"] == corrected["summaries"]
    assert brief["periods"] == 4
    for budget in ("12", "20"):
        assert corrected["summaries"]["actual"][budget]["tied"] == 4
        assert corrected["summaries"]["fixed"][budget]["worse"] == 1
    prior = {(r["date"], r["budget"]): r for r in original["records"]}
    for row in corrected["records"]:
        for condition in ("actual", "fixed"):
            for strategy, result in row[condition].items():
                assert result["summary"] == prior[row["date"], row["budget"]][condition][strategy]["summary"]
