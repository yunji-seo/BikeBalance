"""Run from the repository root with: python -m streamlit run app.py."""

from html import escape

import pandas as pd
import streamlit as st

from bikebalance import dashboard, gbfs, recipe
from bikebalance.charts import station_figure
from bikebalance.demo import four_station_frame
from bikebalance.scenario import Scenario


CAMBRIDGE = "Cambridge network"
SYNTHETIC = "Four-station example"
SERVICE = "Demand-aware comparison"
LIVE = "Live Planning"
REPLAY = "Historical Replay"
AVAILABILITY = "Observed Availability"
st.set_page_config(page_title="BikeBalance · Station planning", page_icon="🚲", layout="wide")
st.html("""<style>
  [data-testid="stMainBlockContainer"] {padding-top:3.5rem}
  [data-testid="stCaptionContainer"] p {color:#4d6664}
  h1 {letter-spacing:-.035em; line-height:1.15}
  h3 {letter-spacing:-.015em}
  [data-testid="stMetricValue"] {font-variant-numeric:tabular-nums; font-size:1.9rem}
  [data-testid="stDataFrame"] {border:1px solid #dce5df; border-radius:8px}
  [data-baseweb="tab-list"] {gap:1.25rem}
  button:focus-visible {outline:3px solid #12696a; outline-offset:3px}
  </style>""")


def show_comparison(result):
    rows = []
    for label, deviation, moved, distance, transfers, status in dashboard.comparison_rows(result):
        values = [label, deviation, moved, distance, transfers, status]
        cells = "".join(f"<td>{escape(str(v)) if v is not None else '—'}</td>" for v in values)
        rows.append(f"<tr>{cells}</tr>")
    st.html("""
        <style>
        .bb-wrap {overflow-x:auto; border:1px solid #cfdbd6; border-radius:10px}
        .bb-score {width:100%; border-collapse:collapse; color:#20383a; background:#fff;
                   font:0.94rem/1.4 system-ui,sans-serif; font-variant-numeric:tabular-nums}
        .bb-score th,.bb-score td {padding:.7rem .85rem; text-align:right; white-space:nowrap}
        .bb-score th {color:#405953; background:#edf3ef; font-size:.83rem; font-weight:600}
        .bb-score td {border-top:1px solid #dce5df}
        .bb-score :is(th,td):first-child,.bb-score :is(th,td):last-child {text-align:left}
        .bb-score td:first-child {font-weight:650}
        .bb-score td:last-child {font-size:.85rem}
        </style>
        <div class="bb-wrap"><table class="bb-score" aria-label="Strategy comparison"><thead><tr>
        <th>Strategy</th><th>Total deviation</th><th>Bikes moved</th><th>Bike-km</th>
        <th>Transfers</th><th>Plan status</th></tr></thead><tbody>"""
        + "".join(rows) + "</tbody></table></div>")


def solver_details(result):
    with st.expander("MILP solver status", expanded=not result.distance_optimal):
        st.write(dashboard.certification(result))
        st.caption(f"Analytical optimum · {result.q_star} bikes moved · "
                   f"{result.d_star} bikes of remaining deviation")
        for label, stage in [("Balance", result.stage1), ("Distance", result.stage2)]:
            if stage is None:
                text = "Certified analytically (zero possible moves)." if result.q_star == 0 else "Skipped."
            else:
                text = f"Status {stage.status} · {stage.message}" if stage.status is not None else stage.message
                if stage.mip_gap is not None:
                    text += f" · MIP gap {stage.mip_gap:.3g}"
            st.text(f"{label} — {text}")
            if stage is not None and stage.issue:
                st.warning(stage.issue)


def show_details(result, names, synthetic):
    heading, picker = st.columns([1, 2], vertical_alignment="center")
    heading.subheader("Plan details")
    methods = list(result.plans)
    method = picker.radio("Inspect strategy", methods, horizontal=True, key="inspect_strategy",
                      label_visibility="collapsed",
                      index=methods.index("MILP") if "MILP" in methods else methods.index("Greedy"))
    plan = result.plans[method]
    scenario = result.scenario
    map_tab, transfer_tab, station_tab = st.tabs([
        "Line schematic" if synthetic else "Station map", "Transfers", "Station inventory",
    ])
    with map_tab:
        try:
            figure = station_figure(scenario, plan, names, synthetic=synthetic)
            st.plotly_chart(figure, use_container_width=True, theme=None, key="station_plot",
                            config={"displaylogo": False, "scrollZoom": False,
                                    "modeBarButtonsToRemove": ["select2d", "lasso2d"]})
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            st.warning(f"Visualization unavailable. Transfers and station inventory remain available. {exc}")
        if synthetic:
            st.caption("Synthetic positions along an 8 km line. Arcs show the direction of transfers.")
        else:
            st.caption("Markers show final stock relative to target. Hover for inventory details. "
                       "Zoom to separate nearby stations. Streets from City of Cambridge GIS.")
    with transfer_tab:
        moves = dashboard.transfer_table(scenario, plan, names)
        if moves.empty:
            st.info("This plan moves no bikes.")
        else:
            st.dataframe(moves, hide_index=True, use_container_width=True,
                         column_config={"Distance (km)": st.column_config.NumberColumn(format="%.6f")})
            st.caption("Distance is the straight-line separation of the origin and destination.")
    with station_tab:
        rows = dashboard.station_table(scenario, plan, names)
        if st.checkbox("Only unmet targets", key="unmet"):
            rows = rows.loc[rows.Residual != 0]
        if rows.empty:
            st.success("Every station meets its target.")
        else:
            st.dataframe(rows, hide_index=True, use_container_width=True)
        st.caption("Residual = final inventory − target. Positive values are surplus bikes.")
    solver_details(result.solver)


def main():
    state = st.session_state
    with st.sidebar:
        st.markdown("## :material/directions_bike: BikeBalance")
        st.divider()
        network = st.selectbox("Scenario", [CAMBRIDGE, SYNTHETIC, SERVICE, LIVE, REPLAY, AVAILABILITY],
                               key="workspace_mode", help="Choose a planning, analysis or learning workspace.")
        from product_guide import navigation
        navigation(network)
        if network in (SERVICE, LIVE, REPLAY, AVAILABILITY):
            refresh = False
        else:
            synthetic = network == SYNTHETIC
            refresh = not synthetic and st.button("Try live Bluebikes data")
    if network == AVAILABILITY:
        from availability_view import render
        render()
        return
    if network == REPLAY:
        from historical_view import render
        render()
        return
    if network == LIVE:
        from live_view import render
        render()
        return
    if network == SERVICE:
        from service_view import render
        render()
        return
    restore = state.pop("restore_archive", False)

    new_source = network != state.get("active_network") or refresh or restore
    if new_source:
        state.pop("recipe_targets", None)
        state.pop("recipe_budget", None)
        state.active_network = network
        state.generation = state.get("generation", 0) + 1
        state.comparison = None
        state.load_error = None
        state.snapshot = None
        if not synthetic:
            try:
                with st.spinner("Loading station snapshot…"):
                    state.snapshot = gbfs.load_snapshot(live=refresh)
            except gbfs.SnapshotError as exc:
                state.load_error = str(exc)
    if state.get("load_error") or (state.snapshot is not None and state.snapshot.source == "live"):
        def request_archive():
            state.restore_archive = True
        st.sidebar.button("Load saved snapshot", on_click=request_archive)
    if state.get("load_error"):
        st.error(f"Cannot load a validated station network. {state.load_error}")
        return

    if synthetic:
        frame = four_station_frame()
        source = "Synthetic example · 4 stations"
    else:
        snapshot = state.snapshot
        frame = snapshot.stations
        label = "Live snapshot" if snapshot.source == "live" else "Archived snapshot"
        source = f"{label} · {len(frame)} stations · {snapshot.status_time:%d %b %Y, %H:%M:%S UTC}"
    st.title("Four-station comparison" if synthetic else "Cambridge station network")
    st.caption(source)
    if not synthetic and snapshot.fallback_reason:
        st.warning(f"Live load failed. Using the complete saved snapshot. {snapshot.fallback_reason}")
    if synthetic:
        st.write("Two donors and two receivers lie along a line. Compare the distance of their pairings.")

    gen = state.generation
    with st.sidebar:
        budget = st.number_input("Maximum bikes moved", min_value=0, step=1,
                                 value=state.get("recipe_budget", 2 if synthetic else 12), key=f"budget_{gen}")
        run_slot = st.empty()
        st.caption("Edit station targets in the main panel. Loading a scenario resets its inputs.")
    names = dict(zip(frame.station_id, frame.name))
    # Keep the immutable ID index throughout editing, including when rows are sorted by name.
    try:
        initial = Scenario.from_frame(frame, budget=budget, targets=state.get("recipe_targets"))
    except ValueError as exc:
        st.error(f"Invalid scenario. {exc}")
        run_slot.button("Run all strategies", type="primary", disabled=True, key="run")
        if state.get("comparison") is not None:
            st.warning("Results are outdated. Correct the inputs and run all strategies.")
        return
    editor = frame.set_index("station_id")[["name", "available_bikes", "usable_capacity"]].rename(
        columns={"name": "Station", "available_bikes": "Initial", "usable_capacity": "Capacity"})
    editor["Target"] = pd.Series({s.station_id: s.target for s in initial.stations}, dtype="Int64")
    with st.expander("Edit station targets"):
        edited = st.data_editor(editor.sort_values("Station"), key=f"targets_{gen}", hide_index=True,
                                use_container_width=True, disabled=["Station", "Initial", "Capacity"],
                                column_config={"Target": st.column_config.NumberColumn(
                                    "Target", step=1, min_value=0, required=True)})
    try:
        scenario = initial.with_targets(edited["Target"].to_dict())
    except ValueError as exc:
        message = str(exc)
        for key, name in names.items():
            if message.startswith(f"{key} "):
                message = name + message[len(key):]
                break
        st.error(f"Invalid station target. {message}")
        scenario = None
    run = run_slot.button("Run all strategies", type="primary", use_container_width=True,
                          disabled=scenario is None, key="run")
    with st.sidebar.expander("Save or reload scenario"):
        if scenario is not None:
            st.download_button("Download scenario", recipe.dumps(scenario), "bikebalance-scenario.json",
                               mime="application/json")
        uploaded = st.file_uploader("Reload scenario JSON", type=["json"])
        if st.button("Apply saved scenario", disabled=uploaded is None):
            try:
                restored = recipe.loads(uploaded.getvalue(), initial)
                state.recipe_targets = {s.station_id: s.target for s in restored.stations}
                state.recipe_budget = restored.budget
                state.generation += 1
                state.comparison = None
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
        st.caption("Recipes preserve targets and budget for this exact station snapshot. Different stock is rejected.")
    if scenario is not None and (new_source or run or state.get("comparison") is None):
        with st.spinner("Comparing transfer plans…"):
            state.comparison = dashboard.compare(scenario)
    result = state.get("comparison")
    if result is None or result.scenario != scenario:
        if result is not None:
            st.warning("Results are outdated. Run all strategies to compare the edited inputs.")
        return

    st.subheader("Strategy comparison")
    st.caption("Ranked by total absolute target deviation, then straight-line, bike-weighted distance.")
    show_comparison(result)
    if synthetic and result.solver.distance_optimal:
        greedy_plan = result.plans["Greedy"]
        optimal_plan = result.plans["MILP"]
        if (optimal_plan.evaluation.total_deviation == greedy_plan.evaluation.total_deviation
                and optimal_plan.evaluation.bike_mm < greedy_plan.evaluation.bike_mm):
            def pairing(plan):
                return ", ".join(f"{t.origin}→{t.destination} ({t.bikes} bike{'s' if t.bikes != 1 else ''})"
                                 for t in plan.transfers)
            saving = greedy_plan.evaluation.bike_km - optimal_plan.evaluation.bike_km
            st.write(f"Greedy pairs {pairing(greedy_plan)}. MILP pairs {pairing(optimal_plan)}, "
                     f"achieving the same balance with {saving:g} fewer bike-km.")
    show_details(result, names, synthetic)
    st.caption("Transfers occur before the planning horizon. Bike-km is a movement-cost proxy, not a vehicle route. "
               "Better inventory balance does not by itself establish better rider service.")


main()
