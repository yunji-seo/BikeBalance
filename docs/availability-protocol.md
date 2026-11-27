# Observed availability and model validation protocol

Frozen before outcome analysis on the `observed-availability-validation` branch.
This protocol supplements, and does not replace, the Historical Replay protocol or
the original 468-pair October validation. No optimization algorithms change.

## Population and point observations

Use all 18 frozen Cambridge stations, October 1–28, 2026, local time (half-open
October 1 00:00 through October 29 00:00). Verify the existing source SHA-256.
Retain all rows for audit; reuse `historical.normalize` without relaxing identity,
service, coordinate, nonnegative integer, physical or timestamp checks. Usable
capacity means reported available bikes plus available docks, not installed docks.
Require positive usable capacity no greater than reported nominal slots. Source
time must precede collection by 0–900 seconds. Conflicting collection timestamps
are invalid. An invalid latest row must never be replaced by an older valid row.

Individual observations need no network synchronization or preceding capacity
stability: a directly reported point state is a different estimand from a network
planning state. Empty = zero available bikes; full = zero available docks.
Record-weighted fractions and rankings describe these selected change records,
not random-time availability, rider failures or causal rebalancing benefits.
Report counts, local hours with at least one valid row (out of 672 per station),
days, gaps, rejection reasons and capacity changes. Hour/day-type patterns retain
their record denominators. Date-cluster bootstrap intervals (2,000 replicates,
seed 20261127) describe variation between observed dates, not missing-data bias.

## Conditional duration estimates

Admit only consecutive original rows within the period, both valid, strictly
advancing provider times, equal usable AND nominal capacity, and collector gap
0 < gap <= 5 minutes. Sensitivities use 2 and 10 minutes with identical other rules.
Do not bridge invalid rows, extrapolate at period edges, or fill rejected gaps.
Estimate empty/full minutes by holding the left observation over each admitted
interval. Also report right-end assignment as transition-timing sensitivity; these
are assumptions, not bounds or confirmed durations. Report admitted and unknown
minutes against the full station-period denominator and conditional availability
only over admitted intervals. No whole-period duration extrapolation is allowed.

## Forecast point-state validation

Prespecify every hourly issue in the period for every station (12,096 candidates).
Choose latest collection <= issue, requiring valid row and both clocks <= issue
and ages <= 15 minutes. Select the nearest collection to issue + 30 minutes from
the closed 25–35 minute window, ties earlier, using timestamps alone before
checking validity or stock. Do not replace a rejected nearest observation.
Follow-up must remain within the study period, have valid clocks and provider
time > issue. Require every archived row from initialization through follow-up
valid, constant usable and nominal capacity, nondecreasing provider time, and
consecutive collection gaps <= 15 minutes. Exclusions are retained in a funnel.
These retrospective quality filters condition evaluation; they are never inputs
to the forecast. Unreported changes between records remain unknowable.

Use the unchanged August 3–31 matching-clock/day-type model, available September
10, to generate 60-minute paths at issue. Project paths onto each station, keeping
same-station trips linked and other endpoints external. Carry the last observed
inventory to issue explicitly; no later inventory enters prediction. Replay to
the follow-up collection time, including events at that millisecond. Repeat at
provider time for clock sensitivity. Score FINAL stock, not ever-empty/full.

Report forecast mean inventory MAE, RMSE and signed bias; empty/full probability
Brier scores and mean probabilities versus observed proportions. Persistence
predicts initial stock and initial boundary states. Summarize by station, local
issue hour, weekday/weekend and forecast hourly endpoint volume (<2, 2–<6, >=6).
Report date-cluster intervals for paired forecast-minus-persistence errors and
boundary underprediction. Path 5th/95th percentiles describe the historical-path
spread, not calibrated confidence intervals. Include all eligible pairs, favorable
and unfavorable. No threshold selection or model fitting uses October outcomes.

## Source interpretation and limits

The [collector implementation](https://github.com/citybikes/analytics/blob/master/collect.py)
deduplicates on bike/dock count pairs, so absent records do not establish feed
uptime or unchanged state. The [GBFS adapter](https://github.com/eskerda/pybikes/blob/master/pybikes/gbfs.py)
maps available counts, nominal capacity and last-reported time into archive fields.
Current source is explanatory evidence, not proof of the deployed October version.
The [GBFS reference](https://gbfs.org/documentation/reference/) distinguishes
available from disabled equipment; below-nominal usable capacity can be legitimate.
Above-nominal counts and frequent changes cannot be attributed to maintenance or
corrected by subtracting e-bikes without historical feed/version evidence. Audit
the e-bike relationship descriptively, preserve raw values and reject infeasible
rows. Repeated provider timestamps with different counts create clock ambiguity.

Forecasts omit operator transfers, weather, events and current latent demand.
Completed trips censor failed rental attempts; external stations have no modeled
stock constraints. Capacity changes are excluded where observed, not proven absent.
Residuals cannot uniquely identify operator movements or demand censoring. This
validates selected point-state predictions, not observed losses or rebalancing gains.
