# Cambridge station demand and availability

For the completed application and independent verification, start with the [final audit](../docs/final-audit.md). The pilot below is historical context. Current Historical Replay outputs are [replay_audit_results.json](replay_audit_results.json) and the packaged `replay_audit_summary.json`; `replay_results.json` preserves the superseded seven-date analysis. Running `replay_study.py` writes the corrected outputs and current coverage without overwriting that original evidence.

**Use station-specific hour and weekday/weekend patterns as the first forecasting benchmark. Keep network-wide trip endpoints.** Across eight weeks, 85.6% of the 155,648 published rides touching the cohort by ID had one known endpoint outside it. Morning returns and evening pickups dominate on weekdays. A recent inventory report helped predict completed trips, and historical availability provides direct evidence of empty and full reports at all 18 stations. The archive leaves substantial gaps between observations.

## Study and findings

The unit of analysis is one of the 18 frozen Cambridge stations in one hour. August 3 through September 27, 2026 provides eight complete Monday–Sunday weeks, a summer-to-fall transition, and overlapping trips, weather and availability. The two input months extend beyond the analysis window to capture rides crossing its boundaries. This is a late-summer pilot from one year.

![Average hourly departures and arrivals on weekdays and weekends](hourly.png)

* On weekdays at 08:00, the average station received **12.31 returns** and supplied **5.12 pickups**. At 17:00 it supplied **13.44 pickups** and received **7.58 returns**. Weekend demand had a broader afternoon peak. These are averages across the full grid, including zero recorded counts.
* Stations differ even at the same hour. During weekday hours beginning 07:00–09:00, Ames St at Main St had **3,332 more returns than pickups** over the sample. MIT Pacific St at Purrington St had **513 more pickups than returns**. These totals identify locations and times worth studying. Operator transfers, closures and capacity changes prevent translating trip net flow directly into inventories.
* The cohort recorded **89,579 pickups and 88,369 returns**, a net outflow of 1,210 completed trip endpoints. For rides grouped by departure time there were **22,298 internal**, **67,185 outbound**, **66,046 inbound**, and **119 with an unidentified opposite endpoint**. Internal rides contribute an event at both study stations. A trip that crosses a time boundary contributes each event only to its own hour. The busiest directed pair was MIT at Mass Ave / Amherst St → Beacon St at Massachusetts Ave, with 1,140 rides. Even MIT Vassar St is outside the frozen 18.

![Six most frequent directed OD pairs, including external connections](od.png)

## Predicting completed pickups and returns

The test period is September 14–27, **6,048 station-hours**. Each prediction covers the hour beginning at the decision time. Two small ridge regressions fit pickups and returns separately with a fixed penalty of 12 and nonnegative predictions. Station and clock effects include a station × local hour × weekend interaction. Each added feature group below uses the same base, training-only encoding, missingness indicators and test rows. MAE has units of completed trips per station-hour. [Comparison code](compare.py); `analysis/compare.py` writes full-precision scores to `analysis/scores.json`.

| Predictors | Pickup MAE, 6-week fit | Return MAE, 6-week fit | Pickup MAE, August labels only | Return MAE, August labels only |
|---|---:|---:|---:|---:|
| Station only | 3.656 | 3.578 | 3.642 | 3.571 |
| Station and clock | 2.186 | 2.140 | 2.298 | 2.260 |
| Add prior weather | 2.183 | 2.108 | 2.197 | 2.147 |
| Add MIT date flags | 2.405 | 2.360 | 2.298 | 2.260 |
| Add recent observed availability | **2.118** | 2.101 | 2.224 | 2.215 |
| Add weather and availability | 2.158 | **2.082** | **2.174** | **2.122** |
| Add weather, availability and MIT flags | 2.333 | 2.240 | 2.174 | 2.122 |

The six-week retrospective fit uses August 3–September 13 labels. The **August-only fit** more closely represents the trip labels published by test start. It uses 12,528 training rows and omits early September from training, since the operator published the September file in October. Both comparisons replay prior weather and inventory reports, assuming they could have been captured when observed. Actual delivery delays should be logged prospectively. The static crosswalk was checked retrospectively.

Station and clock supply the largest gain for both outcomes. Recent availability supplied the lowest pickup error in the six-week fit. Weather and availability together supplied the lowest return error and the best August-only result for both outcomes. Only 3,102 test rows had a qualifying prior inventory report, so the comparison includes a realistic missing-feature case. An archive change shortly before the hour can itself signal activity. Its value may change under regular polling. Calendar flags have little independent support here: the training data contain one fall transition, and the August-only fit has none. Reassess those flags across years. Differences of a few hundredths in one holdout are insufficient for a stable ranking.

The labels describe **completed trips**. When a station is empty, a prospective rider might walk elsewhere or abandon the trip. A full station can divert a return. Neither the original destination nor the number of unsuccessful attempts is recorded. Weather associations and retrospective prediction accuracy do not establish a benefit from moving bikes.

## What historical availability validates

The new [Observed Availability study](../docs/observed-availability.md) extends point-state checking across a prespecified hourly calendar for all 18 stations. Its stricter frozen rules retain 58 comparisons and 93,779 valid change records; these are a distinct sample, not a replacement for the original validation below. Conditional duration estimates cover only 6.71% of station-time at the primary five-minute threshold. Run `python analysis/availability_study.py` to reproduce the separate packaged `availability_results.json`; original outputs are untouched.

Of 194,765 cohort change records in the window, 193,875 passed the native-ID, physical-station, service, nonnegative-count and time checks. A report qualified if both renting and returning were enabled and its provider timestamp was between zero and 15 minutes old at collection. The archive lacks a distinct installation flag. The pilot can validate **reported inventory conditions conditional on these checks**.

| Measure | Observed result |
|---|---:|
| Station-hours with at least one qualifying inventory change | 18,228 / 24,192 (75.3%) |
| Station-hours with at least one observed zero-bike report | 4,657 |
| Station-hours with at least one observed zero-free-dock report | 2,481 |
| Station-hours with no qualifying change | 5,964 |

For example, at Kendall T the provider reported **0 bikes and 23 free docks** at 00:27:09 UTC on August 4. A later report at 14:41:32 UTC showed **23 bikes and 0 free docks**. These provide empirical positive labels. An hour with several changes may contain both conditions. An hour with observations and no recorded zero can still contain an unseen zero.

Coverage varied from **34.2%** of hours at Center Plaza to **88.5%** at MIT at Mass Ave / Amherst St. Repeated changes oversample active periods. The 4,657 and 2,481 counts identify hours with evidence. They cannot yield duration, fraction of clock time unavailable, or lost trips. For an initial validation, compare risk scores with future observed empty/full states on a held-out period, report observation coverage by station and hour, and label results conditional on sampling. Reserve duration, prevalence and calibration claims for regular, fresh follow-up samples with explicit missingness. Inventory trajectories or stockout rates produced by replaying different transfers are **simulated counterfactuals**.

## Integrated data and quality checks

| Grain and fields | Semantics |
|---|---|
| `station_hour.parquet` key | One opaque `station_id` × timezone-aware `hour_utc`. Each of the 18 stations has 1,344 rows. Local weekday and hour are derived in America/New_York. |
| `departures`, `arrivals`, `net_arrivals` | Counts at actual start/end time. Net equals arrivals less departures. Zero means zero completed events assigned by endpoint code in the source. Operating status remains a separate observation. |
| `name`, `short_name`, `directory_lat/lon`, `municipality`, `station_type` | Frozen station attributes and dated code bridge. A recent directory is unsuitable as a historical station opening or closure record. |
| `last_bikes`, `last_free`, `last_usable_capacity`, `seen`, `source_time` | Latest qualifying record collected **within** that hour. Usable capacity is bikes plus free docks at that record. Keep both timestamps. These within-hour fields are for description and outcomes. The prediction uses only a previous-hour observation whose **source age at issue** is ≤15 minutes. |
| `status_changes`, `observed_empty`, `observed_full` | Number of qualifying changes, any reported zero bikes, any reported zero docks. Zero changes leaves both flags and all inventory values unknown. No interpolation or carry-forward across missing hours. |
| `weather_time`, `tmpf`, `sknt`, `precip_in`, `precip_trace` | Logan report available by valid-time proxy before that hour. Temperature °F, wind knots and recent precipitation inches. Missing stays missing, trace is recorded separately. |
| `hour`, `weekday`, `fall_classes_started`, `labor_day`, `registration_day` | Local hour 0–23, weekday Monday=0, phase from September 9 and two day flags. This window has no daylight-saving transition. Reject or explicitly resolve ambiguous and nonexistent wall times when extending trip ingestion. |
| `od.parquet` | Directed start/end codes and names, boundary category and ride count by **departure-window membership**. Includes same-station rides and an unknown-endpoint category. OD edges describe rider travel. They are independent of the optimizer's eligible transfer pairs. |

The code scanned **1,137,868 regional rows**. Full input months contained 782 missing start IDs and 2,552 missing end IDs. Eight returns had a cohort name and missing ID, seven inside the analysis dates. Their coordinates were rounded to the same two-decimal location as several stations. They remain unassigned at that endpoint. All matched endpoint names agreed with the crosswalk. There were no conflicting or duplicate cohort ride IDs or excluded invalid cohort times. On September 14 the Cambridge city extract independently reproduced all 18 station departure totals, **2,054 departures, absolute discrepancy zero**. This tests ingestion of a shared source.

The archive excluded 890 records, including 853 with invalid freshness and 41 with disabled or unknown service flags, with overlap. One duplicate airport timestamp had complementary missing fields and compatible reported values. Weather matched 24,156 station-hours. The pipeline checks input hashes, uniqueness, grid completeness, endpoint count reconciliation, nonnegative inventories, timestamp direction and missing-status semantics. `analysis/pilot.py` writes machine-readable counts to `analysis/quality.json`. [Source and compatibility inventory](sources.md)

## Collecting future availability

1. Confirm the designated GBFS discovery URL, current terms, published rate guidance and permission for sustained archival use. A manageable pilot is one retrieval of the **system-wide** status feed every five minutes for four weeks, roughly 288 status requests per day. Use the longer of that interval, the feed TTL, cache directives and any provider limit. Check feed metadata and license changes. Reuse cached station information and refresh it on a slower schedule consistent with its TTL, or when unknown station IDs appear. [Operator interface](https://bluebikes.com/system-data) · [Operator terms](https://bluebikes.com/data-license-agreement)
2. Use a single poller with bounded timeouts, conditional requests when supported, backoff with jitter, and `Retry-After` for throttling. Record scheduled/fetched UTC times, HTTP outcome including 304, feed update time, per-station report time, flags, counts, directory version and content hash. Store one compressed copy per changed payload and an attempt ledger. Repeated bodies do not establish fresh telemetry. Capture failures and partial feeds as such. The app's demonstration fallback has no role in research observations.
3. Validate every selected station with the existing physical/operational and 15-minute freshness conventions. Retain reasons for rejected records and gaps. Recheck joins when the operator changes IDs or schemas. Keep raw files local and provide attributed aggregate analyses subject to reuse terms. No ongoing collection job was started. [Source terms and attribution](sources.md)

## Further data work

1. **Extend the trip and station-history panel first.** Obtain a full year where available. Build a dated station-code and service-history table, version the calendar and use adjacent monthly partitions at analysis boundaries. Measure coverage by month, station and local hour, including daylight-saving days. Keep external OD and issue separate pickup and return benchmarks.
2. **Validate availability and forecast inputs.** Run the four-week collection pilot alongside the existing archive. Compare matched readings and count scheduled, fresh, stale, disabled and missing samples. Replay multiple chronological test windows using only trip releases available at each cutoff. Test recent availability and weather separately for each outcome. For day-ahead work use archived weather forecasts with issue times. Use time-block uncertainty intervals. Test lagged historical trip profiles at their actual publication lag.
3. **Add context selectively.** Test term, break and exam features after collecting repeated academic periods. Test dated facility exposure and the Broadway counter for incremental value across stations or unusual days. Counter totals, monthly trip releases and retroactively corrected observations each have different publication delays.
4. **Set an evidence threshold before extending the decision model.** Require stable improvement over station × clock on multiple periods, report errors in peak hours, and quantify observed empty/full coverage separately. Operator transfer logs, maintenance/closure histories and failed-attempt data would address different gaps. If available, use them to distinguish changes in stock from rider demand. Any subsequent comparison of hypothetical policies should label its outcomes as simulated until prospectively validated.

## Reproduce

From the BikeBalance repository root, use its CPython 3.12 environment and locked dependencies. The first command needs network access and approximately 175 MiB for the six inputs. The remaining computation runs offline. A changed source hash stops the build for review. The final plotting command requires Matplotlib 3.9.2, an analysis-only dependency. It may run in a separate Python environment with pandas, parquet support and Matplotlib.

```powershell
.\.venv\Scripts\python.exe analysis/fetch.py
.\.venv\Scripts\python.exe analysis/pilot.py
.\.venv\Scripts\python.exe analysis/compare.py
.\.venv\Scripts\python.exe -m pip install matplotlib==3.9.2
.\.venv\Scripts\python.exe analysis/figures.py
.\.venv\Scripts\python.exe -m pytest -q
```

Local outputs are `analysis/local/station_hour.parquet` and `analysis/local/od.parquet`. Source downloads and joined records are excluded from version control. The figures and input fingerprints accompany this report. Quality counts and full-precision exploratory scores are regenerated locally; the tables above retain the reported findings.
