"""Presentation-only navigation and shared terminology; no analytical state mutation."""
import streamlit as st

GROUPS = {
    "Planning": {"Live Planning":"Plan from current station inventories",
                 "Historical Replay":"Plan from eligible historical inventories"},
    "Analysis": {"Observed Availability":"Inspect recorded availability and forecast accuracy",
                 "Demand-aware comparison":"Compare policies and review experimental evidence",
                 "Cambridge network":"Explore the preserved inventory benchmark"},
    "About": {"Four-station example":"Learn how balancing and movement cost interact"},
}


def choose(mode):
    st.session_state.workspace_mode = mode


def navigation(current):
    for group, modes in GROUPS.items():
        if current in modes:
            st.markdown(f"**{group}** · {modes[current]}")
    with st.expander("Find a workspace"):
        for group, modes in GROUPS.items():
            st.markdown(f"**{group}**")
            for mode, description in modes.items():
                st.button(mode, key="navigate_"+mode, on_click=choose, args=(mode,),
                          help=description, use_container_width=True, disabled=current == mode)
    with st.expander("How to read the results"):
        st.markdown("**Observed** means recorded station counts or completed trips. "
                    "**Forecast** means estimated future demand based on historical patterns. "
                    "**Simulated** means the outcome of a modeled scenario.")
        st.markdown("**Bikes moved** counts transfers against the budget. **Bike-km** combines "
                    "bikes moved and straight-line distance; it is not a truck route. "
                    "**Imbalance** measures distance from inventory targets.")
        st.markdown("Empty stations and simulated shortages are not directly observed failed rider transactions. "
                    "Recommended transfers are hypothetical; this app does not dispatch vehicles.")
        st.markdown("The inventory solver can certify its objective. Demand-aware search reports local "
                    "optimality or a search limit; it does not certify a global service optimum. "
                    "Each workspace retains its detailed assumptions and unfavorable findings.")
