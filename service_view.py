"""Streamlit presentation of the reproducible saved demand experiment."""
import json

import pandas as pd
import plotly.express as px
import streamlit as st

from bikebalance import dashboard, service_dashboard as data
from bikebalance.charts import station_figure


def render():
    st.title("Balance and simulated rider service")
    st.caption("Saved experiment · 18 Cambridge stations · 24 Oct 2026, 17:53:54 UTC stock · 60-minute horizon")
    try:
        report = data.load_report()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        st.error(f"Saved demand comparison is unavailable or invalid: {exc}")
        return
    budget = st.sidebar.selectbox("Transfer budget (bikes)", [12, 20], key="service_budget")
    st.sidebar.caption("Saved, revalidated plans at two budgets. Editable targets and live snapshots are in Cambridge network.")
    st.info("Simulated shortages are model-based estimates, not observed rider failures. "
            "This preselected midpoint example illustrates a tradeoff; it is not representative performance evidence.")
    scenario, plans = data.report_plans(report, budget)
    table = data.comparison_table(report, budget)
    row = report["budgets"][str(budget)]
    forecast = pd.DataFrame(report["forecast"]).T.sum()
    a, b, c = st.columns(3)
    a.metric("Forecast pickups", f"{forecast.pickups:.1f}")
    b.metric("Forecast potential returns", f"{forecast.returns:.1f}")
    c.metric("Initial target deviation", sum(abs(s.initial_bikes-s.target) for s in scenario.stations))
    st.caption("Forecast: eight August windows, before plan selection. Evaluation: the same eight September windows "
               "for every strategy. A failed internal pickup cancels its linked return, so actual return attempts can be lower.")
    st.subheader("Compare strategies")
    st.dataframe(table, hide_index=True, use_container_width=True,
                 column_config={"Bike-km": st.column_config.NumberColumn(format="%.3f")})
    inv, demand = row["plans"]["Inventory MILP"], row["plans"]["Demand-aware"]
    difference = demand["means"]["unmet_total"] - inv["means"]["unmet_total"]
    st.write(f"At budget {budget}, the demand-aware plan has {difference:+.3f} simulated unmet requests "
             f"per hour versus inventory MILP, and uses {demand['bike_km']-inv['bike_km']:.3f} more bike-km. "
             f"Target deviation is {demand['total_deviation']} versus {inv['total_deviation']}.")
    st.write("Inventory MILP moves bikes toward half-capacity targets. Demand-aware search can move beyond those "
             "targets to stations with anticipated requests. For example, it gives MIT Pacific more starting bikes "
             "while leaving less at some high-target stations. Both conserve the same stock and respect capacity and movement limits.")
    if budget == 20:
        st.warning("Larger-budget reversal: fitted unmet requests fall to 0.625, but September evaluation rises to "
                   "1.625, versus 1.500 for inventory MILP. More budget does not guarantee better held-out service.")
    with st.expander("Paired variation and fitted results"):
        pairs = row["paired"]
        st.write(f"Service minus inventory: mean {pairs['mean']:+.3f}; paired SD {pairs['sd']:.3f}; "
                 f"date-bootstrap 95% interval [{pairs['bootstrap_95'][0]:+.3f}, {pairs['bootstrap_95'][1]:+.3f}]. "
                 "Only eight historical days; this interval excludes model uncertainty.")
        st.dataframe(pd.DataFrame([dict(Strategy=k, **r["training_means"]) for k, r in row["plans"].items()]),
                     hide_index=True, use_container_width=True)
        paths = []
        for strategy, values in row["plans"].items():
            for date, loss in zip(report["evaluation_windows"], values["paths"], strict=True):
                paths.append(dict(Date=date[:10], Strategy=strategy, **loss))
        st.plotly_chart(px.line(pd.DataFrame(paths), x="Date", y="unmet_total", color="Strategy", markers=True,
                               labels={"unmet_total": "Simulated unmet requests"}), use_container_width=True)
    st.subheader("Plan details")
    strategy = st.radio("Inspect demand comparison strategy", list(plans), index=3, horizontal=True,
                        key="service_strategy")
    map_tab, transfer_tab, stock_tab = st.tabs(["Station map", "Transfers", "Inventory and demand"])
    with map_tab:
        try:
            st.plotly_chart(station_figure(scenario, plans[strategy], report["names"], synthetic=False),
                            use_container_width=True, theme=None, key="service_map")
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            st.warning(f"Map unavailable; tables remain available. {exc}")
        st.caption("Arrows are direct bike transfers completed before the horizon. Bike-km is a movement-cost proxy, not a vehicle route.")
    with transfer_tab:
        transfers = dashboard.transfer_table(scenario, plans[strategy], report["names"])
        if transfers.empty:
            st.info("This plan moves no bikes.")
        st.dataframe(transfers, hide_index=True, use_container_width=True)
    with stock_tab:
        station = data.station_table(report, budget, strategy)
        st.dataframe(station, hide_index=True, use_container_width=True)
        st.download_button("Download station comparison", station.to_csv(index=False),
                           f"bikebalance-{budget}-{strategy}.csv", mime="text/csv")
    with st.expander("Plan status and operational assumptions"):
        st.write(f"Selected plan: {row['plans'][strategy]['status']}. "
                 "Inventory MILP certifies balance and distance within its target-restricted model. "
                 "Demand-aware search certifies only a one-bike local optimum when reported; "
                 "minimum routing distance for its chosen inventory does not prove globally optimal service.")
        st.write("Transfers happen before the horizon. Docks and capacities stay fixed. No trucks, operator moves, "
                 "rider diversion or latent failed requests are modeled. Historical completed trips are censored demand proxies. "
                 "Inventory balance need not improve network-wide service. Both objectives weight unmet pickups and returns equally.")
        st.json(row["plans"]["Demand-aware"]["search"], expanded=False)
    with st.expander("Observed availability and broader validation", expanded=True):
        summary_file = data.DATA / "final_validation.json"
        if summary_file.exists():
            validation = json.loads(summary_file.read_bytes())
            st.write("Fresh October evaluation: 28 dates × three times of day, with August-only optimization. "
                     "The same archived stock is used for all counterfactual replays; no October outcomes selected the plans.")
            st.dataframe(pd.DataFrame(validation["comparison"]), hide_index=True, use_container_width=True)
            st.caption("Paired differences are demand-aware minus inventory MILP; negative means fewer simulated losses. "
                       "Intervals resample whole dates across clocks, not individual stations.")
            observed = validation["observations"]
            period = "October 1–28"
        else:
            observed = report["observed_check"]
            period = "September 14–27 (previously explored)"
        st.write(f"Observed availability check · {period}: {observed['eligible_pairs']} eligible station-hours "
                 f"out of {observed['candidate_pairs']} candidates.")
        if observed.get("results"):
            st.dataframe(pd.DataFrame(observed["results"]).T.rename_axis("State").reset_index(),
                         hide_index=True, use_container_width=True)
        st.caption("Observed/predicted columns are point-state shares/probabilities. Lower Brier is better. "
                   "This uses recent reported stock at one station and a follow-up provider timestamp. "
                   "Irregular observations and unknown operator activity limit inference. It does not count failed riders "
                   "or validate the rebalancing counterfactual across the full network.")
    st.download_button("Download experiment results", json.dumps(report, indent=2),
                       "bikebalance-service-demo.json", mime="application/json")
