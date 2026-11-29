# BikeBalance

BikeBalance is an MIT 1.125 term project by Yunji Seo. It compares bike-rebalancing plans for 18 Bluebikes stations near MIT: how much inventory balance and simulated service can improve under a limited movement budget, and what those improvements cost in distance.

## Features

- Compare No Action, deterministic Greedy, inventory MILP and demand-aware local search.
- Plan from validated live inventories, or explore an archived snapshot with editable targets.
- Replay eligible historical starting states and the subsequent linked trip path.
- Inspect observed availability, missing-time coverage and forecast accuracy against persistence.
- View station maps, transfer tables, solver status and reproducible saved experiments offline.

## Install and run

Use CPython 3.12. From the repository root on Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock -e .
.\.venv\Scripts\python.exe -m streamlit run app.py
```

On macOS/Linux, use `python3.12` to create the environment and `.venv/bin/python` for subsequent commands. Open the URL printed by Streamlit. Installation requires internet access; saved comparisons and tests then work offline. No map API key is required.

## Usage

Choose a workspace in the sidebar:

| Workspace | Use |
|---|---|
| Cambridge network | Edit targets and maximum bikes moved, then run the inventory strategies. Save/reload inputs for the same snapshot. |
| Four-station example | Inspect the hand-checkable Greedy 10 versus MILP 6 bike-km example. |
| Demand-aware comparison | Toggle budgets 12/20 to examine saved forecasts, held-out losses, transfers and uncertainty. |
| Live Planning | Refresh inventories, set a budget and generate new plans. Archived fallback cannot generate a live plan. |
| Historical Replay | Load verified sources, choose an eligible date and generate counterfactual plans. |
| Observed Availability | Load observations, choose station/date and inspect trajectories, unknown time and model validation. |

First-use model preparation downloads about 22 MB; replay needs about 66 MB including training data. Downloads are checksum-verified and cached locally. Changing planning inputs clears old results. Live data refreshes on request, not continuously. Wide tables scroll horizontally or open fullscreen.

![Live planning comparison and hypothetical transfers](docs/screenshots/live-planning.jpg)

Captured November 27, 2026; this is an example, not current availability. Service losses are simulated.

![Observed inventory forecast compared with persistence](docs/screenshots/model-validation.jpg)

## Architecture

| Location | Responsibility |
|---|---|
| `src/bikebalance/` | Data admission, immutable scenarios, independent validation, optimization, forecasting and simulation |
| `app.py`, `*_view.py` | Streamlit workflows and presentation |
| `src/bikebalance/data/` | Archived fixtures, map geometry, source manifests and aggregate results |
| `analysis/` | Reproducible experiments and scientific reports |
| `tests/`, `examples/` | Regression tests, independent numerical checks and small examples |
| `docs/` | User workflows, mathematical methods and experimental protocols |

## Methods

Inventory targets default to half the usable capacity (available bikes plus available docks), rounded down. Integer transfers move initial surplus to initial deficit under a bike-count budget. SciPy/HiGHS first minimizes absolute target deviation, then transfer distance at that balance. An independent evaluator checks feasibility and objective values. [Inventory formulation and examples](docs/inventory.md)

Demand paths match historical local clock time and weekday/weekend type. Linked-trip simulation cancels an internal return when its pickup fails and accounts for bikes in transit, external flows and undocked returns. Demand-aware search uses feasible one-bike inventory exchanges; its distance certificate does not prove global service optimality. [Forecast and simulation](analysis/demand.md) · [Service optimization](analysis/service.md)

Current planning uses validated GBFS observations and frozen August training data. Historical reconstruction admits only observations already collected at issue and checks provider timestamps, freshness, capacity stability and network synchronization. [Live workflow](docs/live-planning.md) · [Historical method and timestamp correction](docs/historical-replay.md)

## Results

| Experiment | Result | Interpretation |
|---|---|---|
| Four-station example | Greedy 10 versus MILP 6 bike-km; both reach zero deviation | Hand-checkable distance optimum |
| Selected September paths, budget 12 | Demand-aware 1.25 versus inventory MILP 1.50 simulated losses/hour | Worse target balance and greater movement |
| Same example, budget 20 | Demand-aware 1.625 versus MILP 1.50 | Larger-budget reversal retained |
| October, 28 dates × three clocks | Mean demand-aware-minus-MILP losses −4.821 / −7.000 at budgets 12/20; worse in 2/84 / 3/84 periods | Fixed-stock counterfactuals, not observed benefits |
| Corrected Historical Replay | Four eligible dates for a fixed four-station subset; demand-aware ties MILP on all four | No eligible full-network state; very limited generalization |
| Strict observed-state validation | 58 pairs; inventory MAE 1.730 versus persistence 1.862 bikes | Paired uncertainty includes no improvement |

The seven-date replay report is superseded following a capacity-change timestamp correction. Both original and corrected artifacts remain available, including unfavorable outcomes. [October results and reversal analysis](analysis/final.md) · [Corrected replay evidence](docs/historical-replay.md) · [Observed availability](docs/observed-availability.md)

## Tests and reproducibility

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe examples/compare_baselines.py
```

The audited implementation passes 383 tests, including exhaustive small optimization cases, physical conservation, timestamp boundaries, leakage isolation, source integrity and dashboard state changes. A clean Git export installed in a second fresh Windows/CPython 3.12 environment also passed all 383 tests; registry wheels were cached. Other operating systems have not been independently verified.

For historical studies, follow [analysis reproduction instructions](analysis/README.md#reproduce). The final-study protocol is in [docs/october-protocol.md](docs/october-protocol.md). After fetching the original inputs, run:

```powershell
.\.venv\Scripts\python.exe analysis/final_fetch.py
.\.venv\Scripts\python.exe analysis/build_dashboard.py
.\.venv\Scripts\python.exe analysis/final_study.py
.\.venv\Scripts\python.exe analysis/reversal_study.py
.\.venv\Scripts\python.exe analysis/replay_study.py
.\.venv\Scripts\python.exe analysis/availability_study.py
```

Manifests pin input URLs and SHA-256 hashes. Changed sources stop reproduction. Raw downloads and intermediate databases remain ignored. Runs may rewrite measured runtimes; compare objective values and feasibility rather than equal-cost transfer ordering. Saved dashboard results require no study execution.

## Assumptions and limitations

Transfers occur before the planning horizon. Bike-km is a straight-line movement proxy, not a truck route. Capacity is fixed during simulation; operator movements, execution time and rider diversion are unmodeled. Completed trips censor unmet demand. Simulated shortages are not observed failed rides or demonstrated operational gains.

Inventory policies restrict transfers to target surplus/deficit pairs; demand-aware search allows other physically feasible moves. Comparisons therefore assess different policies, not an objective-only causal effect. Historical eligibility is retrospective and sparse. The primary observed-duration rule covers only 6.71% of station-time; gaps remain unknown. Summer training and one-season evaluation do not establish seasonal generalization.

## Data and acknowledgments

Sources include Bluebikes/Lyft GBFS and completed trips, CityBikes availability records, Cambridge GIS, Iowa Environmental Mesonet and MIT Registrar. The package contains a single October 24, 2026 GBFS fixture, cropped map geometry and analytical outputs; bulk historical data are not redistributed. [Data terms and attribution](DATA_LICENSES.md) · [Source inventory](analysis/sources.md)

The proposal, station selection and prototype are by Yunji Seo ([proposal](https://github.com/yunji-seo/ps06)). OpenAI Codex assisted with implementation, testing, verification and documentation. The project uses Python, pandas, NumPy, SciPy/HiGHS, Streamlit, Plotly, PyArrow and pytest.
