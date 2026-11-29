# Live Rebalancing Planning

Plan hypothetical transfers from validated current inventories and historical demand paths.

## Dashboard workflow

1. Select **Live Planning** in the Scenario sidebar.
2. Click **Refresh live inventories**. All 18 Cambridge stations must pass the existing GBFS ID, service, completeness, timestamp and physical checks. Inspect observed bikes/docks, usable and nominal capacity, station timestamps, feed/directory times and the observation map.
3. Set the maximum **number of bikes transferred**, including zero, and click **Generate live plans**. The forecast issue is the current time after model preparation, not the archive time or a user-selected past date.
4. Compare four strategies; select one to inspect the interactive transfer map, actual bikes moved, bike-km, imbalance, forecast endpoints, simulated shortages and post-transfer stock. Solver/search diagnostics explain certificates and early stops.
5. Refresh and generate again when a new decision is needed. Changing the budget or refreshing discards the previous result. Radio/tab changes preserve the existing calculation; they do not fetch or solve again.

The feed is fetched only on request. Freshness is checked on every interaction and immediately before and after computation. The page does not automatically poll or dispatch transfers. Each result carries an issue time and horizon. A completed plan is a fixed hypothetical recommendation as of that issue, not a continuously updated instruction.

## Data acceptance and fallback

The existing loader performs a keyed, one-to-one join of the fixed cohort across both GBFS feeds. Every selected station must be installed, renting and returning, with nonnegative integer counts, supported classic dock configuration, valid coordinates and positive usable capacity. Available bikes plus docks cannot exceed nominal capacity when supplied. Unknown feed stations outside the cohort are ignored; missing or duplicate selected IDs reject the entire pair.

Status feed and station observations must be at most 900 seconds old, with at most 60 seconds of future clock skew. Station-directory metadata is checked for future timestamps but is not rejected merely because it has not changed recently. Nominal and usable capacity are distinct; optional absent nominal capacity is displayed as unavailable.

Failure returns the loader's hash-verified complete October archive with its **actual historical timestamp and failure reason**. Live Planning displays **ARCHIVED FALLBACK — NOT LIVE**, disables Generate and offers Refresh. No partial network or historical inventory is optimized as though current. The existing offline modes remain usable.

The orchestration layer separately rechecks cohort identity, freshness, counts, usable/nominal capacity and scenario feasibility before forecasting. It rejects results if observations expire during computation. Every returned plan is independently revalidated before scoring and display.

## Reused forecast and leakage boundary

The existing validated `HistoricalDemand` is reused without changing its estimator. Training remains completed August 3–31, 2026 rides; model availability is September 10. October validation is not used for fitting or live parameter tuning.

The exact public source and SHA-256 match `analysis/inputs.json`. On first use, `live_demand.py` reuses a verified analysis archive or automatically downloads the 22,461,227-byte archive to ignored `.bikebalance/`. Downloads are atomic and hash mismatches fail closed. No individual trip records are committed or bundled. The archive is streamed without extracting files. A process-level Streamlit cache retains the fitted, read-only-in-use model; failed loads are retryable.

The forecast matches Cambridge wall-clock offsets and weekday/weekend patterns across all 60 real minutes. The existing method already supports fractional-hour issues and midnight crossings. No extension or new algorithm was needed. Tests check Thursday night, Friday-to-Saturday and Sunday-to-Monday windows. A DST transition absent from August training explicitly fails with no complete matching historical window, instead of substituting a different hour. All matching source windows are complete and precede model availability and issue.

Pickups and potential returns are separate expected counts. The full linked network paths preserve OD relationships, boundary flows and historical in-transit bikes. Failed internal pickups cancel downstream returns. In-transit bikes are simulated historical conditions, not additional observed GBFS inventory.

## Optimization and interpretation

All four methods share one accepted inventory, capacity vector, budget, forecast issue and 60-minute path collection.

| Strategy | Objective and status |
|---|---|
| No Action | No transfers; validated reference |
| Greedy | Nearest eligible surplus-to-deficit transfers toward floor-half capacity |
| Inventory MILP | Existing lexicographic maximum balance improvement then minimum bike-distance; actual stage statuses/certificates retained |
| Demand-aware | Existing one-bike local inventory search minimizing pickup + return failures, then distance; may move beyond half-capacity target restrictions |

Each uses exactly the same equally weighted forecast paths for comparison. Demand-aware search also uses these paths for optimization, so the displayed losses are **in-model simulated estimates**, not held-out predictive validation, observed unmet demand or causal improvements. The saved demand experiment and October reports retain their separate evaluation data.

Every plan preserves integer quantities, available donor stock, receiver docks, direct donor/receiver roles, total bikes and the transfer budget. Linked-trip conservation remains in the unchanged simulator. Displayed imbalance is computed against original floor-half targets, not service routing targets.

Inventory MILP stages have two-second limits. Live service search has a **12-second soft wall limit**, plus the existing 30-iteration/10,000-inventory bounds and two-second routing stages. The timer is checked between evaluations and routing calls after assessing No Action; an active simulation or solver call can overrun it. The best fully validated incumbent is returned with the actual stop reason. A completed neighborhood certifies only a local optimum. Zero budget admits a global certificate for the unique stock. Baseline analysis calls omit the new optional time limit and retain their original behavior.

Planning and independent scoring seconds are reported per method. Total computation also includes forecast creation and validation, excluding first-use model preparation and network retrieval. A MILP backend failure is shown as no validated plan, not relabeled No Action; other strategies remain available when safe.

## Remaining limits

- Historical summer completed-trip patterns do not adjust for winter, Thanksgiving/other holidays, weather, events or current trends. Failed demand is unobserved and completed trips are censored.
- Transfers are instantaneous before demand; stock is assumed to persist from observation to issue. No vehicle routing, execution time, labor, diversion or ongoing operator moves.
- Available bike types are pooled; disabled equipment is excluded. Bike-km is a straight-line movement-cost proxy.
- Local search may stop early or reach only a local optimum. Runtime depends on path volume, hardware and solver behavior.
- A complete 18-station live cohort and the pinned historical source must remain accessible; no silent partial or historical substitute.
