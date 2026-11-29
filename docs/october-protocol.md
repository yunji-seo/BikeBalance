# October evaluation protocol

Originally recorded in commit `d47e624`, before October outcomes were fetched.


- Retain the existing demonstration and eight-August/eight-September comparison as exploratory evidence, not a new test.
- Train on August 3–31 completed trips only. Do not retune the model or select a strategy using October outcomes. September was already explored; it is development data.
- New final evaluation: all complete October 1–28 days, at 08:00, 13:53:54 and 17:00 Cambridge time, 60-minute horizons, weekday/weekend groups, B=12 and B=20. Keep every group, including negative results. These times cover commute and the preselected midday demo. Use all matching August windows equally, with existing search limits (30 iterations, 10,000 inventories, 2-second routing calls).
- All strategies use identical archived October 24 starting stock and capacities and identical evaluation paths. Applying historical requests to fixed stock is **counterfactual replay**, not historical operational forecasting or observed failures. The final evaluation source must never be passed to optimization. Future dummy issue dates only select clock/day type after publication; actual path source dates are recorded.
- Report paired per-day strategy differences, sample SD, empirical 5th/95th quantiles and date-cluster bootstrap 95% intervals (2,000 replicates, seed 20261126). Resample dates jointly across clocks and budgets; do not treat station rows or draws as independent days. Intervals describe this small empirical sample, not model uncertainty or causal impact.
- Compare frozen August forecast endpoint counts with October completed endpoints. For availability, reuse the preexisting eligible-pair diagnostic at 08:00/17:00 on October observations if available. Report coverage and persistence Brier reference. Empty/full observations are states, never failed-transaction counts.
- Reversal tests use only the already explored August/September example: exact full-library enumeration (no Monte Carlo draw noise), per-date/station differences, even/odd August window refits, no-warm-start sensitivity, increased search limits, and linked-trip ablation scored on the same fixed plans. The ablation is diagnostic only and must not replace production linked accounting.
- If October source access/identity fails, document the exact blocker and use clearly labeled additional exploratory September clock periods; do not relabel reused September as untouched testing.
