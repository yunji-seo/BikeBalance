# BikeBalance

## Project overview

BikeBalance is my MIT 1.125 Agentic Engineering term project. It studies bicycle rebalancing across 18 fixed Bluebikes stations near MIT in Cambridge. The dashboard compares inventory-based transfer plans. Separate Python modules forecast completed pickup and return demand, simulate shortages, and choose initial inventories using demand scenarios.

## Features

- **Dashboard:** load the saved Cambridge snapshot or try live GBFS data; edit targets and movement budget; compare No Action, deterministic Greedy and two-stage MILP; inspect maps, transfers, inventories and solver status.
- **Forecasting and simulation:** station-specific clock and weekday/weekend profiles, chronological evaluation, linked-trip replay, separate pickup/return shortages and station risk summaries.
- **Demand-aware optimization:** simulation-based local search over feasible initial inventories, with certified minimum transfer distance for each accepted inventory and separate evaluation paths.

Forecasting, simulation and demand-aware optimization run through Python and analysis scripts. **They are not integrated into the dashboard.** The project does not model vehicle routes, live dispatch or rider diversion.

## Installation and running the application

Use CPython 3.12. From the repository root on Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock -e .
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open the local URL printed by Streamlit. On macOS/Linux, create the environment with `python3.12 -m venv .venv` and use `.venv/bin/python` in place of the Windows executable. Installation needs internet access; the default dashboard and test suite then run offline. No map API key is needed.

The default Cambridge view uses a 12-bike budget. Edit targets or the budget, then select **Run all strategies**. **Plan details** contains the transfer map and tables; **MILP solver status** explains the numerical result. The sidebar's **Four-station example** demonstrates why nearest-pair Greedy can use more distance than MILP. [Dashboard walkthrough and inventory methods](docs/inventory.md)

## Data sources

The package includes one GBFS information/status capture dated **October 24, 2026, 17:53:54 UTC**, a verified 18-station cohort, and cropped Cambridge street centerlines for offline display. The capture comes from the earlier project prototype; its separate retrieval time was not recorded. The manifest preserves source URLs and hashes. Each selected station was matched to the operator's August 21 directory to verify Cambridge municipality and physical dock compatibility.

The analysis uses August-September 2026 Bluebikes trips, CityBikes availability changes, Logan weather observations and MIT calendar dates. It retains trips connecting the cohort to the wider network. Historical downloads and joined databases are **not bundled**. Their URLs and hashes are in [analysis/inputs.json](analysis/inputs.json).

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

## Testing and reproducibility

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m bikebalance
.\.venv\Scripts\python.exe examples/compare_baselines.py
```

The publication baseline has **253 passing tests**. The suite covers loading and fallback, scenario and transfer validation, independent exhaustive optimization checks, solver failures, dashboard interactions, chronological forecasting, event ordering, OD cancellation, boundary conservation and demand-aware search.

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

## Limitations and acknowledgments

Eight weeks of completed trips cannot identify latent requests, abandoned rides or all seasonal patterns. Irregular CityBikes observations support limited empty/full point-state checks, not continuous stockout durations or lost-demand validation. The October inventory is replayed against historical demand patterns as a counterfactual. Better inventory balance or lower fitted simulated loss does not establish improved rider service. All initial rebalancing is assumed complete before the planning horizon; travel operations, fleet types and diversion are not modeled.

The proposal, station selection and prototype are by Yunji Seo ([proposal repository](https://github.com/yunji-seo/ps06)). Bluebikes/Lyft, CityBikes contributors, Cambridge GIS, Iowa Environmental Mesonet and MIT Registrar supplied the referenced data. Python, pandas, NumPy, SciPy/HiGHS, Streamlit, Plotly, PyArrow and pytest support the implementation; Matplotlib generates the analysis figures. OpenAI Codex assisted with implementation, testing, verification and documentation. Data retain their providers' terms; see [DATA_LICENSES.md](DATA_LICENSES.md).
