# Forecasting completed demand and simulating station shortages

The station-and-clock forecast reduced held-out hourly error for both pickups and returns. In the October 24 saved Cambridge scenario, 1,000 replays yielded an average **3.690 unmet pickups** and **0.608 unmet returns** in 60 minutes. Those shortages are conditional on historical completed-trip patterns recurring against the archived starting inventory.

## Forecast and holdout

For a requested issue time and horizon, find every complete historical window starting at the same Cambridge wall-clock time and matching the sequence of local hours and weekdays/weekends. Keep each **entire network window** together. Count historical pickup and return endpoints separately at each station. The forecast is their arithmetic mean across equally weighted windows, including days with zero events. For example, a 13:53:54 start uses trips at the corresponding offsets within each historical window. Longer horizons retain chronology through hour and day boundaries. UTC measures elapsed time, including during a daylight-saving change. A request with no matching window raises an error.

| Period | Station-hours scored | Station-average pickup MAE | Station-clock pickup MAE | Station-average return MAE | Station-clock return MAE |
|---|---:|---:|---:|---:|---:|
| Validation, September 10–13 | 1,728 | 3.533 | 2.231 | 3.429 | 2.170 |
| Test, September 14–27 | 6,048 | 3.638 | 2.157 | 3.567 | 2.097 |

All dates are 2026 Cambridge local dates. MAE is the mean absolute error in **completed trips per station-hour**, with equal weight for each station-hour and separate outcomes. The reference uses total historical endpoints divided by training hours at each station. Both methods fit only August 3–31 trips in the published August file. September scoring starts after its September 9 release. The validation and test runs use the same frozen fit. The clock grouping was fixed from the preceding exploratory study, which already examined this September test period. These scores measure chronological generalization for the fitted rates. A new period is still needed for an independent assessment of the modeling choice.

Each training record must have completed before the exclusive training cutoff. This censors pickups still in transit at that cutoff. The caller supplies the actual availability date of the source release, and the model rejects forecast issues before it. The October demonstration refits using August 3–September 27, after both trip files were available. It uses the vetted pilot ID crosswalk. The forecast needs no observations from the forecast hour.

## Linked demand and inventory accounting

Each historical trip represents one potential request with its original endpoints and travel time. A path is an entire historical window. Sampling these windows with replacement preserves within-window bursts, OD correlations, travel durations and trips crossing the study boundary. A missing opposite endpoint is handled as unmodeled. The forecast of returns includes all potential return endpoints. The number of actual simulated return attempts can be lower when the modeled origin had no bike.

* The starting counts come from a validated `Scenario`. Capacity stays fixed during a path. Any free usable dock at an eligible physical station accepts the modeled fleet. Other stations and their dock constraints are outside the simulation.
* Process requests on the half-open interval `[issue, issue + horizon)` in millisecond order. At ties, pickups precede returns. Within each event type, the path's order breaks ties. Generated paths have stable ride-ID order. A qualifying event at the start counts. An event at the end belongs to the next window.
* A served internal pickup puts one bike in transit. Only that bike can attempt the linked return. An empty origin records one unmet pickup. Its within-window return is canceled and contributes zero return attempts and zero unmet returns. A successful trip with a full destination records one unmet return and leaves a bike undocked. The simulator ends that rider's attempt there.
* An outside-origin return presents a bike at the station, subject to its dock limit. A successful outside-bound pickup removes a bike from the modeled system. Already-departed internal trips enter the ledger in transit. Their number and destinations come from the sampled historical path, since GBFS reports docked inventory only. This assumes pre-issue departures already succeeded and is a source of uncertainty.
* Every replication checks **initial docked + internal bikes already traveling + inbound bikes presented = final docked + served outbound pickups + internal bikes still traveling + undocked bikes**. Docked stock can therefore rise or fall across the 18 stations. Each row separately reconciles accepted pickups and returns with final inventory.

**Hand example.** A and B each have one dock. A starts empty and B starts full. Times below are milliseconds in a 30-millisecond test path. The same rules apply at real trip times.

| Time | Request | A stock | B stock | Result |
|---:|---|---:|---:|---|
| 0 | Pickup A → B | 0 | 1 | Unmet pickup at A |
| 5 | Inbound return at A | 1 | 1 | Docked |
| 8 | Scheduled return of the first trip | 1 | 1 | Canceled because that pickup failed |
| 10 | Second pickup A → B | 0 | 1 | One bike in transit |
| 20 | Its return at B | 0 | 1 | Unmet return at B, one bike undocked |
| 25 | Pickup B → outside | 0 | 0 | One bike exits |

This path ends with one unmet pickup and one unmet return. An initially full or empty station also counts as reaching that state on a **zero-request** path, while both unmet counts remain zero. This separates state exposure from rider failures.

## Cambridge scenario and uncertainty

The [saved recipe](demand_scenario.json) pairs the October 24 GBFS snapshot with its actual feed timestamp, **17:53:54 UTC**. The baseline makes no initial moves. Sixteen historical weekend windows matched its clock and horizon. Their mean potential demand was **80.0625 pickups and 80.2500 returns**. The demonstration samples 1,000 paths with PCG64 seed 1125. Its [full results](demand_results.json) include all five requested station metrics, the flow ledger, and exact means computed by enumerating all 16 windows.

| Network outcome | Sample mean | Simulated 5th–95th percentiles | Monte Carlo SE of mean |
|---|---:|---:|---:|
| Unmet pickups | 3.690 | 0–14 | 0.129 |
| Unmet returns | 0.608 | 0–5 | 0.042 |
| Remaining docked bikes | 137.998 | 91–174 | 0.603 |

Enumerating all 16 equally weighted paths gives exact empirical means of **3.875 unmet pickups**, **0.5625 unmet returns**, and **137.5 remaining bikes**. The Monte Carlo sample above approximates that finite distribution. The demand-aware optimizer can enumerate these paths directly to eliminate sampling variation from its objective.

MIT Pacific St at Purrington St had the largest expected pickup shortage (1.477), with a 74.6% probability of being empty at some point. Mass Ave/Lafayette Square had the largest expected return shortage (0.534), with a 26.6% probability of being full. State probabilities include the starting inventory and all event transitions. They are different from the probability that a randomly arriving rider encounters the state. Network percentiles use joint network totals for each run. The percentile range describes variation across sampled paths. Monte Carlo SE describes sampling error conditional on the finite path library. Repeated draws do not add historical days or measure model uncertainty.

## Limited check against observed states

At 08:00 and 17:00 on each test day, the study considered 504 station-hours. **226** had a prior qualifying CityBikes observation collected before issue with source age at most 15 minutes, a later qualifying same-hour source timestamp, and equal positive usable capacity at both observations. The starting state is assumed to persist from that recent report to issue. The follow-up is the last qualifying report in the hour. For each eligible pair, replay every historical window **through that particular provider timestamp**, and compare the probability of ending empty/full with the reported point state. Treat other stations as external for this diagnostic because a simultaneous complete cohort snapshot generally cannot be established. A same-station loop still requires its own successful pickup.

| State at follow-up | Observed share | Mean predicted probability | Simulation Brier score | Persist starting state Brier |
|---|---:|---:|---:|---:|
| Empty | 23.45% | 13.75% | 0.1573 | 0.2478 |
| Full | 12.83% | 6.38% | 0.1028 | 0.1327 |

Lower Brier scores are better. The simulation improved on persistence on these selected observations but **underpredicted both extremes**. The comparison concerns ending state at observed times. The pilot's archive records changes irregularly, and its coverage favors active periods. Capacity can also change between reports. The comparison cannot establish the frequency or duration of stockouts across all hours, validate the full-network counterfactual, or measure failed rider attempts. [Source data and licensing](sources.md)

## Forecast and simulation interfaces

1. Construct `HistoricalDemand(trips, station_ids, train_start=..., train_end=..., available_at=...)` using released, linked trip records. Required columns are unique `ride_id`, aware `started_at`/`ended_at`, and `origin`/`destination` with frozen station IDs or missing external endpoints. Call `forecast(issue, horizon_minutes=60)`. The resulting `Forecast.expected` has station-indexed pickup/return means. `historical_starts` identifies the source windows, and `paths` retains their joint event sequences.
2. Use the validated `Scenario` for the snapshot at issue. For a feasible pre-horizon transfer plan, use its independently checked final inventories as the new `Station.initial_bikes` values in a new scenario. Preserve the same station IDs and usable capacities. All planned moves must already be complete at issue for this interpretation.
3. Call `simulate(candidate_scenario, forecast.paths)` to enumerate the equal-weight empirical distribution. For a larger library use `draws = forecast.sample(repetitions, seed)` once and reuse the same draws for each candidate. `replay(candidate_scenario, path)` exposes station-level requested, failed and final counts plus the boundary ledger for a single realization.
4. Consume `risk.network.loc["unmet_pickups", "mean"]` and `risk.network.loc["unmet_returns", "mean"]` separately. A later objective can give the two losses explicit weights. `risk.station` provides each station's expected unmet counts, probabilities `p_ever_empty` and `p_ever_full`, and expected `remaining` bikes. `risk.runs` enables paired comparisons. The station means alone discard the OD and temporal dependence needed to evaluate candidate allocations.

## Reproduce and interpret

Run from the repository root in the existing locked environment. The first two commands prepare the earlier pilot inputs if absent. Cached files are reused and the trip-file hashes are verified. The study writes `analysis/demand_results.json` and a richer station-level CSV under ignored `analysis/local/`. The scripts add no runtime dependencies.

Forecast and simulation tests cover canceled returns, full docks, internal trips in transit, boundary flows, zero requests, simultaneous events, half-open intervals, fractional-hour starts, day transitions, daylight-saving folds, seeded samples, chronological scoring and selection of eligible observations.

```powershell
.\.venv\Scripts\python.exe analysis/fetch.py
.\.venv\Scripts\python.exe analysis/pilot.py
.\.venv\Scripts\python.exe analysis/demand_study.py
.\.venv\Scripts\python.exe -m pytest -q
```

Completed trips are a censored proxy for requests. Block replay cannot generate bursts, closures, disruptions or diversions absent from its historical support. Bikes and docks are pooled, with no operator movements during the horizon. Eight weeks cover limited seasons and campus schedules. The next empirical check should use a fresh chronological period, regular availability samples and separate pickup/return calibration by station. Evidence about abandoned trips or actual service improvement would require additional outcome data.

The training interval must have complete source coverage for its selected stations. The API interprets an absent trip as zero completed demand, so callers must establish source completeness before fitting. A saved recipe, immutable input hashes and the locked environment together reproduce this study's forecast and demand paths.
