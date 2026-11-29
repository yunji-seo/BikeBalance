# Historical Replay with actual historical starting inventories

## Current audit correction — November 28, 2026

The independent audit found that a detected capacity change was incorrectly timestamped at the **preceding** observation. Across a long collection gap, a change first reported two minutes before issue could therefore pass the preceding-15-minute stability rule. Both reconstruction and the vectorized calendar now date changes at the new observation. The first row has no comparator and is not itself a detected change. Boundary tests cover 120, 900 and 901 seconds.

Reprocessing the same pinned archive and unchanged candidate grid gives **0/84** and **0/1,792** eligible full-network states and **4/1,792** restricted states. The same four station IDs remain selected. Individual eligible counts are One Kendall Square **364**, Main/Albany **343**, University Park **334**, and Harvard/Greene-Rose **317**. Candidate issues with a preceding capacity change increase from 1,755 to **1,766**. Other raw-record diagnostics are unchanged.

| Eligible local issue (2026, EDT) | Actual bikes / capacity | Inventory MILP losses | Demand-aware losses | Matched fixed-stock demand-aware minus MILP |
|---|---:|---:|---:|---:|
| October 1, 21:00 | 19 / 79 | 0 | 0 | 0 |
| October 6, 17:45 | 4 / 78 | 0 | 0 | 0 |
| October 9, 11:00 | 42 / 80 | 0 | 0 | +2 |
| October 17, 16:45 | 19 / 80 | 0 | 0 | −1 |

Losses are simulated counterfactual requests, **not observed rider failures**. These columns match at budgets 12 and 20; all eight actual-state runs and eight matched controls were executed again. Actual-state paired differences are all zero; the descriptive bootstrap interval [0, 0] does not demonstrate population equivalence. The matched control has one improvement, two ties and one worse result, mean **+0.25**, date-bootstrap interval **[−0.75, 1.50]**. Four retrospectively coverage-selected dates, including only one weekend date, cannot support a general service-benefit claim. Actual-state calculations took 0.167–0.402 seconds on the audit machine; timings are not guarantees.

October 8, 14 and 19 are now ineligible. This removes both a favorable matched-control case and the unfavorable actual-state October 14 case by the same data-quality rule. Original evidence is preserved byte-for-byte in [replay_results.json](../analysis/replay_results.json) and [replay_summary.json](../src/bikebalance/data/replay_summary.json), including October 14. The dashboard explicitly distinguishes it from the corrected sample. Outcomes at the four surviving dates are unchanged; a regression test compares every strategy summary in both conditions.

Current outputs are [replay_audit_results.json](../analysis/replay_audit_results.json), [replay_audit_summary.json](../src/bikebalance/data/replay_audit_summary.json), and [replay_quality.json](../src/bikebalance/data/replay_quality.json). Run `python analysis/replay_study.py` to regenerate these without overwriting the original reports. The code correction implements the original rule; this reanalysis occurred after outcomes were known and is not a new preregistered experiment.

## Using the dashboard

Select **Historical Replay → Load historical replay data**. Choose an eligible date and planning time, set the maximum bikes moved (zero is supported), and select **Generate replay plans**.

The view shows:

- The restricted scope and full-network rejection evidence.
- Actual historical available bikes/docks, usable and nominal capacity, collector and provider timestamps, observation age and network timestamp spreads.
- August-only pickup/return forecasts alongside actual completed-trip endpoint counts for the selected subsequent hour.
- Independently validated No Action, Greedy, Inventory MILP and Demand-aware transfers, post-transfer stocks, original-target imbalance, simulated unmet pickups/returns, moved bikes and bike-km.
- Interactive observation/transfer maps, runtime, actual solver/search status and post-issue capacity diagnostics.

Changing date/time/budget or reloading data clears the previous result. Strategy and tab changes reuse the generated result. Source files are downloaded automatically if absent, hash-verified and retained in ignored local storage. About 66 MB covers August training trips plus October trips and availability. Preparation and fitted indexes are cached in memory; no manual script is needed.

## Reconstruction and selection rules

For every modeled station:

1. Select the most recently **collected** record at or before issue. Invalid latest records block the state; do not search backward to find an older valid record.
2. Require both provider and collector times ≤ issue, provider ≤ collector, and both ages ≤900 seconds. Unknown collection timestamps fail closed. Times are interpreted as UTC consistently with the existing CityBikes loader.
3. Require known unique IDs, valid historical coordinates, nonnegative integer bikes/docks, positive usable capacity ≤ reported nominal slots, renting/returning flags equal to 1, and virtual false. Installed status is not available in this source.
4. Reject conflicting rows at the same collector timestamp; identical duplicates may collapse.
5. Require no observed usable/nominal capacity change within the preceding 15 minutes.
6. Across the entire modeled subset, require both collector and provider timestamp spreads ≤600 seconds.

No future availability row affects initial stocks or eligibility. These rules yield bounded-age last observations, not proof of the exact simultaneous physical state. Absence of a change row does not establish unchanged stock.


The four stations are selected once by individual eligible-time coverage, with station-ID tie breaks. Coverage selection uses the full month retrospectively and does not establish prospective validity. The [original protocol](historical-replay-protocol.md) and both result artifacts preserve the selection and experimental record.
