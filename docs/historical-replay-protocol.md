# Historical Replay protocol — frozen before strategy evaluation

**Audit clarification, November 28, 2026:** the unchanged rule "no observed capacity change during the preceding 15 minutes" must date a detected change at the newly collected record, not at its predecessor. Correcting that implementation removes October 8, 14 and 19 from the original seven-date sample. The rule and candidate grid were not relaxed or selected using losses. Because this correction occurred after outcomes were known, the corrected analysis is a transparent reanalysis, not a new preregistered independent test. Original results remain intact; [current and superseded findings](historical-replay.md) are distinguished explicitly.

Stable starting point: Live Planning `6bdcdd6`, published on `live-rebalancing-planning`. Historical work uses `historical-replay`. Existing October results will not be overwritten.

## Eligibility established before outcome analysis

Use the pinned October CityBikes change-log archive and the existing fixed 18-station cohort. Audit all records, including invalid ones. At an issue time, select the most recently collected record at or before issue for each station; never filter out invalid rows before selecting, never backfill past an invalid latest row, never interpolate, and never substitute another station/date.

Require all 18 records, unique and consistent IDs, valid historical coordinates, integer nonnegative bikes/docks, positive usable capacity no larger than reported nominal slots, renting/returning flags equal to 1 and virtual false. Collector and provider timestamps must both be at or before issue, provider no later than collection, and both at most 15 minutes old. Require both network timestamp spreads to be at most 10 minutes. Reject ambiguous conflicting records at a common collector timestamp. Require no observed usable/nominal capacity changes during the preceding 15 minutes. These are bounded-age last observations, not proof of an exact simultaneous inventory.

Measure missing/stale counts, collector/provider lag and skew, rejection reasons, station coverage, repeated provider stamps with changed stock and capacity changes. Lack of an archive row is unknown, not evidence of unchanged stock. Later availability observations may inform descriptive capacity diagnostics but never initial stock or eligibility.

## Candidate calendar and analysis

October 1–28, 2026, Cambridge local time. First report eligibility at all 84 clocks used in the old fixed-stock study (08:00, 13:53:54, 17:00). Independently offer a restricted candidate calendar of every 15 minutes from 06:00 through 21:45 on all 28 days (1,792 candidate times). If this yields no full-network scenarios, report that fact and consider a separately disclosed restriction based only on coverage, before evaluating any policy. Do not relax freshness or fabricate inventories.

For experimental comparisons use at most one eligible candidate per date: the one nearest 13:53:54 (ties choose earlier). Include every date with an eligible candidate and both budgets 12 and 20. This avoids selecting favorable outcomes and limits overlapping horizons. The dashboard can offer all eligible candidates. Report all strategies and unfavorable cases, per-date losses, runtime and actual solver/search stop status.

## Forecast and evaluation separation

Freeze the validated August 3–31 completed-trip model, available September 10. Fit and optimize only on pre-issue information. Extract one actual, subsequently observed October linked trip path for the exact issue-to-issue+60-minute horizon, retaining trips in flight and external endpoints. Future trips are evaluation-only. All four policies use that same path and actual initial inventory.

Use the existing simulator and independent plan validators. Failed linked pickups cancel downstream returns. Score both unmet pickups and returns, original half-capacity imbalance, bikes moved and bike-km. Use the same 12-second soft search limit as Live Planning, and disclose incomplete search. For an apples-to-apples fixed-stock control, rerun the same issue/forecast/evaluation path/budget/search limits on the preserved October 24 inventory; do not replace or claim exact reproduction of the earlier unlimited-search study.

Aggregate paired service-minus-inventory losses by date, retain all negative cases and report date-cluster uncertainty when there are enough dates. These are descriptive simulated counterfactual shortages from completed historical trips, not observed rider failures or causal effects. Subsequent observed trips were produced under actual operations, not under the recommended transfers. Time-changing capacity, unobserved failures, operator interventions and unsynchronized measurements limit interpretation.

## Coverage-driven restricted alternative, before policy evaluation

The full October audit yields **zero eligible full-network times** on both calendars under the frozen rules. No strategy outcomes have been evaluated. The 15-minute calendar includes 1,792 times; 1,765 have a stale/future latest station observation and 1,755 have a pre-issue capacity change (overlapping reasons; exact audit output is authoritative). The archive contains 5,484 records with physically inconsistent or nonpositive usable capacity relative to nominal slots. Therefore full-network reconstruction is not offered.

Select one fixed **four-station subset** by ranking all 18 stations by their individual eligible-time count on the frozen 1,792-time calendar (same freshness/service/physical/capacity rules; ties by station ID). Use the first four, without examining trips, forecasts or strategy losses. Reapply all network synchronization rules to those four and keep all eligible candidate times. Do not optimize the subset jointly for replay results or alter it by date. If fewer than two dates survive, do not claim comparative evidence.

The dashboard must explicitly label this restricted subnetwork and show full-network rejection evidence. Unmodeled stations become external endpoints in trip accounting. Restrict the fixed-stock control to the identical four station IDs and historical horizon. Findings concern this coverage-selected subset only and cannot establish whether the original 18-station October conclusion generalizes. This restriction preserves the original acceptance thresholds rather than filling missing station inventories.
