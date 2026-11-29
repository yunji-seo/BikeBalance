# BikeBalance

## Project overview

BikeBalance is my MIT 1.125 Agentic Engineering term project. It studies bicycle rebalancing across 18 fixed Bluebikes stations near MIT in Cambridge. The dashboard compares inventory-based plans and a reproducible demand-aware experiment, bringing inventory balance, forecast demand, simulated shortages and movement cost into one application.

**Live Planning** now retrieves current inventories and generates new 60-minute demand-aware plans directly in the dashboard. [Workflow, validation and limitations](docs/live-planning.md)

**Historical Replay** reconstructs eligible past inventories and evaluates new plans on the exact subsequent observed trip path. Full-network quality checks yielded no eligible states, so this mode explicitly uses one coverage-selected **four-station subset at four October times**. The final audit corrected capacity-change timing; the original seven-date evidence remains preserved and labeled superseded. [Coverage, workflow and complete findings](docs/historical-replay.md)

The [independent final audit](docs/final-audit.md), [final validation report](analysis/final.md), [feedback response and readiness assessment](docs/final-readiness.md), [3:30 presentation walkthrough](docs/final-demo.md), and [development record](DEVELOPMENT.md) describe the completed project.

## Features

- **Observed Availability:** inspect all 18 stations by date, plot actual change records, audit missing time, compare 2/5/10-minute conditional duration estimates, and validate forecast point states against persistence. The frozen study retains 93,779 valid records and 58 strict forecast comparisons; the original 468-pair validation remains unchanged. [Methods and findings](docs/observed-availability.md)
- **Historical Replay:** choose an eligible date/time and transfer budget, inspect actual pre-issue observations, generate four strategies with August-only forecasts, and compare simulated counterfactual losses on the same observed historical trip path. Restricted scope, timestamp spreads, capacity diagnostics and unfavorable results are disclosed.
- **Live Planning:** validated current inventories for all 18 stations, configurable bike budget including zero, current-clock forecasts, dynamic No Action/Greedy/Inventory MILP/Demand-aware comparison, independent feasibility checks, observed/forecast/post-transfer tables, interactive maps and measured solver/search runtime. Archived fallback is explicitly labeled and cannot generate a live plan.
- **Dashboard:** load the saved Cambridge snapshot or try live GBFS data; edit targets and movement budget; compare No Action, deterministic Greedy and two-stage MILP; inspect maps, transfers, inventories and solver status.
- **Forecasting and simulation:** station-specific clock and weekday/weekend profiles, chronological evaluation, linked-trip replay, separate pickup/return shortages and station risk summaries.
- **Demand-aware optimization:** simulation-based local search over feasible initial inventories, with certified minimum transfer distance for each accepted inventory; saved studies retain separate evaluation paths.
- **Integrated demand comparison:** precomputed, independently revalidated plans at budgets 12 and 20; separate simulated pickup/return losses; station forecasts, initial/post-transfer/end inventories, transfer maps, fitted versus evaluation results, paired variation and observed availability checks.
- **Scenario replay:** download and reload inventory targets/budget, rejecting a recipe whose underlying station snapshot differs.

The **Demand-aware comparison** view remains the saved analytical experiment and runs offline. **Live Planning** is a separate current-data workflow; its service estimates use the same forecast paths as optimization and are not held-out results or observed improvements. Editable inventory planning, midpoint results, October validation and the four-station example remain available. The project does not model vehicle routes, live dispatch or rider diversion.

## Installation and running the application

Use CPython 3.12. From the repository root on Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock -e .
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open the local URL printed by Streamlit. On macOS/Linux, create the environment with `python3.12 -m venv .venv` and use `.venv/bin/python` in place of the Windows executable. Installation needs internet access; the default dashboard and test suite then run offline. No map API key is needed.

For current planning, select **Live Planning → Refresh live inventories**, set **Transfer budget**, then **Generate live plans**. First use automatically prepares the frozen August model from a checksum-verified 22 MB public download (or existing verified analysis input). The raw archive stays in ignored local storage; later runs reuse the model in memory. Live feeds still require network access. Inspect a strategy's transfers, post-transfer inventory and map. Refreshing or changing the budget clears the previous result. Data older than 15 minutes, missing stations or failed service/physical checks disable planning; the archive is never silently substituted into this mode.

For past conditions, select **Historical Replay → Load historical replay data**, choose an eligible date/time and budget, then **Generate replay plans**. Missing sources download automatically (about 66 MB including training data); subsequent calculations use cached verified data. All four strategies use the same actual historical starting observations and subsequent trip path. No future trips enter optimization. After the audit correction, demand-aware ties Inventory MILP on all four eligible dates at both budgets; this small selected sample establishes neither equivalence nor operational benefit. The superseded seven-date report, including its unfavorable October 14 result, is retained separately. These restricted results cannot be generalized to the original 18-station network.

The default Cambridge view uses a 12-bike budget. Edit targets or the budget, then select **Run all strategies**. **Plan details** contains the transfer map and tables; **MILP solver status** explains the numerical result. The sidebar's **Four-station example** demonstrates why nearest-pair Greedy can use more distance than MILP. [Dashboard walkthrough and inventory methods](docs/inventory.md)

Select **Demand-aware comparison** in the sidebar, then toggle **Transfer budget (bikes)** between 12 and 20. The summary, station map, transfer list, forecast/stock table and uncertainty all refer to the selected saved plan. The original budget-20 reversal is explicitly retained. Expand **Observed availability and broader validation** for the separate October evaluation. Tables scroll horizontally and support full-screen viewing and CSV download. **Save or reload scenario** in inventory mode restores inputs only for the matching snapshot.

For empirical station analysis, select **Observed Availability**. Saved coverage and validation are immediately available; **Load verified availability observations** retrieves or reuses the 12.6 MB pinned archive for trajectories. Choose a station/date and inspect **Observed inventories**, **Model validation**, and **Coverage and assumptions**. The primary duration rule covers only 6.71% of station-time; unknown periods remain unknown. The model's inventory MAE is 1.730 bikes versus persistence's 1.862 on 58 selected pairs, with uncertainty including no improvement. These checks do not establish observed rider failures or rebalancing gains.

## Data sources

The package includes one GBFS information/status capture dated **October 24, 2026, 17:53:54 UTC**, a verified 18-station cohort, and cropped Cambridge street centerlines for offline display. The capture comes from the earlier project prototype; its separate retrieval time was not recorded. The manifest preserves source URLs and hashes. Each selected station was matched to the operator's August 21 directory to verify Cambridge municipality and physical dock compatibility.

The analysis uses August-September 2026 Bluebikes trips, CityBikes availability changes, Logan weather observations and MIT calendar dates. It retains trips connecting the cohort to the wider network. Historical downloads and joined databases are **not bundled**. Their URLs and hashes are in [analysis/inputs.json](analysis/inputs.json).

The final evaluation adds October 1–28 trips and availability observations, with a protocol committed before downloading October outcomes. [October input URLs, retrieval times and hashes](analysis/final_inputs.json) preserve provenance. Only aggregate analytical outputs are bundled with the dashboard; raw October files remain ignored.

See [data terms and attribution](DATA_LICENSES.md), the [source and join inventory](analysis/sources.md), and the [exploratory study](analysis/README.md). The full GBFS feed pair is retained as one integrated offline fixture so the loader's integrity checks and complete-snapshot fallback remain reproducible.

## Methods and implementation

| Files | Responsibility |
|---|---|
| `src/bikebalance/gbfs.py` | Station eligibility, timestamp and inventory validation; complete archived-pair fallback |
| `scenario.py`, `evaluate.py`, `baselines.py` | Immutable scenarios, independent transfer evaluation, No Action and Greedy |
| `optimize.py` | Two-stage inventory MILP using SciPy/HiGHS |
| `dashboard.py`, `charts.py`, `app.py` | Streamlit controls, tables and offline Plotly maps |
| `forecast.py`, `simulation.py` | Historical demand windows and linked pickup/return replay |
| `service_optimize.py` | Demand-aware inventory search and independent physical-plan checks |
| `experiments.py`, `service_dashboard.py`, root `service_view.py` | Shared scoring, validated saved-report loading and demand presentation |
| `recipe.py` | Versioned inventory recipes bound to station stock and capacities |
| `live_demand.py`, `live_planning.py`, root `live_view.py` | Verified frozen training source, fresh-data admission, dynamic four-policy orchestration and live dashboard |
| `historical.py`, `historical_replay.py`, root `historical_view.py` | Strict as-of reconstruction, audited eligible calendar and observed-trip replay; reuses shared planning/scoring/maps |
| `analysis/`, `examples/`, `tests/` | Reproducible studies, small examples and automated tests |

Module filenames in the table are under `src/bikebalance/` unless a different location is shown.

**Inventory model.** Usable capacity is available bikes plus available docks; default targets are floor-half capacity. Live status must be no more than 15 minutes old. Any rejected live pair falls back to the complete archive. Direct integer transfers can only move initial surplus to initial deficit, subject to station limits and budget. Stage 1 maximizes bikes moved, independently checked against `q* = min(budget, total surplus, total deficit)`. Stage 2 fixes that count and minimizes integer bike-millimetres. Haversine distances use Earth radius 6,371 km, rounded once to the nearest millimetre, half up. Every accepted plan is independently evaluated. [Formulation, numerical tolerances and status handling](docs/inventory.md)

**Demand model.** Historical windows match local clock time and weekday/weekend patterns. Pickups and returns are forecast separately. Joint trip replay preserves internal OD links: a failed pickup cancels its linked return. External flows and bikes already in transit have explicit accounting. Forecast errors concern completed trips; simulated shortages are not observed rider failures. [Forecast, simulation and observed-state checks](analysis/demand.md)

**Demand-aware search.** A deterministic one-bike local search minimizes expected unmet pickups plus returns on fixed optimization paths, then transfer distance. A routing certificate establishes minimum distance for a selected inventory. It does **not** establish global service optimality. [Formulation and results](analysis/service.md)

For the saved 60-minute Cambridge scenario, the held-out results are:

| Budget | Plan | Unmet pickups | Unmet returns | Bikes moved | Bike-km |
|---:|---|---:|---:|---:|---:|
| 12 or 20 | No Action | 2.500 | 0.250 | 0 | 0 |
| 12 | Inventory MILP | 1.500 | 0 | 12 | 1.430439 |
| 12 | Demand-aware | 1.250 | 0 | 12 | 3.322451 |
| 20 | Inventory MILP | 1.500 | 0 | 14 | 2.052329 |
| 20 | Demand-aware | 1.625 | 0 | 20 | 6.862431 |

These are simulated means over eight September evaluation paths. The demand-aware plans were chosen on eight August paths. Budget 12 improves the held-out shortage result; budget 20 makes it worse despite lower optimization-sample loss. Both searches reached a one-bike local optimum, with global service optimality unproven.

The broader frozen October evaluation covers **28 dates × three times of day**, with August-only fitting. Demand-aware minus inventory MILP differences average **−4.821** simulated requests/hour at budget 12 (date-bootstrap 95% interval **[−5.738, −3.916]**) and **−7.000** at budget 20 (**[−8.369, −5.654]**). Service was worse in **2/84** and **3/84** periods. These are fixed-stock counterfactual results for this cohort, not estimates of actual prevented rider failures. Movement distance increases, and inventory balance often worsens. [Complete results and reversal investigation](analysis/final.md)

## Testing and reproducibility

The independent final audit passes **383 tests**, extending the **378-test** UI/UX milestone. Clean-install results, corrected replay evidence and regression checks are recorded in [the audit report](docs/final-audit.md#verification). Earlier milestone counts below are historical records.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m bikebalance
.\.venv\Scripts\python.exe examples/compare_baselines.py
```

The midpoint baseline had **253 passing tests**, and the preserved final integration had **278**. Live Planning adds tests for fresh/stale/incomplete feeds, hash-verified model preparation, current clock boundaries, zero/binding budgets, infeasible inputs, soft search deadlines, physical conservation, solver failures, rendered maps and repeated dashboard interactions. The suite also retains independent exhaustive optimization checks, chronological forecasting, event ordering, OD cancellation and boundary conservation. See the [live verification record](docs/live-planning.md) and [preserved final verification](docs/final-readiness.md).

Historical Replay extends the suite to **345 passing tests**, including strict timestamp admission, no backward substitution past invalid rows, calendar equivalence, future-trip leakage isolation, actual linked paths, conservation and dashboard date/budget changes. Its [verification record](docs/historical-replay.md#verification-and-runtime) includes all eligible-date experiments and browser checks.

Observed Availability extends the suite to **376 passing tests**, adding station-level admission, duration/gap sensitivity, point prediction, future-stock isolation, source-integrity and repeated-interface tests. Reproduce its complete frozen study with `.\.venv\Scripts\python.exe analysis/availability_study.py`; it writes a separate analytical artifact and preserves previous studies. [Protocol and verification](docs/observed-availability.md)

The four-station example gives zero target deviation for both active plans: Greedy moves A→X and B→Y for **10 bike-km**, while MILP moves A→Y and B→X for the independently verified **6 bike-km** optimum.

To reproduce the historical studies:

```powershell
.\.venv\Scripts\python.exe analysis/fetch.py
.\.venv\Scripts\python.exe analysis/pilot.py
.\.venv\Scripts\python.exe analysis/compare.py
.\.venv\Scripts\python.exe analysis/demand_study.py
.\.venv\Scripts\python.exe analysis/service_study.py
```

The first command downloads approximately 175 MiB and verifies pinned hashes; cached inputs are reused. Later commands run offline. Source revisions stop reproduction for review. Historical source availability is outside this repository's control. Downloads, joined tables and intermediate exploratory scores remain ignored. The small [forecast report](analysis/demand_results.json), [service report](analysis/service_results.json) and two figures are retained for inspection. Plot regeneration additionally needs Matplotlib 3.9.2; see the [analysis instructions](analysis/README.md#reproduce).

Use the saved recipes, seed 1125 and locked dependencies to reproduce demand paths and objectives. Equal-cost MILP transfer lists may differ across solver/library versions; compare independently evaluated objective values and feasibility. Runtime is machine-dependent. Re-running the studies rewrites report files, including measured planning times.

To reproduce the final dashboard and evaluation after fetching the original inputs (the original pilot need not be rebuilt for these commands):

```powershell
.\.venv\Scripts\python.exe analysis/final_fetch.py
.\.venv\Scripts\python.exe analysis/build_dashboard.py
.\.venv\Scripts\python.exe analysis/final_study.py
.\.venv\Scripts\python.exe analysis/reversal_study.py
```

The October download is approximately 42 MiB. The scripts enumerate complete historical paths rather than sampling them; only descriptive date-bootstrap intervals use random draws (2,000, seed 20261126). Full evaluation takes several minutes depending on hardware. Final outputs are `analysis/final_results.json`, `analysis/reversal_results.json`, and the package's `service_demo.json`/`final_validation.json`. The saved dashboard is usable immediately after install without running any historical study.

## Limitations and acknowledgments

August training and the September/October evaluations cannot identify latent requests, abandoned rides or all seasonal patterns. Irregular CityBikes observations support limited empty/full point-state checks, not continuous stockout durations or lost-demand validation. The October inventory is replayed against historical demand patterns as a counterfactual. Better inventory balance or lower fitted simulated loss does not establish improved rider service. Transfers are assumed complete before the horizon; bike-kilometers are a movement-cost proxy, not a rebalancing vehicle route. A locally optimal inventory need not yield globally optimal service. Travel operations, fleet-type preferences and diversion are not modeled.

The inventory methods restrict transfers to initial target surplus/deficit pairs. Demand-aware search permits other physically feasible direct net-donor/net-receiver moves. They share starting stock, capacities, distance convention, movement ceiling and evaluation paths, but differ in both objective and target restrictions. Reported performance therefore compares these policies; it does not isolate an objective-only treatment effect.

The proposal, station selection and prototype are by Yunji Seo ([proposal repository](https://github.com/yunji-seo/ps06)). Bluebikes/Lyft, CityBikes contributors, Cambridge GIS, Iowa Environmental Mesonet and MIT Registrar supplied the referenced data. Python, pandas, NumPy, SciPy/HiGHS, Streamlit, Plotly, PyArrow and pytest support the implementation; Matplotlib generates the analysis figures. OpenAI Codex assisted with implementation, testing, verification and documentation. Data retain their providers' terms; see [DATA_LICENSES.md](DATA_LICENSES.md).

### Workspace navigation

Use **Find a workspace** in the sidebar to browse Planning, Analysis and About destinations. **How to read the results** explains observed, forecast and simulated values and movement units. Availability subgroup tables prioritize key errors; full metrics and uncertainty remain expandable.

For current planning, choose **Planning → Live Planning**, refresh inventories, set the maximum bikes moved, then generate plans. Expand observed inventory details when needed. Refreshing data or changing a budget/date invalidates the earlier plan; generate again to compare the new inputs. Retrieval errors remain visible with retry guidance. On narrow screens, collapse the sidebar with its arrow; scroll wide tables horizontally or use their fullscreen control.

The completed UI milestone passed **378 tests** without changing numerical methods or experimental artifacts. The subsequent independent audit passes **383 tests** and corrects historical admission while retaining the original evidence. See the [browser milestone](docs/ui-polish.md) and [final audit](docs/final-audit.md).

![Live planning metrics and hypothetical transfers](docs/screenshots/live-planning.jpg)

Captured November 27, 2026; this is an example plan, not a current feed. Also see the [superseded Historical Replay screenshot](docs/screenshots/historical-replay.jpg) and [Observed Availability validation](docs/screenshots/model-validation.jpg). The replay screenshot shows October 14, which fails the corrected eligibility rule; preserve it as historical evidence, not a current admissible replay for presentation.
