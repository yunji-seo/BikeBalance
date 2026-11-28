"""Observed change records and held-out point forecasts, with explicit unknown time."""
from http.client import HTTPException
import json
from pathlib import Path
from time import perf_counter

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from bikebalance import availability, availability_validation, gbfs
from bikebalance.forecast import TZ

ROOT = Path(__file__).resolve().parent


@st.cache_resource(show_spinner=False)
def get_archive():
    started = perf_counter()
    archive = availability.load_archive(ROOT/".bikebalance", ROOT/"analysis/raw")
    return archive, perf_counter()-started


def trajectory(rows):
    figure = go.Figure()
    valid = rows.loc[rows.invalid.eq("")]
    for field, label, color in (("bikes", "Observed available bikes", "#087f8c"),
                                 ("free", "Observed available docks", "#bc6c25")):
        figure.add_scatter(x=valid.seen.dt.tz_convert(TZ), y=valid[field], mode="markers",
                           name=label, marker=dict(size=5, color=color),
                           customdata=valid.source_time.dt.tz_convert(TZ).astype(str),
                           hovertemplate="%{x}<br>%{y}<br>Provider: %{customdata}<extra>%{fullData.name}</extra>")
    rejected = rows.loc[rows.invalid.ne("")]
    figure.add_scatter(x=rejected.seen.dt.tz_convert(TZ), y=rejected.bikes, mode="markers",
                       name="Rejected bike counts", marker=dict(symbol="x", color="#bf304a",size=8),
                       customdata=rejected.invalid, hovertemplate="%{x}<br>%{y}<br>%{customdata}<extra>Rejected</extra>")
    figure.update_layout(xaxis_title="Collection time · America/New_York", yaxis_title="Reported count",
                          height=370, margin=dict(t=20,b=40), legend=dict(orientation="h",y=1.13))
    return figure


def score_table(score):
    if not score["pairs"]:
        return pd.DataFrame()
    return pd.DataFrame([
        dict(Metric="Inventory MAE (bikes)", Forecast=score["inventory_mae"], Persistence=score["persistence_mae"]),
        dict(Metric="Inventory RMSE (bikes)", Forecast=score["inventory_rmse"], Persistence=score["persistence_rmse"]),
        dict(Metric="Empty-state Brier", Forecast=score["empty"]["brier"], Persistence=score["empty"]["persistence_brier"]),
        dict(Metric="Full-state Brier", Forecast=score["full"]["brier"], Persistence=score["full"]["persistence_brier"])])


def select_date(date):
    st.session_state.availability_date = date


def render():
    st.title("Observed Availability")
    st.info("Historical station observations and empirical point-state validation. Empty/full observations "
            "are not recorded failed rider transactions; this mode does not measure rebalancing benefits.")
    try:
        report = json.loads((gbfs.DATA/"availability_results.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        st.error(f"Saved availability analysis unavailable: {exc}")
        return
    quality, validation = report["quality"], report["validation"]
    stations = pd.DataFrame(quality["stations"]).sort_values("name")
    st.caption("October 1–28, 2026 · 18 stations · saved, reproducible August-only forecasts · all times Cambridge local")
    cols = st.columns(3)
    cols[0].metric("Valid change records", f'{quality["valid_records"]:,} / {quality["records"]:,}')
    cols[1].metric("Hours with a valid observation", f'{quality["station_hours_with_valid_observations"]:,} / {quality["station_hours"]:,.0f}')
    cols[2].metric("Eligible forecast comparisons", f'{validation["overall"]["pairs"]:,} / {validation["candidates"]:,}')
    st.caption("The hour count is observation coverage, not evidence of continuous service or uptime.")
    a,b = st.columns([2,1])
    key = a.selectbox("Availability station", stations.station_id.tolist(),
                       format_func=dict(zip(stations.station_id, stations.name)).get, key="availability_station")
    date = b.selectbox("Availability date", pd.date_range("2026-10-01","2026-10-28").strftime("%Y-%m-%d").tolist(),
                        key="availability_date")
    observations, model_tab, audit = st.tabs(["Observed inventories", "Model validation", "Coverage and assumptions"])
    with observations:
        st.subheader("Inspect actual change records")
        if st.button("Load verified availability observations", key="availability_load", type="primary"):
            st.session_state.pop("availability_load_error", None)
            st.session_state.pop("availability_archive", None)
            try:
                with st.spinner("Verifying the pinned CityBikes archive…"):
                    st.session_state.availability_archive = get_archive()
            except (OSError, ValueError, RuntimeError, HTTPException) as exc:
                st.session_state.availability_load_error = f"Observations were not accepted: {exc}"
        if st.session_state.get("availability_load_error"):
            st.error(st.session_state.availability_load_error)
            st.caption("Retry loading the verified observations. Saved model validation and coverage remain available.")
        loaded = st.session_state.get("availability_archive")
        if loaded is None:
            st.write("Load the checksum-verified 12.6 MB archive to inspect trajectories. It downloads automatically "
                     "if absent. Saved coverage and model validation below work offline without this archive.")
        else:
            archive, seconds = loaded
            start = pd.Timestamp(date,tz=TZ).tz_convert("UTC")
            rows = availability.period_rows(archive.subset([key]),start,start+pd.Timedelta(days=1))
            st.caption(f"Verified archive preparation: {seconds:.2f} seconds; cached for repeated interactions.")
            if rows.empty:
                st.warning("No observations for this station/date. All 1,440 minutes are unknown.")
            else:
                st.plotly_chart(trajectory(rows), use_container_width=True, key="availability_trajectory")
                st.caption("Markers only: lines would imply unsupported inventory continuity. Rejected rows remain visible.")
                point = availability.point_summary(rows)
                st.write(f'{point["valid_records"]} valid of {point["records"]} records; '
                         f'{point["hours_with_valid_observations"]}/24 hours contain a valid observation.')
                point_cols = st.columns(2)
                for col, state in zip(point_cols, ("empty","full"), strict=True):
                    value = point[state+"_fraction"]
                    col.metric(state.title()+" fraction of valid records", "—" if value is None else f"{value:.1%}")
                st.caption("Record-weighted point frequencies, not time-based availability rates.")
                gap = st.select_slider("Maximum interval gap (minutes)", options=[2,5,10], value=5,key="availability_gap")
                duration = availability.duration_summary(rows,1440,gap)
                st.subheader("Conditional duration estimates")
                st.warning("Estimated only within qualifying short intervals. Unknown minutes are not filled. "
                           "Left versus right assignment tests assumed transition timing; neither is a confirmed duration.")
                covered, unknown = st.columns(2)
                covered.metric("Admitted minutes", f'{duration["admitted_minutes"]:.1f}')
                unknown.metric("Unknown minutes", f'{duration["unknown_minutes"]:.1f} / 1,440')
                st.dataframe(pd.DataFrame([dict(State=state.title(),
                    **{"Estimated minutes (left)":duration[state+"_minutes"],
                       "Estimated minutes (right)":duration[state+"_right_minutes"]}) for state in ("empty","full")]),
                    hide_index=True,use_container_width=True)
                if duration["admitted_minutes"]:
                    st.caption(f'Conditional availability over admitted time, left assignment: pickups '
                               f'{duration["pickup_availability"]:.1%}; returns {duration["return_availability"]:.1%}. '
                               f'Coverage: {duration["coverage_fraction"]:.1%} of the selected day.')
                else:
                    st.caption("No qualifying intervals; duration-based availability is unknown.")
                with st.expander("Observation timestamps, capacity and rejection reasons"):
                    display = rows[["seen","source_time","bikes","free","usable_capacity","nominal_capacity","invalid"]].copy()
                    for clock in ("seen","source_time"):
                        display[clock] = display[clock].dt.tz_convert(TZ).astype(str)
                    st.dataframe(display,hide_index=True,use_container_width=True)
        st.subheader("Station risk and reporting coverage")
        st.caption("Ranked by empty fraction among valid CHANGE RECORDS, not probability at a random time. "
                   "Compare denominators and date-cluster intervals; reporting and missing-data bias remain.")
        fields = ["name","valid_records","valid_hour_fraction","empty_fraction","empty_date_cluster_interval",
                  "full_fraction","full_date_cluster_interval","pickup_available_fraction","return_available_fraction"]
        st.dataframe(stations.sort_values("empty_fraction",ascending=False)[fields], hide_index=True,use_container_width=True)
        with st.expander("Hour and day-type patterns"):
            st.dataframe(pd.DataFrame(quality["patterns"]),hide_index=True,use_container_width=True)
            st.caption("Record-weighted fractions; every row includes its count. No inference of duration or rider failures.")
    with model_tab:
        st.subheader("Held-out point predictions versus persistence")
        st.write("The unchanged August model predicts each station from a past observed inventory. "
                 "Follow-up is the nearest collection to 30 minutes, within 25–35 minutes. "
                 "All intervening records must pass quality, capacity and gap checks. Future values are used only for scoring.")
        st.dataframe(score_table(validation["overall"]),hide_index=True,use_container_width=True,
                     column_config={name:st.column_config.NumberColumn(format="%.4f")
                                    for name in ("Forecast","Persistence")})
        st.caption("Lower errors are better. Persistence holds the initial observed stock fixed. Brier scores compare "
                   "final empty/full probabilities to observed states, not whether a station was ever empty/full.")
        pairs = pd.DataFrame(validation["records"])
        selected = pairs.loc[pairs.station_id.eq(key) & pairs.date.eq(date)] if len(pairs) else pairs
        if selected.empty:
            st.info("No eligible forecast comparisons for the selected station/date. No substitute observations are used.")
            eligible_dates = sorted(pairs.loc[pairs.station_id.eq(key), "date"].unique()) if len(pairs) else []
            if eligible_dates:
                st.button("Show first eligible validation date for this station", key="availability_first_pair",
                          on_click=select_date, args=(eligible_dates[0],))
            else:
                st.caption("This station has no qualifying validation pairs under the frozen criteria.")
        else:
            figure = go.Figure()
            times = pd.to_datetime(selected.followup_seen).dt.tz_convert(TZ)
            for column,label,symbol,size in (("observed_bikes","Observed follow-up bikes","circle",9),
                                 ("predicted_bikes","Forecast mean bikes","diamond",9),
                                 ("initial_bikes","Persistence bikes","circle-open",15)):
                figure.add_scatter(x=times,y=selected[column],mode="markers",name=label,
                                   marker=dict(size=size,symbol=symbol))
            figure.update_layout(xaxis_title="Follow-up collection time · Cambridge",yaxis_title="Available bikes",height=350,
                                 hovermode="x unified", xaxis=dict(tickformat="%H:%M",range=[
                                     times.min()-pd.Timedelta(minutes=30),times.max()+pd.Timedelta(minutes=30)]),
                                 legend=dict(orientation="h", y=1.18),margin=dict(t=45,b=45))
            st.plotly_chart(figure,use_container_width=True,key="availability_predictions")
            st.dataframe(selected.drop(columns=["station_id","name"]),hide_index=True,use_container_width=True)
            st.caption("Initial and follow-up clocks are retained in the table (UTC). Path percentiles describe historical "
                       "path spread, not calibrated uncertainty. Provider-clock predictions are a timestamp sensitivity.")
        group = st.selectbox("Compare prediction performance by", ["name","hour","day_type","demand_band"],
                             format_func={"name":"Station","hour":"Hour","day_type":"Day type","demand_band":"Forecast demand"}.get,
                             key="availability_group")
        grouped = pd.json_normalize(validation["groups"].get(group,[]))
        labels = {"group":"Group", "pairs":"Comparisons", "dates":"Dates",
                  "inventory_mae":"Forecast error (bikes)", "persistence_mae":"Persistence error (bikes)",
                  "empty.brier":"Empty-state score", "full.brier":"Full-state score"}
        if not grouped.empty:
            st.dataframe(grouped[list(labels)].rename(columns=labels),hide_index=True,use_container_width=True,
                         column_config={label:st.column_config.NumberColumn(format="%.3f")
                                        for field,label in labels.items() if field not in ("group","pairs","dates")})
            with st.expander("All subgroup metrics and uncertainty intervals"):
                st.dataframe(grouped,hide_index=True,use_container_width=True)
        with st.expander("Calibration, paired uncertainty and clock sensitivity"):
            st.json({"overall":validation["overall"],"provider_clock_sensitivity":validation["provider_clock_sensitivity"]})
            st.caption("Probability minus observed fraction below zero indicates underprediction. Intervals resample dates; "
                       "they do not repair coverage selection. Demand bands use forecast hourly pickups + returns: <2, 2–<6, ≥6.")
        st.caption("The original 468-observation validation remains in Demand-aware comparison. This stricter, "
                   "different sample supplements it; scores are not directly comparable across the two samples.")
    with audit:
        st.subheader("Coverage, exclusions and sensitivity")
        st.dataframe(pd.DataFrame(quality["durations"]),hide_index=True,use_container_width=True)
        st.caption("Network totals sum station-minutes. Primary gap threshold 5 minutes; sensitivity 2/10. "
                   "Availability rates are conditional on admitted intervals, never extrapolated to the whole month.")
        st.json({"rejected_row_reasons":quality["rejected_reasons"],"validation_exclusion_funnel":validation["exclusions"],
                 "capacity_semantics":quality["capacity_semantics"],"source_lag_seconds":quality["source_lag_seconds"]})
        st.dataframe(stations[["name","records","rejected_records","observed_days","hours_without_valid_observations",
                              "gap_median_seconds","gap_p95_seconds","gap_max_seconds","capacity_changes"]],
                     hide_index=True,use_container_width=True)
        st.write("CityBikes logs changes, not periodic uptime samples. Valid points require consistent IDs, active "
                 "renting/returning, nonvirtual service, integer feasible counts and provider lag ≤15 minutes. "
                 "Usable capacity is available bikes + docks; it may be below nominal slots due to unavailable equipment. "
                 "Above-nominal rows are rejected, not corrected. Reused provider clocks and unreported changes remain uncertain.")
        st.write("Duration estimates require consecutive valid rows, advancing provider clocks and equal reported capacities. "
                 "Forecast validation additionally rejects any observed intervening capacity change and gaps >15 minutes. "
                 "These retrospective exclusions create a selected sample. Last stock is assumed to persist until issue.")
        st.write("Operator movements, weather/events, station outages and latent failed requests are not modeled. "
                 "Completed trips are censored demand; other stations act as external flows. Prediction residuals cannot "
                 "identify which mechanism caused an error. This is observational model checking, not causal validation.")
        st.caption(f'Reproduction runtime: {report["runtime_seconds"]:.2f}s; point-validation stage: '
                   f'{validation["runtime_seconds"]:.2f}s. Saved analysis is immutable during dashboard interactions.')
        st.markdown("Sources: [CityBikes historical archive](https://data.citybik.es/) · "
                    "[Bluebikes system data](https://bluebikes.com/system-data). "
                    "Bike-share data by CityBikes contributors; raw files stay local and checksum-verified.")
