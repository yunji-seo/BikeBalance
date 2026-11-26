"""Shared experiment scoring, without UI imports or fitting on evaluation paths."""
from dataclasses import replace

import numpy as np
import pandas as pd

from .evaluate import StationResult
from .optimize import Candidate
from .service_optimize import after_rebalancing, validate_rebalancing
from .simulation import simulate


def display_candidate(scenario, transfers):
    """Validate physical moves, then score deviation to the ORIGINAL display targets."""
    checked = validate_rebalancing(scenario, transfers)
    targets = {s.station_id: s.target for s in scenario.stations}
    rows = tuple(StationResult(s.station_id, s.initial_bikes, targets[s.station_id], s.final_bikes)
                 for s in checked.evaluation.stations)
    score = replace(checked.evaluation, stations=rows,
                    total_deviation=sum(abs(s.residual) for s in rows))
    return Candidate(checked.transfers, score)


def expected_counts(paths, station_ids):
    paths = tuple(paths)
    if not paths:
        raise ValueError("nonempty paths required")
    totals = {k: {"pickups": 0, "returns": 0} for k in station_ids}
    for path in paths:
        for trip in path.journeys:
            if trip.origin is not None and 0 <= trip.pickup_ms < path.horizon_ms:
                totals[trip.origin]["pickups"] += 1
            if trip.destination is not None and 0 <= trip.return_ms < path.horizon_ms:
                totals[trip.destination]["returns"] += 1
    return {k: {field: n / len(paths) for field, n in counts.items()} for k, counts in totals.items()}


def summarize_plan(scenario, transfers, paths):
    plan = display_candidate(scenario, transfers)
    risk = simulate(after_rebalancing(scenario, transfers), paths)
    losses = risk.runs[["unmet_pickups", "unmet_returns"]].copy()
    losses["unmet_total"] = losses.sum(axis=1)
    return {
        "transfers": [vars(t) for t in plan.transfers],
        "total_deviation": plan.evaluation.total_deviation,
        "bikes_moved": plan.evaluation.bikes_moved,
        "bike_km": plan.evaluation.bike_km,
        "inventory": {s.station_id: s.final_bikes for s in plan.evaluation.stations},
        "means": losses.mean().to_dict(),
        "sd": losses.std(ddof=1).fillna(0).to_dict(),
        "p05": losses.quantile(.05, interpolation="lower").to_dict(),
        "p95": losses.quantile(.95, interpolation="higher").to_dict(),
        "paths": losses.to_dict("records"),
        "station": risk.station.to_dict("index"),
        "canceled_returns": float(risk.runs.canceled_returns.mean()),
    }


def paired_summary(records, seed=20261126, repetitions=2000):
    """Date-cluster bootstrap; rows must hold paired service-minus-inventory losses.

    Equal weight for each observed period. Resample entire dates, keeping all
    clocks and budgets of a date together. This is descriptive, not causal.
    """
    frame = pd.DataFrame(records)
    if frame.empty or frame[["date", "difference"]].isna().any().any():
        raise ValueError("nonempty paired date/difference records required")
    daily = frame.groupby("date").difference.agg(["sum", "count"])
    rng = np.random.default_rng(seed)
    indices = rng.integers(len(daily), size=(repetitions, len(daily)))
    means = daily["sum"].to_numpy()[indices].sum(axis=1) / daily["count"].to_numpy()[indices].sum(axis=1)
    delta = frame.difference
    return dict(periods=len(frame), dates=len(daily), mean=float(delta.mean()),
                sd=float(delta.std(ddof=1)) if len(delta) > 1 else 0.0,
                p05=float(delta.quantile(.05)), p95=float(delta.quantile(.95)),
                bootstrap_95=[float(x) for x in np.quantile(means, [.025, .975])],
                better=int((delta < 0).sum()), tied=int((delta == 0).sum()),
                worse=int((delta > 0).sum()))
