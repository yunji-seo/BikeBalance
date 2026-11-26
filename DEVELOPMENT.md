# Final development record

## Recovered baseline (2026-11-26)

Read the `Design BikeBalance architecture` chat, the original term-project requirements and instructor feedback, the local `BikeBalance-design-plan.md`, and the implementation/analysis documents. The original inventory-only scope was extended in subsequent authorized milestones 4.5A–C; this final work integrates those modules rather than replacing the original project.

The local development history ends at `338edd1`; the clean publication checkout and GitHub main both point to `6bd32f2` (verified with `git ls-remote`). The publication contains the same Python implementation plus publication attribution and packaging changes. Work continues on `final-demand-integration` in that checkout. Neither checkout had uncommitted changes. Original work and synced `sources/` are preserved.

| Existing milestone | Recovered status | Evidence |
|---|---|---|
| 1. Validated GBFS and frozen cohort | Complete | loader, archive, provenance, 49 original tests |
| 2. Scenarios, validator, baselines | Complete | immutable scenarios, 105 tests at milestone |
| 3. Two-stage inventory MILP | Complete | independent oracle, 164 tests |
| 4. Offline dashboard and four-station demo | Complete | Streamlit, maps, 175 tests |
| 4.5A. Data exploration | Complete | August–September input hashes, reports |
| 4.5B. Forecast and linked simulation | Complete | 212 tests, observed-state diagnostic |
| 4.5C. Service search | Complete as experimental module | 253 tests, unfavorable B=20 result retained |
| 5. Midpoint packaging | Complete | public midpoint tag, README, prior narration |
| Final dashboard integration | Partial at baseline | service modules not in app |
| Final validation, usability, handoff | Remaining | independent month, reversal, scenario replay, clean install |

## Refined milestones and feedback mapping

1. **P0: Integrated saved experiment.** Reuse the original October-stock demonstration at B=12/20 (chosen before new evaluation). Compare No Action, Greedy, inventory MILP and service search, including original-target deviation, forecast pickups/returns, simulated pickup/return losses, moves, bike-km, station stock, maps, and solver status. Preserve editable inventory mode and four-station example. Acceptance: offline AppTest, transfer/stock reconciliation, explicit saved-result labels, stale-input isolation.
2. **P0: Frozen extended evaluation.** Follow the protocol below. Acceptance: hashes, path dates, paired losses, variability, forecast error and observed-state diagnostics; no favorable-result selection. Depends on existing simulator and new source availability, not on UI.
3. **P0: Reversal diagnosis.** Reproduce original numbers; examine path/station contributions, training-window sensitivity, linked-return ablation, objective mismatch and budget feasibility. Distinguish tested evidence from unidentifiable causes. Acceptance: reproducible diagnostic output and unfavorable results retained.
4. **P1: Final reliability and handoff.** Restore planned scenario save/reload, document assumptions and every feedback response, verify UI and clean export/install, commit meaningful milestones. Acceptance: passing tests, inspected running dashboard, reproducible report, readiness matrix and short final demo script.

This covers the reviewers' focused demand dashboard and two-budget tradeoff (1), additional held-out periods/availability checks (2), larger-budget reversal (3), and concise operational assumptions plus presentation quality (4). No routing, dispatch, weather model or new platform is added.

## Frozen protocol, recorded before fetching October outcomes

- Retain the existing demonstration and eight-August/eight-September comparison as exploratory evidence, not a new test.
- Train on August 3–31 completed trips only. Do not retune the model or select a strategy using October outcomes. September was already explored; it is development data.
- New final evaluation: all complete October 1–28 days, at 08:00, 13:53:54 and 17:00 Cambridge time, 60-minute horizons, weekday/weekend groups, B=12 and B=20. Keep every group, including negative results. These times cover commute and the preselected midday demo. Use all matching August windows equally, with existing search limits (30 iterations, 10,000 inventories, 2-second routing calls).
- All strategies use identical archived October 24 starting stock and capacities and identical evaluation paths. Applying historical requests to fixed stock is **counterfactual replay**, not historical operational forecasting or observed failures. The final evaluation source must never be passed to optimization. Future dummy issue dates only select clock/day type after publication; actual path source dates are recorded.
- Report paired per-day strategy differences, sample SD, empirical 5th/95th quantiles and date-cluster bootstrap 95% intervals (2,000 replicates, seed 20261126). Resample dates jointly across clocks and budgets; do not treat station rows or draws as independent days. Intervals describe this small empirical sample, not model uncertainty or causal impact.
- Compare frozen August forecast endpoint counts with October completed endpoints. For availability, reuse the preexisting eligible-pair diagnostic at 08:00/17:00 on October observations if available. Report coverage and persistence Brier reference. Empty/full observations are states, never failed-transaction counts.
- Reversal tests use only the already explored August/September example: exact full-library enumeration (no Monte Carlo draw noise), per-date/station differences, even/odd August window refits, no-warm-start sensitivity, increased search limits, and linked-trip ablation scored on the same fixed plans. The ablation is diagnostic only and must not replace production linked accounting.
- If October source access/identity fails, document the exact blocker and use clearly labeled additional exploratory September clock periods; do not relabel reused September as untouched testing.

## Decisions and limitations

The dashboard will ship aggregate analytical results, not redistributable raw historical trips. Plans are independently revalidated on load. Reproduction scripts invoke the existing optimizer and simulator; the saved view works offline without a long solve. Inventory and demand objectives have different feasible target restrictions and are labeled accordingly. The original service validator's zero deviation is to routing targets, so presentation must recompute deviation against original half-capacity targets.

Final completion, experiments, tests and commits are recorded below as work proceeds.

## Completed final work

- **Plan recovery/protocol:** committed `d47e624` before fresh October downloads.
- **Integration/replay:** committed `e1fdd1d`. Added offline saved comparison, four policies, both budgets, forecasts, original-target deviation, maps/tables, local-search status, uncertainty and recipe download/reload. Existing numerical components remain intact. Rebuilt original demo from hashed sources: original values reproduced exactly.
- **Fresh validation:** executed all 12 prespecified group/budget studies on October 1–28 and 468 eligible observed-state pairs. Saved complete path losses and paired date uncertainty; no final-test tuning. No download blocker remained after approved network access.
- **Reversal:** executed eight sensitivity searches plus per-date/station accounting, forecast-error and fixed-plan linkage diagnostics. Doubled limits and absent warm starts reproduce the original allocations; half-window fits differ. Unfavorable results retained.
- **Reliability:** 278 tests pass in the newly installed CPython 3.12 environment; `pip check` passes. Numerical examples reproduce. A November 26 live loader check accepts all 18 stations; the original archive is unchanged. Browser inspection verified both demand budgets, maps/tables and original four-station demo. Initial sandbox socket denial was resolved by the approved local server.
- **Documentation:** README, final evidence report, exact feedback mapping, grading/readiness assessment, operational limits and four-minute presentation sequence completed. Raw historical inputs remain ignored; analytical summaries are packaged for offline use.

The fresh October result favors service on average but not every period. This has not changed the model, scenario selection or original September evidence. Remaining empirical limits are fixed stock, one new month, censored completed trips, selective observation coverage, unmodeled diversion/operator moves and local rather than global service search. These are disclosed rather than hidden behind further interface features.

Owner deliverable remaining: rehearse/record and submit the final presentation. The code deliverable is a feature branch based on the published baseline; merging it or hosting a public service is distinct from local completion. Clean-export and final branch delivery details are recorded in `docs/final-readiness.md`.
