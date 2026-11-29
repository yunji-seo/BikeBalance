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

Current outputs are [replay_audit_results.json](../analysis/replay_audit_results.json), [replay_audit_summary.json](../src/bikebalance/data/replay_audit_summary.json), and [replay_quality.json](../src/bikebalance/data/replay_quality.json). Run `python analysis/replay_study.py` to regenerate these without overwriting the original reports. The code correction implements the original rule; this reanalysis occurred after outcomes were known and is not a new preregistered experiment. See [the independent audit](final-audit.md) for verification.

## Preserved original milestone report — superseded eligibility

**Everything below records the earlier seven-date implementation and its original verification.** Its eligible counts, results and October 14 browser example must not be presented as current admissible replay evidence. Original coverage is embedded in `analysis/replay_results.json`; standalone `replay_quality.json` now contains corrected coverage.

Historical Replay is complete as a **restricted four-station workflow**. A full 18-station replay would not meet the frozen quality criteria. The dashboard therefore offers only seven eligible historical dates/times for one fixed coverage-selected subset; it never fills missing inventories or presents a partial network as complete.

The [protocol](historical-replay-protocol.md) was committed before strategy evaluation (`83ff036`); the coverage-based fallback was recorded before examining policy outcomes (`a5445ec`). Live Planning remains preserved at `6bdcdd6` and was successfully published to `origin/live-rebalancing-planning` before this branch began.

## Using the dashboard

Select **Historical Replay → Load historical replay data**. Choose an eligible date and planning time, set the maximum bikes moved (zero is supported), and select **Generate replay plans**.

The view shows:

- The restricted scope and full-network rejection evidence.
- Actual historical available bikes/docks, usable and nominal capacity, collector and provider timestamps, observation age and network timestamp spreads.
- August-only pickup/return forecasts alongside actual completed-trip endpoint counts for the selected subsequent hour.
- Independently validated No Action, Greedy, Inventory MILP and Demand-aware transfers, post-transfer stocks, original-target imbalance, simulated unmet pickups/returns, moved bikes and bike-km.
- Interactive observation/transfer maps, runtime, actual solver/search status and post-issue capacity diagnostics.

Changing date/time/budget or reloading data clears the previous result. Strategy and tab changes reuse the generated result. Source files are downloaded automatically if absent, hash-verified and retained in ignored local storage. About 66 MB covers August training trips plus October trips and availability. Preparation and fitted indexes are cached in memory; no manual script is needed.

## Feasibility and coverage

[CityBikes](https://data.citybik.es/) provides monthly station-status **change records**, not synchronized snapshots. The existing hourly aggregation selected records within an hour, which would be unsuitable as initial stock at that hour's start. The new reconstruction operates on the raw chronological records and selects only observations already collected at issue.

The pinned October file contains **109,581 records across all 18 stations** (whole monthly file). For the October 1–28 candidate calendar:

| Check | Result |
|---|---:|
| Original 08:00 / 13:53:54 / 17:00 clocks | **0 / 84** full-network eligible |
| Fixed 15-minute calendar, 06:00–21:45 | **0 / 1,792** full-network eligible |
| Candidate issues with at least one missing station | 6 |
| Candidate issues with a stale/future latest station | 1,765 |
| Candidate issues with an invalid latest record | 420 |
| Candidate issues with a preceding capacity change | 1,755 |
| Candidate issues satisfying both timestamp-spread bounds | 12 |
| Restricted four-station eligible times | **7 / 1,792**, on seven dates |

Rejection counts overlap. Missing stations refer to no prior collected row in this archive, while stale rows remain explicitly stale. The whole-file row audit rejects **5,526 records**. Of these, **5,484 (5.00% of all rows)** fail physical checks: 5,482 exceed nominal capacity and two have zero usable capacity. Four provider timestamps lag collection by more than 900 seconds; none are missing or future-dated. There are no duplicate collector timestamps for a station in this input. Service and timestamp failures overlap with physical failures.

Collector-minus-provider lag ranges from **11 to 1,051 seconds**, median **93**, 95th percentile **157**. There are **7,331 station/provider-time groups with differing stock counts**. Thus a reused provider timestamp is not proof of a simultaneous unchanged inventory. Per-station median collection gaps range from **61–238 seconds**; station-specific 95th-percentile gaps range from **481–9,486 seconds**. The archive contains **69,893 adjacent usable-capacity changes** across the 18 station histories. These arithmetic capacity changes may reflect equipment changes, asynchronous updates or inconsistent reporting; they do not establish operator maintenance actions.

The original station-level diagnostics and seven accepted timestamps are preserved in the `coverage` field of [replay_results.json](../analysis/replay_results.json); [replay_quality.json](../src/bikebalance/data/replay_quality.json) now holds the corrected four-time calendar. Source URLs, original retrieval information and exact hashes are in [replay_sources.json](../src/bikebalance/data/replay_sources.json), copied from the prior frozen input manifest. Raw archives and individual rides remain excluded from Git.

## Reconstruction and selection rules

For every modeled station:

1. Select the most recently **collected** record at or before issue. Invalid latest records block the state; do not search backward to find an older valid record.
2. Require both provider and collector times ≤ issue, provider ≤ collector, and both ages ≤900 seconds. Unknown collection timestamps fail closed. Times are interpreted as UTC consistently with the existing CityBikes loader.
3. Require known unique IDs, valid historical coordinates, nonnegative integer bikes/docks, positive usable capacity ≤ reported nominal slots, renting/returning flags equal to 1, and virtual false. Installed status is not available in this source.
4. Reject conflicting rows at the same collector timestamp; identical duplicates may collapse.
5. Require no observed usable/nominal capacity change within the preceding 15 minutes.
6. Across the entire modeled subset, require both collector and provider timestamp spreads ≤600 seconds.

No future availability row affects initial stocks or eligibility. These rules yield bounded-age last observations, not proof of the exact simultaneous physical state. Absence of a change row does not establish unchanged stock.

Because no full network qualifies, one **fixed** subset is selected using only availability coverage. Rank the original 18 by individual eligible-time count on the fixed calendar, tie-breaking by station ID; take the first four, then reapply all network rules jointly:

| Station | Individually eligible candidate times |
|---|---:|
| One Kendall Square at Hampshire St / Portland St | 418 |
| University Park | 405 |
| Main Street/Albany Street/Technology Square | 400 |
| Harvard St at Greene-Rose Heritage Park | 391 |

The subset is selected retrospectively using the month’s coverage, not separately for each date or using trip outcomes. It is not a prospective deployment-selection rule. Remaining stations become external endpoints in linked-trip accounting.

## Experimental results

Every eligible date is included at budgets **12 and 20**. The prespecified nearest-midday-per-date rule retains all seven because each date has exactly one eligible time. Forecasting uses the validated **August 3–31** model, available September 10. All optimization paths precede the selected October issue. Evaluation extracts the **exact subsequent 60-minute historical trip path**, retaining in-transit rides and linked returns; it does not substitute another date or sample a matching day.

All policies share that evaluation path. Future trips are evaluation-only; tests explicitly change future trips and verify that forecasts and transfer choices remain unchanged. A matched control reruns the same times, four IDs, forecast paths, observed paths, budgets and search limits against the preserved October 24 stock/capacities. This control is separate from the original 18-station unlimited-search October report.

Actual total stock ranges from **4 to 42 bikes**, with **77–80 usable spaces**, versus the matched fixed-stock control’s **8 bikes / 76 spaces**.

| Local historical issue | Actual bikes | Usable capacity | No Action losses | Inventory MILP losses | Demand-aware losses |
|---|---:|---:|---:|---:|---:|
| Oct 1, 21:00 | 19 | 79 | 1 | 0 | 0 |
| Oct 6, 17:45 | 4 | 78 | 0 | 0 | 0 |
| Oct 8, 08:30 | 41 | 79 | 0 | 0 | 0 |
| Oct 9, 11:00 | 42 | 80 | 0 | 0 | 0 |
| Oct 14, 15:30 | 29 | 77 | 1 | 0 | **1** |
| Oct 17, 16:45 | 19 | 80 | 0 | 0 | 0 |
| Oct 19, 21:30 | 9 | 78 | 0 | 0 | 0 |

All dates are 2026, EDT. These are **simulated counterfactual unmet requests**, not observed rider failures. The loss columns happen to match for budgets 12 and 20; all 14 runs remain in the artifact. Greedy also has zero simulated losses in these actual-stock scenarios. Low observed-path loss does not establish low latent demand: completed trips censor failures and were produced under actual operations.

At each budget:

| Starting-state condition | Demand-aware better / tied / worse than MILP | Mean service-minus-MILP loss | Date-bootstrap 95% interval |
|---|---|---:|---|
| Actual reconstructed stock | **0 / 6 / 1** | **+0.143** | [0.000, 0.429] |
| Matched fixed stock | **2 / 4 / 1** | **0.000** | [−0.571, 0.714] |

The matched fixed-stock favorable dates are October 8 and 17 (−1 each); October 9 is unfavorable (+2). With actual stock, October 14 is unfavorable (+1), and the other dates tie. Against No Action, actual-stock demand-aware planning improves October 1 but not October 14. Nothing is omitted for being unfavorable.

Inventory MILP averages **5.143 moved bikes / 2.423 bike-km** at both budgets. Demand-aware averages **7.429 / 3.720** at budget 12 and **7.714 / 3.850** at budget 20. In this small selected sample it uses more movement without outperforming MILP on subsequent observed trips. All searches reached a one-bike local optimum; none claims global service optimality.

**Interpretation:** actual starting inventories materially change individual policy comparisons and eliminate the two matched-control favorable cases. This sample does not support a general demand-aware advantage. It also cannot overturn or directly reproduce the original 18-station October conclusion: cohort, eligible dates and computational limits differ. Seven coverage-selected dates (only one weekend) provide weak generalization evidence; bootstrap intervals are descriptive.

Every horizon has later records reporting different capacity at **2–4 stations**. Those future records are diagnostic only, never eligibility filters or planning inputs. The simulator holds starting capacity fixed, so these changes/inconsistencies further limit interpretation. Rerouting, failed unrecorded requests, actual operator moves and transfer execution times are unmodeled.

Full analytical results, both control conditions, all strategy metrics and statuses are in [replay_results.json](../analysis/replay_results.json). The dashboard carries [a compact summary](../src/bikebalance/data/replay_summary.json). Reproduction is optional:

```powershell
.\.venv\Scripts\python.exe analysis/replay_study.py
```

## Verification and runtime

- **345 tests pass in 76.14 seconds**: all 316 prior tests plus 29 historical tests. Coverage includes microsecond/ns timestamp alignment, strict as-of selection, future-row exclusion, missing/invalid/stale observations, synchronization, conflicting duplicates, pre-issue capacity changes, vectorized-calendar equivalence, forecast availability, future-trip leakage isolation, exact paths/in-transit/linked cancellation, zero/binding budgets, independent conservation checks, source failures and repeated dashboard interactions.
- All 14 actual-stock calculations and their matched controls completed. Actual-stock runs took **0.110–0.768 seconds**; the paired experiment loop took **8.05 seconds** after preparation. Source verification and data preparation took **14.79 seconds** in the experiment.
- Actual browser checks at `http://127.0.0.1:8528/` verified loading pinned data, eligible date/time selection, starting-stock tables/timestamps, both maps, transfers, forecast-versus-observed-trip tables, the October 14 unfavorable result, date/budget invalidation, zero budget and repeat generation at 20. Browser preparation took **29.44 seconds**; inspected calculations took **0.353–0.971 seconds**. This first-use cost is cached; downloads may add network time.
- All historical forecasts, source calendars and prior final-study artifacts remain distinct. The original four-station demonstration, Live Planning and saved comparison pass regression tests. No raw database or individual trip records are newly distributed.
