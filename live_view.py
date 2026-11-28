"""Dedicated Streamlit workflow for hypothetical planning from current observations."""
from pathlib import Path
from http.client import HTTPException

import pandas as pd
import streamlit as st

from bikebalance import dashboard, gbfs, live_demand, live_planning
from bikebalance.charts import station_figure
from bikebalance.experiments import display_candidate
from bikebalance.forecast import TZ
from bikebalance.scenario import Scenario

ROOT = Path(__file__).resolve().parent


@st.cache_resource(show_spinner=False)
def get_model():
    return live_demand.load_model(ROOT / ".bikebalance", ROOT / "analysis/raw" / live_demand.FILENAME)


def invalidate():
    st.session_state.pop("live_plan_error", None)
    if st.session_state.get("live_result") is not None:
        st.session_state.live_inputs_changed = True
    st.session_state.pop("live_result", None)


def stamp(value):
    return pd.Timestamp(value).tz_convert(TZ).strftime("%Y-%m-%d %H:%M:%S %Z")


def plot(scenario, plan, names, key):
    try:
        st.plotly_chart(station_figure(scenario, plan, names, synthetic=False), use_container_width=True,
                        theme=None, key=key, config={"displaylogo": False, "scrollZoom": False})
        st.caption("Map key: upward triangle = above target; downward triangle = below target; circle = at target. "
                   "Drag to pan, use the toolbar to zoom, and hover for station counts or transfer quantities.")
    except (OSError, ValueError, TypeError, RuntimeError) as exc:
        st.warning(f"Map unavailable; inventory and transfer tables remain available. {exc}")


def observed_table(snapshot):
    return snapshot.stations[["name", "available_bikes", "available_docks",
                              "usable_capacity", "nominal_capacity", "last_reported", "station_id"]].rename(columns={
        "station_id": "Station ID", "name": "Station", "available_bikes": "Observed bikes",
        "available_docks": "Observed docks", "usable_capacity": "Usable capacity",
        "nominal_capacity": "Nominal capacity", "last_reported": "Observed at (UTC)"})


def assumptions():
    with st.expander("Modeling assumptions, source and limitations"):
        st.markdown(
            "**Observed:** GBFS available bikes and docks for the fixed 18 Cambridge stations. "
            "All must be installed, renting and accepting returns. Status and station observations "
            "must be no more than 15 minutes old (60-second future clock tolerance). "
            "Directory time is shown separately; metadata need not change every 15 minutes. "
            "Usable capacity = available bikes + available docks; nominal capacity may include "
            "disabled equipment. Missing nominal capacity is shown as unavailable.\n\n"
            "**Forecast:** the validated empirical model, frozen on completed August 3–31, 2026 trips "
            "(available September 10), matches the current Cambridge clock time and weekday/weekend "
            "pattern for the next 60 real minutes. Midnight crossings are matched too. Unsupported "
            "clock patterns, such as a DST transition absent from training, stop planning explicitly. "
            "August patterns do not adjust for winter, holidays (including Thanksgiving), weather, "
            "events or current system trends. Completed trips censor unobserved failed demand.\n\n"
            "**Comparison:** every strategy uses the same observed stock, budget, horizon and all "
            "equally weighted matching August network paths. Demand-aware search also optimizes on "
            "these paths: the displayed service estimates are in-model simulations, not held-out "
            "predictions or measured improvements. Linked pickups and returns retain the existing "
            "accounting: a failed internal pickup cancels its downstream return.\n\n"
            "**Plans:** direct transfers happen instantaneously before demand; no travel-time, "
            "truck routing, labor, diversion or ongoing operator actions are modeled. Observations "
            "are carried forward to the issue time. Disabled bikes are excluded; available bike "
            "types are pooled. Bike-km is quantity × straight-line distance, not a vehicle route. "
            "Inventory imbalance is absolute deviation from floor(usable capacity / 2). Greedy and "
            "Inventory MILP move surplus toward these targets. Demand-aware search may depart from "
            "them to reduce simulated service loss.\n\n"
            "**Search:** a 12-second soft service-search limit, 30 iterations, 10,000 evaluated "
            "inventories and 2 seconds per MILP stage. A simulation/routing call already running may "
            "overrun the soft deadline. Partial searches return their best independently validated "
            "incumbent and their actual stop reason. A local optimum is not a global guarantee.")
        st.caption("Training source: " + live_demand.URL)
        st.code("SHA-256: " + live_demand.SHA256, language=None)


def render():
    state = st.session_state
    st.title("Live Rebalancing Planning")
    st.info("Recommended transfers are hypothetical plans. Expected unmet pickups and returns "
            "and any estimated service improvements are simulated, not observed operational outcomes.")
    st.caption("1 · Retrieve current inventories → 2 · Set a bike-transfer budget → "
               "3 · Generate a 60-minute plan → 4 · Compare strategies")
    if st.button("Refresh live inventories", key="live_refresh", type="primary"):
        state.pop("live_load_error", None)
        state.pop("live_plan_error", None)
        invalidate()
        state.pop("live_snapshot", None)
        try:
            with st.spinner("Retrieving and validating all 18 Cambridge stations…"):
                state.live_snapshot = gbfs.load_snapshot(live=True)
        except (ValueError, OSError) as exc:
            state.live_load_error = f"Unable to retrieve live or verified fallback data: {exc}"
    if state.get("live_load_error"):
        st.error(state.live_load_error)
        st.caption("Retry Refresh live inventories. Offline analysis and the four-station example remain available.")
    snapshot = state.get("live_snapshot")
    if snapshot is None:
        st.write("Retrieve current inventories to begin. No live data has been fetched in this session.")
        assumptions()
        return

    live_error = None
    try:
        live_planning.require_live(snapshot, live_planning.now())
    except ValueError as exc:
        live_error = str(exc)
        invalidate()
    if snapshot.source != "live":
        st.error("ARCHIVED FALLBACK — NOT LIVE. Live planning is disabled. "
                 "Refresh to retry; the existing offline dashboard modes remain available.")
        st.warning(f"Live feed rejected: {snapshot.fallback_reason}")
    elif live_error:
        st.warning(live_error)
    else:
        st.success("LIVE OBSERVATIONS · All 18 stations passed completeness, service and physical checks.")
    st.caption(f"Status feed: {stamp(snapshot.status_time)} · Directory: {stamp(snapshot.information_time)}. "
               "These are observation times, not forecast times. Freshness is rechecked on each interaction; "
               "this page does not automatically poll the feed.")
    with st.expander("Observed station inventories", expanded=False):
        st.dataframe(observed_table(snapshot), hide_index=True, use_container_width=True,
                     column_config={"Station": st.column_config.TextColumn(width="medium")})
        st.caption("Available stock and docks are measured by the feed. Usable capacity is the planning bound.")
    names = snapshot.stations.set_index("station_id").name.to_dict()
    with st.expander("Observed station map", expanded=False):
        observed = Scenario.from_frame(snapshot.stations, budget=0)
        plot(observed, display_candidate(observed, ()), names, "live_observed_map")

    st.subheader("Configure and generate")
    budget = st.number_input("Transfer budget (maximum bikes moved)", min_value=0,
                             max_value=10000, value=12, step=1, key="live_budget", on_change=invalidate)
    st.caption("Zero is supported. The budget counts bikes transferred, not the number of transfer links. "
               "First use prepares the frozen demand model (a verified 22 MB public download if not cached).")
    if st.button("Generate live plans", key="live_generate", disabled=live_error is not None, type="primary"):
        invalidate()
        state.live_inputs_changed = False
        state.pop("live_plan_error", None)
        try:
            with st.spinner("Preparing the forecast and computing four plans; service search has a 12-second soft limit…"):
                model = get_model()
                state.live_result = live_planning.generate(snapshot, model, budget)
        except (ValueError, OSError, RuntimeError, OverflowError, HTTPException) as exc:
            state.live_plan_error = f"No new live plan was accepted: {exc}"

    if state.get("live_plan_error"):
        st.error(state.live_plan_error)
        st.caption("Refresh inventories if needed, then generate again. No earlier plan is substituted.")
    elif state.get("live_inputs_changed"):
        st.info("Inputs changed. Generate live plans to compare results for the current inventory and budget.")

    result = state.get("live_result")
    if result is not None and result.scenario.budget == budget:
        st.subheader("Strategy comparison")
        st.caption(f"Issued {stamp(result.issue)} → {stamp(result.issue + pd.Timedelta(minutes=60))}. "
                   f"{len(result.forecast.paths)} matching historical paths · "
                   f"{result.elapsed_seconds:.2f} s total computation · completed {stamp(result.completed)}. "
                   "This is a fixed plan as of its issue time; refresh and generate to update it.")
        st.dataframe(live_planning.comparison_table(result), hide_index=True, use_container_width=True,
                     column_config={key: st.column_config.NumberColumn(format="%.3f")
                                    for key in ["Simulated unmet pickups", "Simulated unmet returns",
                                                "Simulated total", "Bike-km", "Planning (s)", "Scoring (s)"]})
        st.caption("Service columns are expected counts over the same forecast paths, not observed failures. "
                   "Search status describes this run; smaller inventory imbalance need not mean lower service loss.")
        available = [label for label, strategy in result.strategies.items() if strategy.plan is not None]
        label = st.radio("Inspect live strategy", available, horizontal=True,
                         index=available.index("Demand-aware") if "Demand-aware" in available else 0,
                         key="live_strategy")
        strategy = result.strategies[label]
        st.write(strategy.status)
        metrics = st.columns(4)
        for column, title, value in zip(metrics,
                ["Simulated unmet total", "Inventory imbalance", "Bikes moved", "Bike-km"],
                [f'{strategy.summary["means"]["unmet_total"]:.3f}', strategy.summary["total_deviation"],
                 strategy.summary["bikes_moved"], f'{strategy.summary["bike_km"]:.3f}'], strict=True):
            column.metric(title, value)
        map_tab, transfers_tab, stations_tab = st.tabs(["Transfer map", "Recommended transfers", "Forecast and post-transfer stock"])
        with map_tab:
            plot(result.scenario, strategy.plan, names, "live_transfer_map")
            st.caption("Markers show post-transfer inventory; arrows show hypothetical direct transfers. "
                       "Hover for details and zoom to separate stations.")
        with transfers_tab:
            moves = dashboard.transfer_table(result.scenario, strategy.plan, names)
            if moves.empty:
                st.info("This plan moves no bikes.")
            else:
                st.dataframe(moves, hide_index=True, use_container_width=True)
        with stations_tab:
            table = live_planning.station_table(result, label)
            columns = ["name", "available_bikes", "available_docks", "Forecast pickups", "Forecast returns",
                       "Post-transfer bikes", "Post-transfer docks", "Residual to half capacity",
                       "Simulated unmet pickups", "Simulated unmet returns"]
            st.dataframe(table[columns].rename(columns={"name": "Station", "available_bikes": "Observed bikes",
                           "available_docks": "Observed docks"}), hide_index=True, use_container_width=True)
            st.caption("Forecast returns are potential arrivals; some are canceled by failed linked pickups. "
                       "Post-transfer stock is before the simulated 60-minute demand, not an observed future inventory.")
        with st.expander("Solver and search diagnostics"):
            st.write("Inventory MILP: " + dashboard.certification(result.inventory_solver))
            for stage in (result.inventory_solver.stage1, result.inventory_solver.stage2):
                if stage is not None:
                    st.json({"status": stage.status, "message": stage.message, "gap": stage.mip_gap, "issue": stage.issue})
            search = result.service_search
            st.json({"status": search.status, "message": search.message, "global_optimal": search.global_optimal,
                     "iterations": search.iterations, "inventories_evaluated": search.inventories_evaluated,
                     "routing_calls": search.routing_calls, "search_seconds": search.elapsed_seconds})
    assumptions()
