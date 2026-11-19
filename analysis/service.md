# Demand-aware initial rebalancing

The demand-aware optimizer chooses initial inventories using the existing coupled trip simulator. On the saved Cambridge scenario, the demand-aware plan with budget 12 had fewer losses on held-out paths than the inventory MILP. At budget 20 the demand-aware plan had higher held-out losses despite a lower optimization-sample loss. Both service searches completed a full final neighborhood and returned a one-bike local optimum. Global service optimality is unproven.

The implementation is in [service_optimize.py](../src/bikebalance/service_optimize.py). The [saved setup](service_scenario.json), [comparison script](service_study.py) and [complete results](service_results.json) reproduce the study. All methods use the same October 24, 2026 snapshot, 60-minute horizon, movement budget, capacity convention and evaluation paths.

## Objective and feasible plans

Let initial docked bikes be $b_i$, usable capacity $c_i$, chosen post-rebalancing inventory $y_i$, and budget $B$. Feasible inventory vectors satisfy

$$
y_i \in \mathbb Z,\quad 0\le y_i\le c_i,\quad
\sum_i y_i=\sum_i b_i,\quad
q(y)=\sum_i\max(y_i-b_i,0)=\tfrac12\sum_i|y_i-b_i|\le B.
$$

Define net donors $D(y)=\{i:b_i>y_i\}$ and net receivers $R(y)=\{j:y_j>b_j\}$. Transfer variables exist only on $D(y)\times R(y)$, with nonnegative integer quantities and

$$
\sum_{j\in R(y)}x_{ij}=b_i-y_i,\qquad
\sum_{i\in D(y)}x_{ij}=y_j-b_j.
$$

These rules allow a station to cross its original half-capacity target. A station can send or receive, with unchanged stations doing neither. There are no self-transfers, relays or circulation. Each bike moves once and the movement count is $q(y)$. Duplicate pair records must be combined. All moves finish before the demand horizon begins. Targets retained in the original Scenario remain display and inventory-baseline inputs.

For fixed paths $p=1,\ldots,N$, replay the full coupled simulation from $y$. Let $U^P_p(y)$ and $U^R_p(y)$ be unmet pickups and returns. Compare the ordered objective pair

$$
\left(\sum_{p=1}^N[U^P_p(y)+U^R_p(y)],\quad
       \sum_{i,j}d_{ij}^{\rm mm}x_{ij}\right).
$$

The first component is an integer. Dividing by the common $N$ gives expected unmet requests. The second is exact integer bike-millimetres and breaks exact primary ties. Reporting converts it to bike-kilometres. There is no weighted blend of service and travel. Pickup and return losses each have weight one and are also reported separately.

The physical validator reconstructs the plan's final inventories and passes them as temporary targets to the existing `evaluate()`. That evaluator then checks integer flow, direct eligibility, budget, capacities, conservation and exact distance. Its `total_deviation` in this context measures deviation from the temporary routing targets and equals zero. It must not be interpreted as deviation from half capacity.

## Method and alternatives considered

| Approach | Assessment |
|---|---|
| Exhaustive direct transfer enumeration | Supplies a global oracle on small examples. The number of allocations and routes makes a full 18-station search impractical. Tests enumerate transfer multisets independently of the production validator. |
| Separate station loss curves in a service MILP | Compact, but loses interactions from canceled internal returns. For an A → B trip, adding a bike at A can exchange an unmet pickup for an unmet return at full B. The value of stock at A therefore depends on B. Such a surrogate would require approximation diagnostics and full coupled evaluation. |
| Coupled simulation local search | Uses the existing event logic directly and supports explicit computational bounds. Selected here. It has a local certificate and can miss better allocations requiring several simultaneous changes. |

The search starts from the better of No Action and supplied feasible warm starts, after scoring on optimization paths. This study supplies the inventory MILP plan as a warm start. Each iteration enumerates every feasible exchange of one unit of inventory between two stations. Budget is always computed relative to the original inventory, so computational steps may undo or redirect earlier changes. It chooses the best strict improvement in the ordered objective pair. Equal objective values preserve the first incumbent in deterministic station-ID traversal order.

For any promising final stock vector, the existing inventory optimizer receives that vector as temporary targets. Conservation and the movement check make every target reachable. Its original first stage reaches those targets and its second stage certifies shortest travel to them. The service optimizer accepts routing only when the existing numerical checks and distance certificate succeed. That certificate applies to the selected inventory vector. It does not certify that the vector minimizes coupled service losses globally.

Each candidate is replayed against the same tuple of paths. Inventory scores and certified routes are cached. A completed final neighborhood establishes a one-bike local optimum. The defaults are 30 iterations, 10,000 distinct inventory evaluations and two seconds per routing MILP stage. Iteration limits, evaluation limits, simulation failures and uncertified routing return explicit status with the best fully validated incumbent. Failure before a scored incumbent returns no plan. A global certificate is possible only when budget zero leaves a unique feasible inventory, or zero service loss and zero distance attain both nonnegative lower bounds.

## Small examples and independent verification

The script includes the following hand-verifiable cases, all with two stations of capacity two and budget one.

| Example | Initial A, B | Requests | No Action loss | Inventory MILP loss | Demand-aware loss |
|---|---|---|---:|---:|---:|
| Service improves | 1, 1 | Two outbound pickups at A | 1 | 1 | 0 |
| Inventory equally effective | 0, 2 | One outbound pickup at A | 1 | 0 | 0 |
| Linked return | 0, 2 | One trip A → B | 1 pickup, 0 returns | 0 | 0 |

The demand-aware plan moves B → A once in each case. In the first case, the inventory model keeps both stations at its target of one. In the linked-return case, the initial empty A cancels its scheduled return. Moving one bike both supplies A and frees a dock at B. Tests independently enumerate all feasible direct transfer multisets to verify the optimum on these examples. They also check six small randomized coupled networks against the exhaustive lower bound, optimal routing for the returned inventory, and every feasible one-bike neighbor.

The four-station distance test starts with two bikes at each of A and B and empty X and Y. Positions are 3, 8, 5 and 0 km on the same line. There is one outbound pickup at X and one at Y. Shipping one from each donor has minimum cost 6 bike-km. Allowing A to supply both receivers yields zero service loss at 5 bike-km, independently verified by enumeration.

A separate held-out test deliberately reverses demand from A to B. Its fitted plan then has two unmet requests while No Action has one. This verifies that evaluation paths do not influence the fitted plan and that worse evaluation results are retained.

## Saved Cambridge comparison

The snapshot time is October 24, 2026 at 17:53:54 UTC. The 16 matching historical weekend windows are partitioned chronologically by source day. Eight August windows (August 8–30) are used for optimization and eight September windows (September 5–27) exclusively for evaluation. All eight paths in each partition are enumerated equally. Drawing another seed from the same windows would not create independent held-out observations.

The complete forecast library is built using the existing data pipeline, then only the August tuple is supplied to `optimize_service()`. No forecast means or September losses enter candidate selection. Each strategy is evaluated on the same September tuple after its plan has been chosen. The source days are disjoint, but nearby days may be correlated. These historical periods have appeared in earlier exploratory work. Applying their request patterns to October stock is a counterfactual replay, with no observed October outcome claim.

| Budget | Strategy | Optimization pickups | Optimization returns | Optimization total | Evaluation pickups | Evaluation returns | Evaluation total | Bikes moved | Bike-km |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 12 | No Action | 5.250 | 0.875 | 6.125 | 2.500 | 0.250 | 2.750 | 0 | 0 |
| 12 | Inventory MILP | 4.625 | 0.375 | 5.000 | 1.500 | 0 | 1.500 | 12 | 1.430439 |
| 12 | Demand-aware | 1.500 | 0.125 | 1.625 | 1.250 | 0 | 1.250 | 12 | 3.322451 |
| 20 | No Action | 5.250 | 0.875 | 6.125 | 2.500 | 0.250 | 2.750 | 0 | 0 |
| 20 | Inventory MILP | 4.000 | 0.375 | 4.375 | 1.500 | 0 | 1.500 | 14 | 2.052329 |
| 20 | Demand-aware | 0.625 | 0 | 0.625 | 1.625 | 0 | 1.625 | 20 | 6.862431 |

Losses are expected requests over the 60-minute horizon. The inventory model uses only 14 bikes at budget 20 because its reachable target deviation has already been minimized. Service search can use the remaining budget to change demand-relevant inventories further. The increased budget produces lower fitted loss and higher held-out loss here. This is evidence of limited generalization from eight optimization days, and supports keeping the evaluation result separate from the fitted objective.

| Budget | Strategy | Expected stations ever empty, evaluation | Expected stations ever full, evaluation |
|---:|---|---:|---:|
| Either | No Action | 3.375 | 0.250 |
| 12 | Inventory MILP | 2.750 | 0 |
| 12 | Demand-aware | 1.250 | 0 |
| 20 | Inventory MILP | 2.250 | 0 |
| 20 | Demand-aware | 1.125 | 0 |

These counts sum the per-station probabilities of reaching a bound during the horizon, including the starting state. The full report records each station's probability, separate unmet counts and expected ending stock in both partitions. Fewer exposed stations can coexist with more requests lost at a smaller number of stations.

Both service searches returned `local_optimum`. Budget 12 evaluated 2,245 inventories over 17 iterations, with 405 routing calls. Budget 20 evaluated 4,205 inventories over 20 iterations, with 612 routing calls. The recorded run took about 14.55 and 23.11 seconds respectively, versus roughly 0.006 and 0.010 seconds for the inventory MILP. Runtime is machine-dependent and excludes input preparation and reporting evaluations. Exact runtimes are in the JSON results. No Action requires no planning solve.

The initial moves conserve the same 135 docked bikes in every column below. Capacities are checked using the unchanged snapshot loader. Detailed transfer records and capacities accompany the JSON results.

| Station | No Action | Inventory B=12 | Service B=12 | Inventory B=20 | Service B=20 |
|---|---:|---:|---:|---:|---:|
| Main Street/Albany Street/Technology Square | 2 | 7 | 3 | 7 | 3 |
| Galileo Galilei Way at Main Street | 10 | 9 | 9 | 9 | 7 |
| Center Plaza | 0 | 0 | 1 | 0 | 1 |
| MIT Hayward St at Amherst St | 14 | 13 | 14 | 13 | 14 |
| Harvard St at Greene-Rose Heritage Park | 3 | 3 | 3 | 3 | 6 |
| Mass Ave/Lafayette Square | 9 | 6 | 5 | 6 | 4 |
| Broadway at Kittie Knox Bike Path | 5 | 5 | 4 | 5 | 4 |
| Ames St at Broadway | 7 | 7 | 7 | 7 | 7 |
| MIT Carleton St at Amherst St | 9 | 13 | 9 | 13 | 9 |
| Mass Ave at Albany St | 11 | 11 | 7 | 9 | 7 |
| MIT at Mass Ave / Amherst St | 14 | 14 | 14 | 14 | 12 |
| Lafayette Square at Mass Ave / Main St / Columbia St | 3 | 6 | 5 | 6 | 5 |
| MIT Stata Center at Vassar St / Main St | 21 | 17 | 20 | 17 | 17 |
| One Kendall Square at Hampshire St / Portland St | 2 | 2 | 4 | 2 | 6 |
| Ames St at Main St | 9 | 9 | 8 | 9 | 8 |
| University Park | 1 | 1 | 2 | 3 | 4 |
| MIT Pacific St at Purrington St | 1 | 1 | 6 | 1 | 7 |
| Kendall T | 14 | 11 | 14 | 11 | 14 |

## Interfaces and reproduction

Call `optimize_service(scenario, optimization_paths, initial_plans=(inventory_plan,))`. It returns a `ServiceOptimization` containing the validated `Candidate`, exact `ServiceLoss`, status, message, search counts, elapsed seconds and global-certificate flag. The optimizer itself draws no random paths. Supply a tuple from `Forecast.paths` or draw once with `Forecast.sample(n, seed)`. Reuse the tuple across candidates and keep held-out source windows separate.

Call `validate_rebalancing(scenario, transfers)` to validate the broader physical eligibility rule, and `after_rebalancing(scenario, transfers)` to obtain a scenario for the unchanged simulator. Call `score_plan(scenario, transfers, evaluation_paths)` for separate held-out pickup and return means. Call `simulate(after_rebalancing(...), evaluation_paths)` for station risk distributions. Existing inventory-model callers continue to use their existing `evaluate()` rule.

Run from the repository root in the locked environment. The earlier pilot's local downloads are reused with their recorded hashes. On a fresh checkout, first run `analysis/fetch.py`.

The full suite contains **253 tests**, including 41 service-optimization cases. Tests cover exhaustive small-instance comparison, OD cancellation, boundary and in-transit flows, physical constraints, seeded reproducibility, independent evaluation, degenerate cases, limits and backend failures. The module adds no dependencies.

```powershell
.\.venv\Scripts\python.exe analysis/service_study.py
.\.venv\Scripts\python.exe -m pytest -q
```

The search is deterministic for identical paths, parameters and pinned solver versions. Multiple tied routing plans may vary across numerical-library versions under the established MILP reproducibility policy. Every accepted plan is independently validated and every accepted distance objective is certified by that existing implementation.

Completed trips remain a censored request proxy. Internal arrivals depend on successful simulated departures. External arrivals, already-traveling bikes, fixed usable docks, absent diversion and absent operator moves retain the assumptions of [the coupled simulation](demand.md). Losses and risk reductions here describe simulated requests. The optimization objective's equal loss weights also make canceling a return by losing its pickup a primary tie, so separate losses should always be inspected. A larger chronological sample and prospectively observed states can assess whether these improvements generalize.
