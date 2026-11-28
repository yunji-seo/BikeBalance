"""Historical Replay UI: actual as-of observations, forecast plans, observed-trip evaluation."""
from http.client import HTTPException
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from bikebalance import dashboard, gbfs, historical_replay, live_planning
from bikebalance.experiments import display_candidate
from bikebalance.forecast import TZ
from bikebalance.scenario import Scenario
from live_view import plot, stamp

ROOT = Path(__file__).resolve().parent


@st.cache_resource(show_spinner=False)
def get_data():
    return historical_replay.load_data(ROOT / ".bikebalance", ROOT / "analysis/raw")


def invalidate():
    st.session_state.pop("replay_plan_error", None)
    if st.session_state.get("replay_result") is not None:
        st.session_state.replay_inputs_changed = True
    st.session_state.pop("replay_result", None)


def quality_panel(quality):
    st.warning("RESTRICTED FOUR-STATION REPLAY · No full 18-station state passed the reconstruction rules. "
               "This fixed subset was selected by availability coverage before strategy outcomes were inspected.")
    st.caption(f'Full network: {quality["full_network_eligible"]}/{quality["full_network_candidates"]} eligible calendar times; '
               f'{quality["legacy_eligible"]}/{quality["legacy_candidates"]} original October evaluation times. '
               f'Restricted subset: {quality["restricted_eligible"]} eligible times.')
    with st.expander("Historical data coverage and reconstruction rules"):
        st.write("October 1–28, 2026; candidates every 15 minutes, 06:00–21:45 Cambridge time. "
                 "Select the latest collected observation at or before issue. Both collector and provider ages "
                 "must be ≤15 minutes, both network timestamp spreads ≤10 minutes, service flags valid, "
                 "0 < available bikes + docks ≤ nominal slots, and no observed capacity change in the previous "
                 "15 minutes. Missing/invalid records block the state; no interpolation or fallback.")
        st.dataframe(pd.DataFrame(quality["ranking"]), hide_index=True, use_container_width=True)
        st.caption("The first four by individual eligible-time count form one fixed subset; ties use station ID. "
                   "This retrospective coverage selection is not a prospective deployment rule.")
        st.json({"records": quality["records"], "invalid_records": quality["invalid_records"],
                 "issue_rejection_counts_overlap": quality["full_network_issue_counts"],
                 "collection_provider_lag_seconds": quality["collector_provider_lag_seconds"],
                 "reused_provider_timestamps_with_changed_stock":
                     quality["repeated_provider_timestamps_with_different_stock"]})
        st.dataframe(pd.DataFrame(quality["stations"]), hide_index=True, use_container_width=True)
        st.caption("CityBikes records changes, not regular synchronized snapshots. Gaps do not establish unchanged "
                   "stock. These bounded-age observations approximate the starting state; they cannot prove "
                   "an exact simultaneous network inventory. Installed status is unavailable; renting/returning "
                   "flags are the available service checks. Raw files remain local and checksum-verified.")
        st.markdown("Bike-share data by CityBikes contributors and available from [CityBikes](https://data.citybik.es/).")


def render():
    state = st.session_state
    st.title("Historical Replay")
    st.info("Actual historical inventories and subsequently observed completed trips; hypothetical transfers "
            "and simulated counterfactual unmet requests. These are not observed rider failures or measured operational benefits.")
    try:
        quality = json.loads((gbfs.DATA / "replay_quality.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        st.error(f"Historical coverage report unavailable: {exc}")
        return
    quality_panel(quality)
    st.caption("1 · Load verified data → 2 · Select an eligible date/time → 3 · Set budget → 4 · Generate and compare")
    if st.button("Load historical replay data", key="replay_load", type="primary"):
        state.pop("replay_load_error", None)
        state.pop("replay_plan_error", None)
        invalidate()
        state.pop("replay_data", None)
        try:
            with st.spinner("Verifying archives, reconstructing eligibility and preparing the frozen forecast…"):
                state.replay_data = get_data()
        except (ValueError, OSError, RuntimeError, HTTPException) as exc:
            state.replay_load_error = f"Historical data was not accepted: {exc}"
    if state.get("replay_load_error"):
        st.error(state.replay_load_error)
        st.caption("Retry loading the verified archive. Saved analysis remains available; missing inventories are never filled.")
    data = state.get("replay_data")
    if data is None:
        st.write("First use prepares approximately 66 MB of pinned public source files if they are not already "
                 "cached. Existing Live Planning and saved comparisons remain available.")
        return
    st.caption(f"Verified data preparation: {data.preparation_seconds:.2f} seconds; subsequent interactions reuse the cache.")
    calendar = data.calendar.loc[data.calendar.eligible].copy()
    calendar["date"] = pd.to_datetime(calendar.issue_utc).dt.tz_convert(TZ).dt.strftime("%Y-%m-%d")
    date = st.selectbox("Historical date", sorted(calendar.date.unique()), key="replay_date", on_change=invalidate)
    issue_text = st.selectbox("Planning time", calendar.loc[calendar.date.eq(date), "issue_utc"].tolist(),
                              format_func=stamp, key="replay_time", on_change=invalidate)
    issue = pd.Timestamp(issue_text)
    budget = st.number_input("Replay transfer budget (maximum bikes moved)", min_value=0, max_value=10000,
                             value=12, step=1, key="replay_budget", on_change=invalidate)
    reconstructed = data.archive.reconstruct(issue)
    if not reconstructed.eligible:
        invalidate()
        st.error("Selected state no longer passes reconstruction: " + "; ".join(reconstructed.reasons))
        return
    frame = reconstructed.stations
    names = frame.set_index("station_id").name.to_dict()
    st.subheader("Historical starting observations")
    st.caption(f"As of {stamp(issue)} · oldest provider observation {reconstructed.max_age_seconds:.0f} s old · "
               f"collector spread {reconstructed.collector_spread_seconds:.0f} s · "
               f"provider spread {reconstructed.provider_spread_seconds:.0f} s. Every selected timestamp is at or before issue.")
    observed = frame[["name", "available_bikes", "available_docks", "usable_capacity", "nominal_capacity",
                      "seen", "source_time", "station_id"]].rename(columns={
        "name": "Station", "available_bikes": "Observed bikes", "available_docks": "Observed docks",
        "usable_capacity": "Usable capacity", "nominal_capacity": "Nominal slots",
        "seen": "Collected at (UTC)", "source_time": "Provider time (UTC)", "station_id": "Station ID"})
    st.dataframe(observed, hide_index=True, use_container_width=True,
                 column_config={"Station": st.column_config.TextColumn(width="medium")})
    with st.expander("Historical station map"):
        scenario = Scenario.from_frame(frame, budget=0)
        plot(scenario, display_candidate(scenario, ()), names, "replay_observation_map")
    if st.button("Generate replay plans", key="replay_generate", type="primary"):
        invalidate()
        state.replay_inputs_changed = False
        state.pop("replay_plan_error", None)
        try:
            with st.spinner("Optimizing only on August forecasts, then evaluating on this hour's observed trip path…"):
                state.replay_result = historical_replay.generate(data, issue, budget)
        except (ValueError, RuntimeError, OverflowError) as exc:
            state.replay_plan_error = f"No replay result accepted: {exc}"
    if state.get("replay_plan_error"):
        st.error(state.replay_plan_error)
        st.caption("Select an eligible time and retry. No earlier result is substituted.")
    elif state.get("replay_inputs_changed"):
        st.info("Inputs changed. Generate replay plans for the selected date, time and budget.")
    result = state.get("replay_result")
    if result is not None and result.issue == issue and result.scenario.budget == budget:
        st.subheader("Historical strategy comparison")
        st.caption(f"{stamp(issue)} → {stamp(issue+pd.Timedelta(hours=1))} · "
                   f"{len(result.forecast.paths)} pre-issue forecast paths; one exact observed evaluation path · "
                   f"{result.elapsed_seconds:.3f} seconds computation.")
        st.dataframe(live_planning.comparison_table(result), hide_index=True, use_container_width=True,
                     column_config={key:st.column_config.NumberColumn(format="%.3f") for key in
                        ["Simulated unmet pickups","Simulated unmet returns","Simulated total","Bike-km","Planning (s)","Scoring (s)"]})
        available = [name for name, strategy in result.strategies.items() if strategy.plan is not None]
        label = st.radio("Inspect replay strategy", available, horizontal=True, key="replay_strategy",
                         index=available.index("Demand-aware") if "Demand-aware" in available else 0)
        strategy = result.strategies[label]
        st.write(strategy.status)
        cols = st.columns(4)
        for col, title, value in zip(cols,
                ["Simulated unmet requests", "Inventory imbalance", "Bikes moved", "Bike-km"],
                [strategy.summary["means"]["unmet_total"], strategy.summary["total_deviation"],
                 strategy.summary["bikes_moved"], round(strategy.summary["bike_km"], 3)], strict=True):
            col.metric(title, value)
        map_tab, moves_tab, stocks_tab = st.tabs(["Replay transfer map", "Replay transfers", "Forecast, trips and inventory"])
        with map_tab:
            plot(result.scenario, strategy.plan, names, "replay_transfer_map")
        with moves_tab:
            moves = dashboard.transfer_table(result.scenario, strategy.plan, names)
            if moves.empty:
                st.info("This plan moves no bikes.")
            else:
                st.dataframe(moves, hide_index=True, use_container_width=True)
        with stocks_tab:
            table = live_planning.station_table(result, label)
            for field in ("pickups", "returns"):
                table["Observed trip " + field] = table.station_id.map(
                    {key: value[field] for key, value in result.observed_counts.items()})
            fields = ["name", "available_bikes", "available_docks", "Forecast pickups", "Forecast returns",
                      "Observed trip pickups", "Observed trip returns", "Post-transfer bikes", "Post-transfer docks",
                      "Residual to half capacity", "Simulated unmet pickups", "Simulated unmet returns"]
            st.dataframe(table[fields].rename(columns={"name": "Station", "available_bikes": "Observed bikes",
                          "available_docks": "Observed docks"}), hide_index=True, use_container_width=True)
            st.caption("Observed trip columns count recorded completed-trip endpoints in the exact horizon. "
                       "Forecast columns use August only. Post-transfer stock is hypothetical stock before demand; "
                       "simulated failures are computed from the same observed path for every policy.")
        if result.subsequent_capacity_changed:
            st.warning(f"Later availability records report different usable/nominal capacity at {len(result.subsequent_capacity_changed)} "
                       "of the four stations during this horizon. This is a post-issue diagnostic, not a selection "
                       "filter or planning input. The simulator holds initial usable capacity fixed.")
        with st.expander("Replay solver and search diagnostics"):
            st.write("Inventory MILP: " + dashboard.certification(result.inventory_solver))
            for stage in (result.inventory_solver.stage1, result.inventory_solver.stage2):
                if stage is not None:
                    st.json({"status": stage.status, "message": stage.message, "issue": stage.issue, "gap": stage.mip_gap})
            search = result.service_search
            st.json({"status": search.status, "message": search.message, "global_optimal": search.global_optimal,
                     "inventories_evaluated": search.inventories_evaluated, "routing_calls": search.routing_calls,
                     "iterations": search.iterations, "seconds": search.elapsed_seconds})
    with st.expander("Replay assumptions and experimental evidence"):
        st.write("The frozen August 3–31 model was available September 10, before every replay issue. "
                 "October trips never enter forecast fitting or optimization. Internal trips remain linked: "
                 "failed simulated pickups cancel their downstream returns. Trips involving unmodeled stations "
                 "become external flows; in-transit bikes are represented from recorded trips.")
        st.write("Transfers occur instantaneously before demand; capacities then stay fixed for one hour. "
                 "There is no vehicle routing, travel delay, operator-move model or rider diversion. "
                 "Summer patterns omit October weather/events and unrecorded failures. Observed trips occurred "
                 "under actual operations, not under these hypothetical transfers.")
        st.write("Coverage selection uses the full archive retrospectively. Only four dates survive the corrected capacity check, including "
                 "one weekend date. Conclusions apply to this selected four-station subnetwork and cannot validate "
                 "or overturn the original full-network fixed-stock October result.")
        try:
            report = json.loads((gbfs.DATA / "replay_audit_summary.json").read_text(encoding="utf-8"))
            st.dataframe(pd.DataFrame(report["rows"]), hide_index=True, use_container_width=True)
            st.json(report["summaries"])
            st.caption("All eligible dates at budgets 12 and 20, with a matched fixed-stock control. "
                       "Difference = demand-aware minus Inventory MILP simulated losses; negative favors demand-aware. "
                       "Both favorable and unfavorable results are retained.")
            st.warning("Audit correction: capacity changes are dated when first observed. Three formerly admitted "
                       "dates (October 8, 14 and 19) fail this rule. The original seven-date experiment below "
                       "is preserved as superseded evidence, including the unfavorable October 14 result; "
                       "it is not the current eligible sample.")
            original = json.loads((gbfs.DATA / "replay_summary.json").read_text(encoding="utf-8"))
            st.dataframe(pd.DataFrame(original["rows"]), hide_index=True, use_container_width=True)
        except (OSError, ValueError) as exc:
            st.warning(f"Saved experiment summary unavailable: {exc}")
