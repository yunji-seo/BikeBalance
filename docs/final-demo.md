# Final demonstration — 3 minutes 30 seconds

This is a 210-second recording plan, approximately 400 spoken words with time for clicks. Emphasize a working product, one clear optimization result, the engineering behind it, and honest validation. Rehearse once at normal speaking speed; do not read table headings aloud.

## Prepare before recording

Launch with the README command. Use a desktop window and readable text. Prepare the four-station example at budget 2, the saved demand comparison at budget 12, and `simulation.py` at the canceled-return branch and final ledger. Prepare Live Planning's August model and refresh stock just before recording. Load historical/availability sources in advance. Do not include download waits or installation in the video. If the feed is unavailable, show its explicit failure state briefly and continue with the archived example, identifying it as archived.

## Timed screen sequence and narration

| Time | Screen/action | Suggested narration |
|---|---|---|
| 0:00–0:20 | Cambridge map; title/name overlay | “BikeBalance is a planning tool for 18 Bluebikes stations near MIT. With a limited number of bikes to move, should we prioritize balanced inventories, shorter transfers, or expected rider service? This Python application makes those tradeoffs visible and independently checks every proposed plan.” |
| 0:20–0:50 | Four-station example, budget 2; comparison and schematic | “Here is a result we can verify by hand. Greedy sends each next bike along the nearest available pair. Both active plans reach the targets, but Greedy uses ten bike-kilometers and the MILP uses six. SciPy and HiGHS first certify the best balance, then minimize distance at that balance. The dashboard uses Streamlit and Plotly.” |
| 0:50–1:15 | Live Planning; refresh and generate budget 12; map | “Live Planning validates all eighteen current inventories and their timestamps before generating four strategies. The forecast uses earlier August trip windows matched to the current clock and day type. Changing the budget clears old results. The map shows hypothetical pre-horizon transfers; these service estimates are fitted simulations, not measured improvements.” |
| 1:15–1:50 | Saved Demand-aware comparison, budget 12, then 20 | “Every strategy sees the same held-out September paths. At budget twelve, demand-aware search reduces simulated losses from one-point-five to one-point-two-five, while worsening target balance and increasing movement. At twenty, it becomes worse than the inventory plan: one-point-six-two-five versus one-point-five. I preserve that reversal because fitting the forecast better does not guarantee better evaluation.” |
| 1:50–2:15 | Editor: `simulation.py`, then module tree | “The core engineering decision is linked-trip accounting. If a pickup fails, its internal return is canceled; otherwise the simulator would create a bike elsewhere. A ledger accounts for station stock, bikes traveling, external flows and undocked returns. Scenario definitions, optimization, independent feasibility checks, simulation and presentation are separate modules.” |
| 2:15–2:40 | Broader October validation in saved comparison | “The separate October study covers twenty-eight dates and three clocks, with August-only planning. Mean simulated losses improve by about four-point-eight and seven requests per hour at the two budgets. Five budget-period outcomes are worse. These use a fixed archived starting stock, so they are counterfactual results, not evidence of prevented rider failures.” |
| 2:40–3:10 | Historical Replay coverage, then Observed Availability model validation | “No full-network historical state meets the quality rules. Only four dates for a fixed four-station subset survive the audit, and demand-aware plans tie the inventory policy there. Separately, fifty-eight eligible observed-state comparisons give inventory error of one-point-seven-three bikes versus persistence's one-point-eight-six, but uncertainty includes no improvement. Missing observation time remains unknown.” |
| 3:10–3:30 | README/audit report, then map | “The repository includes locked dependencies, source hashes, tests and reproducible experiments. The service search is local, bike-kilometers are not truck routes, and completed trips hide unmet demand and operator activity. BikeBalance delivers a working, testable comparison with transparent limits. The final audit and all unfavorable findings are available alongside the code.” |

## Recording guardrails

- Keep the selected September example, broader fixed-stock October study, corrected four-date replay and 58-pair empirical check distinct.
- Do not use the superseded October 14 screenshot as a current eligible replay. Do not call the service search globally optimal.
- Show one readable result per screen. Cuts between prepared workspaces are appropriate; never imply a saved calculation is a fresh live result.
- Backup material outside the 3:30 cut: zero budget, target editing, scenario download/reload, full uncertainty tables and the preserved seven-date analysis.

The owner still needs to record narration/screen footage and submit the video. No additional experiment is needed for this walkthrough.
