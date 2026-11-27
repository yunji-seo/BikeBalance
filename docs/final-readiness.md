# Final readiness and midpoint feedback response

## Assignment basis

Recovered from the course's original Term Project text and the `Design BikeBalance architecture` chat, not inferred from midpoint feedback alone. The final requires a completed project, a GitHub repository with source/build inputs, a README covering purpose/install/design/external resources, and a concise demonstration. Grading dimensions are scope/sophistication, design/technical quality, functionality/reliability, user experience, documentation/reproducibility, presentation, and effort/craftsmanship. The initial proposal and instructor comments also require the small hand-checkable optimum, precise greedy rule, binding/unreachable/zero-budget cases, truthful solver status and reproducibility under ties.

## Feedback coverage

| Feedback | Implementation or experimental evidence |
|---|---|
| Preserve the understandable four-station example | Original scenario, diagram and 10-versus-6 bike-km result preserved; browser and regression checks pass. |
| Bring one demand-aware scenario into the dashboard before interface expansion | New **Demand-aware comparison** reuses the midpoint stock and plans; no new application framework or forecasting model. |
| Compare balance, service and movement at two budgets | Budgets 12/20 expose deviation, simulated pickup/return losses, movement cost and actual bikes moved together. Four policies share initial stock and evaluation paths; different target restrictions are disclosed. |
| Show forecast, station-level moves and inventory | August-only forecast, initial/post-transfer/expected-ending inventory, transfer table and offline map in the same view. |
| Pick a scenario where balance and service point to different moves | At B=12 service worsens deviation 55→65 while reducing simulated losses 1.50→1.25 and increasing distance. Preselected September illustration explicitly separated from fresh evidence. |
| Preserve cancellation of linked returns | Production simulator unchanged; existing cancellation/ledger tests retained and diagnostic ablation kept in analysis only. |
| Evaluate more held-out periods with honest uncertainty | Frozen October 1–28 × three clocks × two budgets; August-only optimization, paired paths, date-bootstrap intervals, group breakdowns and all five worse budget-period outcomes retained. |
| Investigate the larger-budget reversal | Reproduced exactly; per-date/station attribution, forecast differences, half-window refits, search-limit/warm-start sensitivity, objective checks, budget reconstruction and linked-endpoint ablation. [Evidence](../analysis/final.md) |
| Compare simulation with observed availability | Fresh October diagnostic: 468 eligible pairs of 1,008; predicted point-state Brier vs persistence; underprediction and coverage bias stated. |
| Distinguish simulated shortages, observed availability and actual rider failures | Dashboard warning/captions and reports distinguish all three. No observed failure counts are claimed. |
| Explain operational assumptions concisely | Dashboard assumptions plus README: pre-horizon moves, distance proxy, local search, censored completed trips, missing operator moves/diversion and fixed usable capacity. |
| Preserve modular optimization/validation/presentation | Small shared experiment-scoring adapter restores original display targets after physical validation; presentation imports core APIs; existing optimizers/simulator retained. |

## Readiness against grading dimensions

| Dimension | Assessment and evidence |
|---|---|
| Scope, complexity and sophistication | Ready for bounded term-project claims: exact two-stage inventory MILP, independent verification, coupled simulation and local service search. Truck routing/dispatch remain outside scope. |
| Design and technical quality | Ready: immutable scenarios, physical validators, separate scoring, versioned recipes, source hashes and disjoint fit/evaluation inputs. |
| Functionality and reliability | Verified offline workflows and numerical regressions; fresh environment/clean-export results recorded below. Service view is intentionally saved analysis, not a live-demand planning interface. |
| User experience | Browser-inspected inventory/demo/service modes, budget changes, maps and station tables. Horizontal tables offer full-screen/CSV; no additional feature platform. |
| Documentation and reproducibility | README, locked dependencies, raw-source manifests, runnable study scripts, analytical JSON, development log and licensing notices. Raw history must be downloaded from providers to rerun studies. |
| Presentation | Script and exact screen sequence in [final-demo.md](final-demo.md). The final video/live presentation remains to be rehearsed and delivered. |
| Effort and craftsmanship | Completed the original roadmap's integration, replay, tests, second-date loader check, empirical follow-up and handoff, retaining unfavorable evidence. |

## Verification record (2026-11-26)

- Clean midpoint baseline: **253 passed**.
- Integration milestone: **274 passed**, including service view, original-target deviation, artifact corruption and scenario recipe checks.
- Fresh CPython 3.12 virtual environment installed successfully from `requirements.lock` and the local package; cached registry wheels were used. This checks a fresh environment, not an empty machine/package cache.
- Browser: local app launched and inspected through the in-app browser. Verified demand B=12/B=20, the unfavorable message, rendered transfer map, station stock/forecast table, and preserved four-station 6/10 result. The initial sandbox server failed to bind; the approved localhost server outside the sandbox worked. No authentication or remote hosting is needed.
- Second dated live loader check: all 18 stations validated from a live feed timestamped **2026-11-26 22:56:43 UTC**. The original October archive and all study inputs remained unchanged. This is a transient source check, not a new archived study scenario.
- Original midpoint demo re-executed from hashed inputs; all original evaluation numbers reproduced. October final study and all eight reversal sensitivity runs executed successfully; all searches returned `local_optimum`.

- Final full suite in the fresh environment: **278 passed in 25.01 seconds**; `pip check`: **No broken requirements found**. The scripted numerical examples also reproduce the certified 6/10 example and Cambridge budget results.
- Clean Git source export of `9e6c3cf`, with no raw historical downloads: **278 passed in 16.00 seconds**. Package import was verified to resolve inside the export and both packaged budgets loaded. The first export check had six temporary-fixture setup errors because the custom test-cache parent did not exist; creating that harness directory resolved them without application changes.
- Re-running the October fetch against cached files verified both pinned SHA-256 values and produced no tracked changes. `git diff --check` is clean. No raw/local data are tracked. The original optimization and production simulation files have no diff from the published midpoint baseline.

## Git handoff

The final work is on `final-demand-integration`, based on published `main` at `6bd32f2`:

- `d47e624` — recover milestones and freeze the evaluation protocol.
- `e1fdd1d` — integrate the demand comparison and validated scenario replay.
- `9e6c3cf` — October validation, reversal diagnostics and final documentation.

The final verification record is committed separately. This branch is prepared for review against `main`; there is no force push, unrelated change or automatic merge. The working repository is the existing `BikeBalance-publication` checkout. The older `BikeBalance` development history and synced project reference files are preserved.

## Remaining boundaries

There is no evidence of actual prevented failed rider transactions, synchronized network calibration, seasonal generalization or globally optimal service. These are limitations of the study, not missing implemented claims. No prospective multiweek collection or truck-route system has been added. The final presentation/submission is an owner action. Publishing the feature branch does not by itself merge it into `main` or deploy a public web service.
