# Final dashboard polish verification

**Subsequent independent audit (November 28):** this document records the completed polish milestone at `bec769f`. Its seven-time replay sample and October 14 screenshot are superseded by the corrected capacity admission check. October 14 is no longer selectable; its unfavorable result is retained as historical evidence. See the [final audit](final-audit.md) and [corrected four-date results](historical-replay.md). Other screenshots describe captured examples, not current live stock.

Completed November 28, 2026 on `final-dashboard-polish`, continuing checkpoint `93dfcad`. Browser observations were collected November 27–28. This milestone changes presentation and interaction feedback only.

## Before and after

| Finding | Delivered change |
|---|---|
| A flat scenario selector made the different purposes difficult to discover | Grouped Planning, Analysis and About navigation, with a short purpose for each workspace |
| Repeated terminology required technical familiarity | Shared expandable explanation of observations, forecasts, simulations, movement units and solver guarantees |
| Long live inventory table preceded the action controls | Collapsed observation details, preserving one-click access while prioritizing budget and generation |
| A failed retrieval message vanished on a subsequent rerun | Persistent load errors and retry guidance in live, replay and availability workflows; failed reloads discard prior data |
| Changing planning inputs removed results without explaining the next action | Explicit regenerate guidance; prior results remain invalidated |
| Replay decimals and analysis tables were visually dense | Consistent three-decimal comparison formatting; key subgroup metrics first, full metrics and uncertainty expandable |
| Map symbols required inference | Shared symbol key and pan, zoom and hover instructions, alongside existing transfer and inventory tables |
| Inconsistent visual emphasis | Shared typography, spacing, focus treatment, metric styling and subdued colors from the integration checkpoint |

The offline Cambridge benchmark remains the default entry so an independent reviewer can immediately inspect results without network preparation. Live Planning is the first Planning destination. All six original modes remain directly accessible through the selector.

## Actual browser verification

Used the running Streamlit application, not only AppTest. Inspection covered the checkpoint and final UI on localhost ports 8530/8531.

| Workflow | Checks and observed results |
|---|---|
| Live Planning | Real GBFS refresh accepted all 18 stations; observation timestamps and physical/service admission visible. Generated budget 12, inspected transfers and maps, changed budget to zero and confirmed old comparison disappeared, regenerated zero-budget plans. Final UI repeated actual retrieval and generation, and verified the new changed-input message. |
| Historical Replay | Verified archive preparation; generated October 1 and October 14 plans, inspected starting inventories, forecasts, observed trips, maps and transfer details. Date changes removed prior comparison. Final UI tested budget 12 to zero and regeneration. October 14 retains demand-aware loss 1 versus MILP/Greedy 0 at budget 12. |
| Observed Availability | Loaded actual observations, inspected unknown-time coverage and model validation. Ames/Broadway October 1 explicitly reports no eligible comparison; the visible shortcut selects October 11 and restores its chart. Observed follow-up stock 4 versus forecast/persistence 9 remains visible. |
| Demand-aware comparison | Inspected both saved budgets. Budget 12 advantage and budget 20 disadvantage remain visible, with original October and 468-observation evidence. |
| Cambridge network | Inspected archived comparison and map. Changed budget to zero, observed outdated-result feedback, ran all strategies and confirmed zero movement with identical imbalance 79. |
| Four-station example | Inspected comparison and chart: Greedy 10 bike-km versus MILP 6, both zero deviation and two bikes moved. |
| Responsive layout | Desktop 1280×900 and narrow 390×844 checks. Sidebar collapse restores main content access; headings, controls and notices wrap. Wide tables scroll horizontally. Temporary viewport override reset. |

Loading messages were observed during archive/model preparation and optimization. Browser screenshots were visually inspected. Streamlit progressively replaces page content during a rerun; verification waited for completed controls/results rather than treating transitional frames as final output.

## Regression and failure verification

Final full suite: **378 passed in 29.64 seconds**. `python -m pip check`: **No broken requirements found**. No dependency changes were needed.

AppTest/unit tests additionally cover stale/incomplete/unavailable feeds, invalid physical inputs, source checksum failure, zero/binding budgets, solver failure, map rendering, repeated station/date/gap interactions, mode roundtrips and result invalidation. This milestone strengthens tests for persistent live/replay/availability errors and changed-input guidance. Fault conditions use controlled fixtures; they were not artificially injected into the public feed during browser inspection.

Git comparison against `observed-availability-validation` confirms no changes under `bikebalance/` or `analysis/`. Forecasting, optimization, simulation, independent validation, source eligibility and experimental artifacts are preserved.

## Measured browser runtimes

| Operation | Observed duration |
|---|---:|
| Live, budget 12, final UI | 4.93 s |
| Live, budget zero, earlier inspection | 0.12 s |
| Replay archive preparation, cached source files | 9.07 s |
| October 14 replay, budget 12, final UI | 0.331 s |
| October 14 replay, budget zero | 0.114 s |

These are individual local observations, not performance guarantees. The live screenshot was issued November 27 at 23:44:33 EST from feed observations at 23:43:45 EST; its values are a captured example, not current availability.

## Screenshots for review and presentation

- [Live strategy metrics and transfer map](screenshots/live-planning.jpg)
- [Superseded historical replay: October 14 is now ineligible; unfavorable result preserved](screenshots/historical-replay.jpg)
- [Observed availability model validation](screenshots/model-validation.jpg)

Use these with their workspace caveats: transfers are hypothetical, shortages are simulated, and point-state observations do not measure failed rider transactions.

## Remaining limitations

No blocking UI defect was found in the exercised workflows. Dense analytical tables still require horizontal scrolling or fullscreen on small displays; desktop is preferable for presentation. Initial downloads depend on external sources. Live data does not automatically poll: freshness is checked on interactions, and issue/observation times are displayed. This milestone used a four-station, seven-time sample; the subsequent audit corrected eligibility to four times, as noted above. Local search is not a global service certificate. Capacity changes, censored completed trips, limited observation coverage and unfavorable findings remain disclosed. This milestone did not add operational dispatch.
