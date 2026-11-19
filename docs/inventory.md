# Inventory model and dashboard

## Dashboard walkthrough

**Cambridge snapshot.** The first view compares all three strategies on the packaged 18-station archive with a 12-bike budget. The header identifies the source and UTC status timestamp. Change the budget to 20, or open **Edit station targets**, edit a target cell and press Enter. The dashboard marks the preceding results outdated and hides them until you select **Run all strategies**. Out-of-capacity targets show the station name and disable the run. With default targets and budget 20, both active strategies leave 51 bikes of total deviation after moving 14.

Choose a strategy in **Plan details**. Its map shows direct transfers with arrows and classifies stations by final stock relative to target. Hover for station details and zoom to inspect close stations. The **Transfers** and **Station inventory** tabs provide the same evaluated plan as tables, including a filter for unmet targets. **MILP solver status** shows each stage's exit message and available MIP gap. A missing or uncertified MILP plan keeps the validated baselines available.

**Four-station example.** Select this scenario in the sidebar. With its default inputs, Greedy pairs A→X and B→Y for 10 bike-km. MILP pairs A→Y and B→X for 6. Each reaches zero target deviation. Switch between the two plans to trace the pairings on the synthetic 8 km line or inspect their individual transfer distances.

**Source changes.** Only **Try live Bluebikes data** requests new data. A rejected feed displays the loader's reason alongside the archived timestamp. Loading a source resets targets and budget and runs a fresh comparison. Edits and results are local to the browser session.

**Offline map.** Plotly draws a north-up longitude/latitude map with a local aspect correction and bundled Cambridge street centerlines. The synthetic view uses a separate line schematic. Neither view requests map tiles or requires an API key. The bundled file `src/bikebalance/data/cambridge_streets.json` contains Cambridge GIS segments with a vertex in the station-area bounds (longitude −71.115 to −71.073, latitude 42.351 to 42.373). Coordinates were rounded to five decimals and grouped by road class for display. Model distances use the original station coordinates. The source GeoJSON SHA-256 is `a1cc29bc667b4b8d0b28163b8d8719421a2a00accf352f57391f04a0992e3de9`. [City of Cambridge street centerlines and PDDL license](https://www.cambridgema.gov/gis/gisdatadictionary/trans/trans_centerlines) · [Source GeoJSON](https://github.com/cambridgegis/cambridgegis_data/blob/main/Trans/Street_Centerlines/TRANS_Centerlines.geojson)

Run `python -m pytest -q tests/test_dashboard.py` for dashboard checks or `python -m pytest -q` for the full suite. Streamlit AppTest exercises source selection, editor validation, stale results, status reporting and table reconciliation with offline inputs.

## What the loader accepts

- Live mode discovers both English station feeds through the operator's GBFS 1.1 endpoint. It requires one information record and one status record for each frozen string ID, valid coordinates and timestamps, an operational Cambridge classic physical station (installed, renting and returning), and nonnegative integer inventory counts. Explicit valet, virtual or dock-type restrictions trigger review through fallback. Station names may change.
- Usable capacity equals available bikes plus available docks. E-bikes are included in the reported bike total. Disabled counts and nominal capacity are shown for context. Zero bikes or zero free docks is valid. Zero usable capacity or a usable total above a supplied nominal capacity rejects the pair. The default target is usable capacity divided by two, rounded down.
- Live status and each selected station's report must be at most **900 seconds** old when the pair has finished downloading. Exactly 900 seconds is valid. Information metadata may be older. A **60-second clock tolerance** allows minor future skew, including station reports relative to their enclosing status feed. Archived station ages are measured at the saved status time.
- Any download, schema, freshness or selected-station validation failure switches to the entire archived pair. The result identifies the archive, its dates and the live failure. Archive reads verify both raw SHA-256 hashes and both manifest feed times before applying the same record checks. If the archive also fails validation, the loader returns an error.

## Build and score a scenario

```python
from bikebalance.baselines import greedy, no_action
from bikebalance.evaluate import evaluate
from bikebalance.gbfs import load_snapshot
from bikebalance.scenario import Scenario

snapshot = load_snapshot()
scenario = Scenario.from_frame(snapshot.stations, budget=12)
for strategy in (no_action, greedy):
    plan = strategy(scenario)
    score = evaluate(scenario, plan)
    print(strategy.__name__, score.total_deviation, score.bikes_moved, score.bike_km)

station_id = scenario.stations[0].station_id
edited = scenario.with_targets({station_id: 0}).with_budget(3)
edited_result = evaluate(edited, greedy(edited))
```

`Scenario.from_frame` reads station ID, initial available bikes, usable capacity, latitude and longitude. It copies these inputs into immutable station records in case-sensitive Unicode ID order. Targets default to floor-half capacity. An optional `targets={id: count}` overrides individual defaults. Later edits preserve other targets and return a new scenario. Each target must be an integer within station capacity. The target sum can differ from total inventory.

### Contract for planning algorithms

- Read `scenario.stations`, `scenario.budget`, and each station's `initial_bikes`, `usable_capacity`, `target`, `surplus` and `deficit`. Iterate `scenario.eligible_pairs()` for every initial donor-to-receiver arc. Look up each arc's integer coefficient in `scenario.distance_mm[origin, destination]`. Haversine uses a 6,371 km Earth radius and rounds each pair once to the nearest millimetre, half up.
- Emit an iterable of `Transfer(origin, destination, bikes)` records from `bikebalance.evaluate`. Each record carries a positive integer quantity. Omit zero flows. No Action returns an empty tuple. Greedy sorts eligible arcs by distance, origin ID and destination ID, then takes the minimum remaining supply, demand and budget on each arc.
- Pass any candidate plan to `evaluate(scenario, transfers)`. It reconstructs inventory from the original stock and all transfer records. Repeated arcs add together. Invalid plans raise `ValueError`. Valid plans yield sorted station results with initial stock, target, final stock and signed residual (final minus target), plus `bikes_moved`, `total_deviation`, exact `bike_mm` and display `bike_km`. Compare `(total_deviation, bike_mm)` lexicographically. A feasible score alone does not certify optimality.

Every eligible one-bike transfer removes one unit of surplus and one unit of deficit. The evaluator checks that reconstructed deviation equals initial deviation minus twice the bikes moved. Because every donor can serve every receiver, Greedy moves exactly the minimum of budget, total surplus and total deficit. Its choice of pairings determines the distance.

## Two-stage optimization

For each initial surplus station $i$ and deficit station $j$, let $x_{ij}$ count whole bikes sent directly from $i$ to $j$. All variables are nonnegative integers. Outflow at each donor is bounded by its initial surplus and inflow at each receiver by its initial deficit. Targets lie within usable capacity, so each direct move preserves total stock and stays within the sender's and receiver's physical limits.

1. **Balance.** Let $q=\sum x_{ij}$ and impose $q\le B$. Minimize $-q$. Each bike removes two units of total absolute deviation, giving $D=D_0-2q$. Complete connectivity gives the independent certificate $q^*=\min(B,\sum_i s_i,\sum_j h_j)$ for initial surpluses $s_i$ and deficits $h_j$. Check the evaluated incumbent against both $q^*$ and $D^*=D_0-2q^*$.
2. **Distance.** Fix $q=q^*$ and minimize $\sum d_{ij}x_{ij}$ with the same integer variables and station limits. Each $d_{ij}$ is the scenario's integer millimetre coefficient. Multiple transfer lists can have the same optimal objective pair.

```python
from bikebalance.optimize import optimize

result = optimize(scenario)  # optional time_limit in seconds per solver call
if result.plan is not None:
    print(result.plan.transfers, result.plan.evaluation.bike_km)
    print(result.primary_optimal, result.distance_optimal)
for stage in (result.stage1, result.stage2):
    if stage is not None:
        print(stage.status, stage.message, stage.mip_dual_bound, stage.mip_gap, stage.issue)
```

**Validation.** Each returned incumbent needs a finite, nonnegative vector with one value per arc. Round only within $10^{-6}$ bikes of an integer. Convert positive entries to `Transfer` records and pass them through `evaluate()`. Check the solver objective against the recomputed integer count or bike-mm with absolute tolerance $10^{-6}$ in the stage's units. Stage two also requires the exact certified movement count and deviation. Objectives beyond float64's consecutive-integer range cannot receive a numerical distance certificate.

**Reading the result.** `result.plan` holds the best validated solver incumbent, or `None`. `primary_optimal` checks the selected plan against the analytical bounds. Each stage report preserves the SciPy status, message, objective, dual bound, relative gap and node count when supplied. Its `issue` field explains rejected vectors or contradictory solver evidence. Both calls request `mip_rel_gap=0`. A stage-two distance certificate requires optimal status, validated objectives, and consistent supplied gap/bound information. [SciPy 1.13.1 MILP documentation](https://docs.scipy.org/doc/scipy-1.13.1/reference/generated/scipy.optimize.milp.html)

| Outcome | Returned behavior |
|---|---|
| Budget zero or no eligible arc | Analytically certify the empty plan for both objectives. Both stage reports are absent. |
| Stage one hits a limit | Skip stage two. Preserve a validated incumbent if present. It can independently certify balance if it attains $q^*$. |
| Stage two hits a limit | Retain the cheaper validated primary-optimal incumbent from either call. Distance optimality remains unproven. |
| Failure, rejected vector or missing incumbent | Preserve diagnostic evidence and any previously validated stage-one result. Status 2 flags unexpected infeasibility because the zero plan is feasible in stage one and the certified stage-one plan is feasible in stage two. |

### Worked examples

Run `python examples/compare_baselines.py` from the repository root in the installed environment. The fixtures place stations along the equator at known kilometre offsets so both examples exercise the production Haversine calculation.

| Scenario and plan | Transfers | Bikes moved | Total deviation | Bike-km |
|---|---|---:|---:|---:|
| Three stations, No Action | None | 0 | 12 | 0 |
| Three stations, Greedy and MILP | A→B 4, C→B 2 | 6 | 0 | 8 |
| Four stations, No Action | None | 0 | 4 | 0 |
| Four stations, Greedy | A→X 1, B→Y 1 | 2 | 0 | 10 |
| Four stations, MILP | A→Y 1, B→X 1 | 2 | 0 | 6 |

In the proposal case, stock (12, 2, 10) reaches (8, 8, 8) with six moves. In the four-station case the two donors and two receivers each contribute one bike of surplus or deficit. There are exactly two fully balanced pairings. Their distances establish the 6 bike-km optimum by inspection.

The demo also runs the packaged 18-station capture. No Action starts at deviation 79 with zero distance. At budget 12, Greedy and MILP each move 12 bikes, leave deviation 55 and incur 1.430439 bike-km. At budget 20 they exhaust all 14 surplus bikes, leave deviation 51 and incur 2.052329 bike-km.

## Data provenance and cohort verification

The `data/` directory inside `src/bikebalance/` ships with the Python package. The two raw JSON files are byte-for-byte copies of the archived prototype GBFS pair. Both feed timestamps are **2026-10-24 17:53:54 UTC**. The prototype did not record a separate retrieval timestamp. Its `snapshot.js` supplies the exact 18 IDs, originally selected near MIT from eligible region 8 stations. The loader uses those fixed IDs on every run. The manifest preserves the operator URLs, source hashes, station-list hash and cohort-file hash. [Bluebikes system data](https://bluebikes.com/system-data) · [GBFS discovery](https://gbfs.bluebikes.com/gbfs/gbfs.json) · [GBFS 1.1 field definitions](https://github.com/MobilityData/gbfs/blob/v1.1/gbfs.md)

Each frozen ID was linked through its archived station name and coordinates to exactly one row of the operator's August 21, 2026 directory. All 18 names matched exactly, both coordinate differences were less than 0.000001 degrees, and all matched municipalities were Cambridge. The cohort CSV retains the directory coordinates and municipality alongside the GBFS ID and station type. Each archived information record reported `station_type=classic`, region `8` and a positive installed capacity. Bluebikes' docking instructions cover open docks across stations, including e-bike returns. These checks establish compatibility for the project's pooled inventory. [Dated operator directory](https://assets.ctfassets.net/p6ae3zqfb1e3/3BswRZgQMp0f8XWBLY6T19/60da57a4630102788a127902bfda9888/-External-_Bluebikes_Station_List__updated_08.21.26_.csv) · [Bluebikes docking instructions](https://help.bluebikes.com/hc/en-us/articles/360035298791-How-to-dock-a-bike) · [Bluebikes e-bike return policy](https://bluebikes.com/how-it-works/meet-the-ebike)

**Archive spot check.** Mass Ave/Lafayette Square has 15 nominal docks, 9 available bikes and 4 free docks. Its usable capacity is 13 and its default target is 6. All 18 archived default targets give a total absolute deviation of 79 bikes.
