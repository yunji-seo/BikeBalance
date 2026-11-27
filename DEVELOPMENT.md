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

## Live Planning milestone — November 26, 2026

Scope is exclusively current-data rebalancing. Preserved `final-demand-integration` at `c13d00c4cb724d0c4ad977c5df097de48cbe0654` and created `live-rebalancing-planning` before edits. Existing raw sources, modules, tests and dashboard behavior were inspected before implementation.

- Reused the GBFS loader for the exact 18 stations; added use-time cohort/physical/freshness validation and explicit non-plannable archive fallback. Results are discarded on refresh, budget change or observation expiry, including expiry during computation.
- Reused the validated August-only estimator, exact source hash and endpoint normalization. Current-clock/midnight support already exists; unsupported DST patterns fail explicitly. Automatic atomic first-use download and in-memory fitting cache require no user scripts. October remains evaluation-only.
- Reused baseline strategies, inventory MILP, linked simulator and independent validators. Added an optional soft service-search deadline; omitted by all existing experiments, preserving baseline numerical behavior. Shared fixed paths make each live comparison consistent; in-model scoring is disclosed rather than presented as held-out performance.
- Added the dedicated Live Planning dashboard, observed/forecast/post-transfer tables, movement and service metrics, status/runtime diagnostics and both maps. Four-station, midpoint, recipes and saved demand comparison remain available.
- Added 38 offline tests covering source and feed failures, time boundaries, budget constraints, physical conservation, solver/time-limit handling, repeated interactions, map rendering and mode regressions. The preexisting 278 tests passed before integration; the expanded suite has 316 passing tests.
- Executed real-feed checks at budgets 0/12/20: 0.132/5.667/9.618 seconds total calculation; all returned plans passed independent validation. Successfully downloaded and verified the source from an empty cache. Aggregate runtime evidence is in `docs/live-verification.json`; raw inputs remain ignored.
- Inspected the actual browser workflow. Found and fixed a map-call argument error, added a map regression assertion, restarted the server, and verified both maps, transfers, forecasts, zero budget, input invalidation and repeated generation. The dashboard remains running locally on port 8527.
- Updated README and `docs/live-planning.md` with the workflow, provenance, measured evidence and limitations. No new historical replay, ML, reinforcement learning, vehicle routing or dispatch feature was added. No final validation or midpoint artifact was regenerated.
- **Final handoff, November 27:** implementation committed as `a8df0d8`. Final full suite: **316 passed in 17.53 seconds**; `pip check` found no broken requirements. The stable branch remains at `c13d00c`, and the historical analysis/data artifacts have no differences from that baseline.

## Historical Replay milestone — November 27, 2026

- **Preservation:** published `live-rebalancing-planning` to origin at `6bdcdd6` before creating the separate `historical-replay` development branch. Both Live Planning commits are retained; final/midpoint/saved-comparison artifacts are unchanged.
- **Protocol before outcomes:** `83ff036` froze as-of selection, 15-minute freshness, 10-minute network timestamp spreads, physical/service checks, preceding capacity stability, candidate clocks, budgets and matched controls. Inspected the raw CityBikes schema and existing hourly loader rather than reusing within-hour observations as start-of-hour stock.
- **Feasibility:** audited all 109,581 October rows for the 18 stations. Full-network reconstruction qualified at 0/84 original clocks and 0/1,792 fixed calendar times. Invalid latest rows block earlier valid observations; no interpolation or historical substitution. Found 5,482 above-nominal and two zero-capacity records, substantial sampling gaps, reused provider timestamps and frequent reported capacity changes.
- **Restricted alternative:** recorded `a5445ec` before inspecting policy outcomes. Selected the four stations with highest individual qualifying availability coverage, fixed across dates, with ID tie-breaks. Reapplied every quality threshold; seven candidate times on seven dates survive. The UI prominently discloses this restriction and its retrospective selection bias.
- **Implementation:** added raw-record reconstruction, vectorized calendar auditing, pinned automatic source preparation, exact subsequent linked-trip paths and Historical Replay mode. Reused the live comparison/scoring/table/map functions and validated August estimator; future trips are evaluation-only. A historical result carries actual collector/provider timestamps without inventing a feed timestamp. Date/time/budget changes invalidate prior results.
- **Experiments:** executed every eligible date at budgets 12 and 20, plus matched four-station fixed-stock controls under identical forecasts, paths and search limits. With actual stock, demand-aware tied MILP on six dates and was worse on one (+1 simulated request on October 14); matched fixed stock had two improvements, four ties and one worsening. All outcomes are retained in `analysis/replay_results.json`. Actual stock varies from 4 to 42 bikes. No claim is made that this selected subset overturns the original 18-station result.
- **Runtime:** actual-stock runs took 0.110–0.768 seconds; paired experiment loop 8.05 seconds after 14.79-second preparation. Browser cold preparation took 29.44 seconds, cached thereafter; inspected calculations took 0.353–0.971 seconds. All experiment service searches reported a local optimum, with global optimality unproven.
- **Tests:** 345 passed in 76.14 seconds (316 prior + 29 historical). New tests cover timestamp precision, as-of/future isolation, invalid latest rows, coverage and synchronization, capacity/duplicate handling, vectorized-calendar equivalence, future-trip leakage isolation, exact linked paths, zero/binding budgets, conservation, source failures and repeated UI interactions. Dependency verification found no broken requirements.
- **Browser:** verified actual data preparation, eligible date/time controls, timestamp/stock tables, both maps, transfers and forecast-versus-observed-trip columns. Inspected the unfavorable October 14 comparison, changed dates and budgets, generated zero and 20-bike-budget plans, and verified old results clear on input changes. Dashboard remains on local port 8528.
- **Documentation:** README, source attribution, frozen protocol, coverage/experiment report and progress log updated. Raw data stays ignored; only source metadata, aggregate quality statistics and analytical results are packaged. No vehicle routing, advanced ML or changes to previous results were introduced.
