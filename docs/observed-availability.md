# Observed availability and empirical validation

This milestone adds **Observed Availability** to the dashboard. The prior Live
Planning, Historical Replay, four-station example, midpoint comparison and October
results are preserved. It adds observational model checking, not a new optimizer.

## Workflow and provenance

Select **Observed Availability**, a station and a date. Saved coverage and model
scores work offline. **Load verified availability observations** checks the existing
12.6 MB CityBikes file, or downloads the pinned file automatically, for detailed
trajectories. The chart shows separate bike/dock markers and rejected observations,
without joining across unsupported gaps. Observation clocks and capacities are
inspectable. A 2/5/10-minute control changes conditional duration estimates.

**Model validation** compares August forecasts, actual subsequent stock and
persistence, with errors by station, issue hour, day type and forecast demand.
When a selected date has no pair, the UI offers the first qualifying date for that
station; it never silently replaces the requested date. **Coverage and assumptions**
shows rejection counts, gap/capacity diagnostics, duration sensitivity and limitations.

The [protocol](availability-protocol.md) was committed as `015700a` before outcomes.
Source hashes are the existing CityBikes October SHA-256
`cb659eeeeee9203f4ce93af0779de4447022d86a6d3faa4721b7bf93b8ce7459`
and August trip SHA-256
`bbefb7b2d77bcd9ccaad50d1228a7226ab434c19006357a415a86f5b2dc18c23`.
The August 3–31 model was available September 10; October stock is evaluation data.
No October trip paths, stocks or outcomes fit this forecast. The study reuses the
original forecast, event simulator, linked-trip handling and conservation ledger.

Reproduction, from the repository root:

```powershell
.\.venv\Scripts\python.exe analysis/availability_study.py
```

The script verifies local inputs or retrieves pinned sources, and writes only
`src/bikebalance/data/availability_results.json`. It does not overwrite any earlier
experiment. The artifact contains derived coverage statistics and prediction-score
pairs, not individual rides or a replacement copy of the raw archive.

## Coverage and source semantics

The whole October source still contains **109,581** records for the frozen 18
stations. The prespecified October 1–28 local period contains **98,781** records:
**93,779 valid (94.94%)**, **5,002 rejected**. These counts differ from the old
hourly-panel validation because the temporal boundary and physical admission checks
are explicit here; this is not a revision of its 468-pair result.

At least one valid observation occurs in **9,011 / 12,096 station-hours (74.50%)**;
3,085 station-hours have none. Coverage by station ranges from 35.1% (Center Plaza)
to 92.0% (MIT at Mass Ave / Amherst St). This measures hours containing a record,
not feed uptime or complete observation of every state during those hours.

Collector-minus-provider lag is 11 seconds minimum, 93 median, 157 at the 95th
percentile, and 1,051 maximum. There are **6,630 station/provider-time groups with
different counts**, so provider time is not a unique inventory-version key.

Within the study period, **64,800** rows have available bikes + docks below nominal
slots, and **4,958** exceed nominal slots. Below-nominal sums can reflect unavailable
equipment under GBFS semantics, but this archive cannot determine why. Above-nominal
excess equals the archived e-bike count in only **892** cases; **2,031** above-nominal
rows report zero e-bikes. Subtracting e-bikes is therefore not a defensible correction.
Raw values are retained and infeasible observations rejected.

The [CityBikes collector](https://github.com/citybikes/analytics/blob/master/collect.py)
deduplicates bike/dock count pairs. Its [GBFS adapter](https://github.com/eskerda/pybikes/blob/master/pybikes/gbfs.py)
maps count/capacity/report fields; the [GBFS reference](https://gbfs.org/documentation/reference/)
separates availability from disabled equipment. Inspected current code explains
possible semantics but does not establish which version produced October records.
Frequent reported capacity changes cannot be labeled operator maintenance without
additional evidence. Capacity-only/status-only changes may be absent from a
count-change archive. See [source attribution](../DATA_LICENSES.md).

## Observed states and conditional durations

The highest empty fractions among valid change records are Lafayette Square at
Mass Ave / Main St / Columbia St (10.3%, 2,875 records), Main Street/Albany Street/
Technology Square (9.6%, 3,660) and Galileo Galilei Way at Main Street (9.6%, 2,334).
These are descriptive record rankings, **not** estimates of random-time shortage
risk. Different reporting/coverage patterns can change rankings. The dashboard
includes denominators, date-cluster intervals, full-state fractions, availability
fractions and hourly weekday/weekend patterns; the intervals do not repair selection.

Only consecutive valid observations with advancing provider clocks, unchanged
usable/nominal capacity and short gaps support the specified interval calculation.
Both endpoints must be inside the period. Invalid rows block intervals. No filling
or extrapolation occurs at edges or across rejected gaps.

| Maximum gap | Admitted station-minutes | Share of all station-time | Empty minutes, left/right | Full minutes, left/right |
|---|---:|---:|---:|---:|
| 2 minutes | 16,560.4 | 2.28% | 422.6 / 935.1 | 250.4 / 489.8 |
| **5 minutes (primary)** | **48,694.4** | **6.71%** | **1,668.4 / 3,167.7** | **1,095.3 / 1,566.6** |
| 10 minutes | 92,788.5 | 12.79% | 4,405.2 / 6,275.1 | 2,937.1 / 2,986.3 |

Left assignment holds the preceding count over each admitted interval. Right
assignment is a transition-timing sensitivity, not a bound. At the primary threshold,
**677,065.6 station-minutes (93.29%) remain unknown**. Conditional pickup/return
availability under left assignment is 96.57% / 97.75% over the admitted intervals.
These are emphatically **not whole-month availability rates**. The limited coverage
and sensitivity prevent defensible whole-period stockout-duration conclusions.

## Empirical point-state validation

All **12,096 hourly station-issues** were considered. The latest pre-issue row is
selected without skipping invalid records. Both ages must be ≤15 minutes. The
follow-up is nearest to +30 minutes within +25–35, selected by collection timestamp
before examining validity/stock. Every intervening row must be valid, capacity
constant, provider time nondecreasing, and collector gaps ≤15 minutes. The filters
use future quality only for evaluation selection; forecasts see no future stock.

The mutually exclusive, ordered rejection funnel is:

| First reason | Candidates |
|---|---:|
| Missing initialization | 8 |
| Invalid initialization | 139 |
| Stale initialization | 5,651 |
| No follow-up in fixed window | 1,967 |
| Invalid follow-up | 137 |
| Invalid intervening row | 960 |
| Observed capacity change | 2,888 |
| Unsupported intervening gap | 288 |
| **Eligible** | **58** |

The **58 pairs cover 24 dates and 17 stations**, with only 1–8 pairs per station.
University Park has no qualifying pair. No threshold was relaxed to increase this
sample. Forecast paths are projected onto individual stations: same-station trips
remain linked; other stations become unconstrained external endpoints. Initial
observed stock is explicitly carried to issue. Point predictions use final stock,
not ever-empty/full, and include events at the scored instant.

| Metric | August forecast | Persistence |
|---|---:|---:|
| Inventory MAE, bikes | **1.730** | 1.862 |
| Inventory RMSE, bikes | **2.285** | 2.435 |
| Empty-state Brier | **0.09790** | 0.10345 |
| Full-state Brier | **0.08453** | 0.13793 |

Mean signed inventory error (predicted minus observed) is +0.108 bikes. The paired
MAE difference is −0.132, with date-cluster 95% interval **[−0.368, +0.112]**; the
empty-Brier difference interval is **[−0.0384, +0.0246]**. Both include no improvement.
The full-Brier difference interval is **[−0.1085, −0.0077]**, favorable in this selected
sample, with only five observed full states. This is limited evidence, not general
empirical validation of the operational model.

Observed empty/full proportions are **12.07% / 8.62%**, compared with forecast mean
probabilities **8.42% / 6.16%**. Both are underpredicted on average, but the respective
probability-minus-observed intervals include zero. Using provider rather than
collector time gives MAE **1.726**, empty Brier **0.10002**, full Brier **0.08644**;
the broad interpretation is similar, without resolving timestamp ambiguity.

### Variation and unfavorable results

- Weekdays: 47 pairs, forecast MAE 1.478 versus persistence 1.596. Weekends: 11
  pairs, 2.807 versus 3.000. Weekend full-state probability is zero although one
  full state was observed. No claim of stable weekday/weekend differences is warranted.
- Forecast hourly demand 2–<6 endpoints: 17 pairs, forecast MAE **1.830 versus
  1.765** for persistence (worse). Empty probability 10.05% versus 23.53% observed
  indicates substantial underprediction in this small subgroup.
- Forecast demand ≥6: 41 pairs, MAE 1.689 versus 1.902; empty probability 7.74%
  versus 7.32% observed. No eligible <2-endpoint cases exist, so nothing is inferred
  for quiet conditions.
- By station, forecast MAE is worse at Broadway/Kittie Knox (+1.452 bikes, 2 pairs),
  Lafayette Square at Mass Ave / Main St / Columbia St (+0.371, 4), Harvard St
  (+0.137, 2), Ames/Main (+0.062, 2), and Kendall T (+0.056, 3). Center Plaza shows
  the largest improvement (−3.095), based on **one** pair. All groups remain in the artifact.
- Hour groups have 1–9 pairs; 14:00 has nine and 11:00 eight. No 01:00–06:00 pair
  survives. Per-hour boundary probabilities and errors are shown without making
  stable time-of-day claims from these sparse comparisons.

Possible mechanisms include seasonal/event demand, censored completed trips,
unobserved operator moves and capacity/report changes. Residuals do not identify
causes. Observed capacity changes are excluded; unreported changes remain possible.
The original **468-observation validation is unchanged** and uses a different
eligibility/sample definition; numerical differences are not evidence of regression.
No observed empty/full state is described as a failed transaction, and no hypothetical
rebalancing gain is presented as observed.

## Verification and runtime

The complete frozen analysis took **63.16 seconds**, including source verification,
coverage statistics and model loading. Point-pair selection, prediction and scoring
took **27.68 seconds**. Dashboard comparisons read the saved artifact; changing filters
does not rerun the study or refit a model. Runtime is machine-dependent.

Final regression suite: **376 passed in 63.67 seconds** (345 prior + 31 new).
`pip check` reports no broken requirements. The new tests exercise invalid/latest selection, temporal
precision, nearest-time ties, unsupported gaps, capacity changes, interval assignment,
point versus ever-empty semantics, linked same-station trips, future-stock isolation,
source hashes, paired scoring and repeated dashboard interactions.

The actual dashboard was inspected at `http://127.0.0.1:8529/`: verified source
loading, observed/rejected markers, date selection, the 5-to-10-minute sensitivity
control, prominent admitted/unknown minutes, coverage and exclusion diagnostics,
the explicit eligible-date shortcut, forecast-versus-observation/persistence charts
and demand-group controls. Source preparation took **9.61 seconds** initially and
**3.91 seconds** after a final server restart; subsequent interactions reused the
in-memory archive. The final restart ensured imported UI changes were actually
loaded before inspection. Single-point chart axes and overlapping symbols were
corrected during visual review. The four-station example still shows 6 bike-km for
MILP versus 10 for Greedy. Live Planning/Historical Replay mode transitions are
also covered by the regression suite. Prior numerical modules and saved experiment
artifacts have no differences from the `historical-replay` baseline.
