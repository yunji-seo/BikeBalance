# Final validation and the larger-budget reversal

The dashboard now integrates the preselected midpoint example at budgets 12 and 20. Fresh October evaluation supports lower simulated shortages on average for the demand-aware policy under the fixed-stock replay assumptions, with increased movement cost and some worse individual periods. It does not establish actual rider-service gains. The original unfavorable September result remains unchanged.

## Protocol and separation of evidence

The [protocol](../docs/october-protocol.md) was committed at `d47e624` before fetching October outcomes. The demonstration was already selected at midpoint; September data had already been explored and are not a new independent test. Model structure, search limits, budgets, times of day and evaluation dates were frozen before October inspection. No model was selected or retuned using the new results.

August 3–31 completed trips train station/clock weekday/weekend windows. The service optimizer receives only those August paths. Every strategy then faces exactly the same October paths, starting bikes and usable docks. The test includes all October 1–28 dates at 08:00, 13:53:54 and 17:00 Cambridge time: 20 weekdays and eight weekend days, 84 periods per budget. Searches are grouped by weekday/weekend and clock, so six fitted service plans are evaluated at each budget. August contributes 21 weekday or eight weekend matching paths.

The October 24 archived station stock is held constant, including for morning/evening and earlier source dates. This is an intentionally controlled **counterfactual replay**, not reconstructed historical operational conditions. Future November issue dates select each clock/day-type signature after source availability; the actual historical source dates are retained in JSON. August's source availability is September 10, before any October observation used for point-state validation. October trip and availability bytes were first fetched November 26; source Last-Modified dates were November 5 and November 20. [Input manifest](final_inputs.json)

All methods conserve the same 135 starting docked bikes. Inventory MILP and Greedy restrict moves to initial half-capacity surplus/deficit pairs. Service search may use any physically feasible direct net-donor/net-receiver pairing. Thus these comparisons assess the combined policies, including their different target restrictions; they are not an isolated test of changing only the objective. The production simulator and its failed-pickup/linked-return cancellation rule are unchanged.

## Fresh October outcomes

Means are simulated unmet requests per 60-minute period, weighted equally over the 84 periods at each budget. No Action averages 30.810. Greedy and inventory MILP happen to choose identical objective values and stocks here and therefore have identical service outcomes.

| Budget | Inventory MILP | Demand-aware | Paired difference, service minus inventory | Paired SD | Date-bootstrap 95% interval | Better / tied / worse periods |
|---:|---:|---:|---:|---:|---|---|
| 12 | 28.214 | 23.393 | −4.821 | 3.909 | [−5.738, −3.916] | 76 / 6 / 2 |
| 20 | 27.595 | 20.595 | −7.000 | 6.246 | [−8.369, −5.654] | 76 / 5 / 3 |

Paired differences' empirical 5th/95th percentiles are −12/0 at B=12 and −18/0 at B=20. The bootstrap draws whole dates with replacement, retaining the three clock periods and both budgets together (2,000 draws; seed 20261126). Intervals describe empirical date variability conditional on this fixed model, cohort and stock. They do not measure structural model error, uncertainty in latent demand, or causal effects. Neighboring dates may be correlated, so these are exploratory uncertainty summaries, not a definitive population inference. Repeated bootstrap draws do not create new observed days.

The group breakdown prevents a quiet midday example from hiding commuter stress. Each cell below gives **pickup / return** mean loss. Distances are bike-km per initial plan; they are not per simulated trip.

| Period | Budget | Inventory pickup / return | Demand-aware pickup / return | Inventory / service bike-km | Service bikes moved | Inventory / service target deviation |
|---|---:|---|---|---|---:|---|
| Weekday 08:00 | 12 | 10.50 / 39.05 | 4.00 / 37.20 | 1.430 / 11.681 | 12 | 55 / 75 |
| Weekday 08:00 | 20 | 10.05 / 38.65 | 2.10 / 32.05 | 2.052 / 18.306 | 20 | 51 / 73 |
| Weekday 13:53:54 | 12 | 4.05 / 0 | 1.35 / 0 | 1.430 / 2.624 | 12 | 55 / 63 |
| Weekday 13:53:54 | 20 | 3.50 / 0 | 1.10 / 0 | 2.052 / 3.655 | 20 | 51 / 61 |
| Weekday 17:00 | 12 | 58.25 / 0.25 | 51.95 / 0.35 | 1.430 / 7.025 | 12 | 55 / 79 |
| Weekday 17:00 | 20 | 57.70 / 0.25 | 48.40 / 0.15 | 2.052 / 8.798 | 20 | 51 / 75 |
| Weekend 08:00 | 12 | 4.125 / 0.750 | 0.625 / 0.750 | 1.430 / 2.883 | 8 | 55 / 75 |
| Weekend 08:00 | 20 | 4.125 / 0.500 | 0.625 / 0.750 | 2.052 / 2.883 | 8 | 51 / 75 |
| Weekend 13:53:54 | 12 | 4.375 / 0 | 2.250 / 0 | 1.430 / 3.322 | 12 | 55 / 65 |
| Weekend 13:53:54 | 20 | 3.750 / 0 | 1.125 / 0 | 2.052 / 6.862 | 20 | 51 / 59 |
| Weekend 17:00 | 12 | 4.500 / 2.250 | 3.125 / 1.750 | 1.430 / 2.791 | 12 | 55 / 63 |
| Weekend 17:00 | 20 | 4.000 / 2.000 | 2.750 / 1.500 | 2.052 / 4.702 | 20 | 51 / 65 |

Inventory MILP moves 12 bikes at B=12 and 14 at B=20. Every final search reached `local_optimum`; no global service certificate is asserted. The weekend morning search stops after eight moves even with the larger ceiling. Budget is an upper bound, not a quota. Lower total loss can coexist with worse return loss: at weekday 17:00/B=12 the service return mean rises from 0.25 to 0.35.

## Forecast and observed availability checks

Across every October clock/day-type group, the frozen station-clock profile has lower completed-pickup and completed-return MAE than the station-average reference. For example, weekday 17:00 pickup MAE is **5.100 vs 10.349**; weekday 08:00 return MAE is **4.726 vs 9.687** trips per station-period. Forecast accuracy is not evidence that all attempted requests were measured. Full endpoint-level errors, losses and per-date differences are in [final_results.json](final_results.json).

For a distinct observed-state diagnostic, the existing eligibility rule considers 18 stations × 28 days × two clock hours = 1,008 station-hours. **468 qualify**: a recent prior source report (≤15 minutes), a later same-hour source timestamp, and equal positive usable capacity. The model replays each station through that actual follow-up provider time with other stations treated as external. This avoids pretending the archive supplies a synchronized full-network starting state.

| Point state | Observed share | Mean predicted probability | Simulation Brier | Persist-start Brier |
|---|---:|---:|---:|---:|
| Empty | 0.1880 | 0.1547 | 0.1380 | 0.2073 |
| Full | 0.0449 | 0.0286 | 0.0378 | 0.0513 |

Lower Brier is better. Both extremes remain underpredicted. The archive contains 98,855 candidate change records for this diagnostic interval, of which 44 fail freshness/service checks; all 18 native station IDs match, with zero name disagreements against the frozen cohort. Change-triggered observation coverage is selective, and operator movements/capacity changes between reports are not modeled. These are reported **states**, never counts of failed transactions. They test a limited model assumption, not the counterfactual rebalancing effect or full-network calibration. [CityBikes source and attribution](https://data.citybik.es/)

## Why the original larger-budget result reversed

The original example was recomputed from source files. It still yields 1.250 service losses at B=12 and 1.625 at B=20, versus inventory MILP's 1.500 at both. B=12 service has deviation 65 and 3.322 bike-km, versus 55 and 1.430 for inventory. B=20 service has deviation 59 and 6.862 bike-km, versus 51 and 2.052. The service plan protects demand-sensitive stations such as MIT Pacific (one starting bike becomes six/seven) instead of filling geographically cheap half-capacity targets first.

| Hypothesis | Test and evidence | Supported interpretation |
|---|---|---|
| Random simulation draw noise | Both fit and evaluation enumerate all eight equally weighted paths; independent rerun reproduces the original values. | No Monte Carlo draw noise explains these published means. Eight historical days still give weak generalization evidence. |
| Forecast mismatch / scenario overfitting | August profile overpredicts September potential pickups by 0.354 per station and returns by 1.361; station mean absolute differences are 0.993 and 1.528. Even/odd August refits change allocations and held-out loss substantially. | Consistent with forecast/sample sensitivity; not proof of a unique causal mechanism. |
| Too-small iteration/evaluation limits | Double limits to 60 iterations / 20,000 inventories. Both budgets return the identical original stock, loss and distance. | A premature configured search limit is not the cause here. Global optimality remains unproven. |
| Warm-start artifact | Remove the inventory warm start. Both searches converge to the identical original inventory and objective values. | That initialization does not explain this reversal. Other neighborhoods or starts could differ. |
| Objective/evaluation mismatch | Fit and held-out scoring both minimize equally weighted pickup + return losses. On September, active plans have zero unmet returns. Service has fewer stations ever empty at B=20 (1.125 vs 2.250) despite more request losses. | No scoring-definition mismatch in the main comparison. Counting exposed stations answers a different question from counting requests. |
| Linked network effects | On the same fixed plans, replace linked endpoints with independent attempts for a diagnostic ablation. Inventory/service means remain 1.500/1.250 at B=12 and 1.500/1.625 at B=20. No Action changes from 2.750 to 2.625. | Linked accounting matters in general but does not change this ranking in this fixed-plan test. It does not rule out effects on plan selection. Production cancellation remains intact. |
| Budget formulation / feasibility bug | Reconstruct every transfer, stock and cost. Moves equal half-L1 inventory change, capacities hold, total stock is 135. Inventory uses 14 at B=20, service uses 20. | The same movement ceiling is respected. Inventory's target restriction explains its unused budget; greater flexibility need not generalize. |

Sensitivity results (all scored on the original September paths):

| Training/search variant | B=12 mean losses | B=20 mean losses |
|---|---:|---:|
| Original eight August windows | 1.250 | 1.625 |
| Even-position August windows only (four) | 2.250 | 3.125 |
| Odd-position August windows only (four) | 2.000 | 1.500 |
| No inventory warm start | 1.250 | 1.625 |
| Doubled search limits | 1.250 | 1.625 |

The even/odd variants are diagnostics, not recommended replacements. Selecting the best one on September and reporting its score as a new test would leak evaluation information.

At B=20 the service-minus-inventory per-day totals are **−4, +5, −2, 0, +4, 0, 0, −2**, summing to just +1 request across eight paths (+0.125 mean). September 6 adds losses at Mass Ave/Lafayette Square (+2), MIT Carleton (+2), and MIT at Mass Ave/Amherst (+1). September 19 adds losses across several donor stations, partly offset by One Kendall Square. Compared with the B=12 service plan, the larger plan loses two more requests on September 6 and three more on September 19, while saving two on September 12. This accounts for its +0.375 mean worsening exactly.

The B=20 paired date-bootstrap interval is **[−1.750, +2.125]**, and B=12 is **[−1.625, +1.000]**. Both include zero. The midpoint result is a useful counterexample to guaranteed improvement, not statistically strong evidence that the demand-aware method is generally worse. The fresh October sample has a different result; neither replaces the other. [Full diagnostic output](reversal_results.json)

## Reproduction and limits

Use the locked CPython 3.12 environment and the [README commands](../README.md#testing-and-reproducibility). `build_dashboard.py` rebuilds the saved demonstration using August-only forecast summaries and September evaluation; `final_study.py` produces all October outcomes plus the packaged validation summary; `reversal_study.py` performs the exploratory diagnostics. The original `service_study.py` and reports remain unchanged. Source revisions trigger hash failures. Runtime is excluded from deterministic comparisons.

The strongest remaining limitation is outcome validity: completed trips are censored proxies for latent requests, not failed-rider observations. No diversion, operator moves, truck tours, fleet preference, demand response or in-horizon rebalancing is simulated. Historical internal bikes already in transit are assumed to have departed successfully. One fixed stock, one cohort and one new month cannot establish seasonal or citywide performance. Date-bootstrap intervals omit these uncertainties. A future prospective study would need synchronized states and separate evidence about attempted and abandoned transactions.
