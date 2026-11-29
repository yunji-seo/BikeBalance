# Final readiness and instructor-feedback checklist

Updated November 28, 2026 after the independent audit of `final-dashboard-polish` at `bec769f463a9df1e0a89ac4bb86cd38c0da223c7`. Current work is on `independent-final-audit`; the completed source branch and `main` are preserved. The [audit report](final-audit.md) is the current verification authority; earlier milestone counts are historical records.

**Recommendation: GO for submission of the corrected audit revision, with the final video still to be recorded and submitted.** No unresolved Critical or High defect was identified in the examined scope. This is readiness for a bounded educational project, not certification of operational transportation benefit.

## Original assignment and proposal

The original course Term Project text, proposal script, development plan and instructor feedback were recovered from the project context and read directly. The proposal concerned 15–20 Cambridge stations, editable floor-half usable-capacity targets, a movement budget, lexicographic balance/distance optimization, deterministic Greedy and a visual comparison. Forecasting and routing were originally excluded. Later feedback requested an integrated demand scenario, broader held-out evaluation and observed-availability checks; the forecasting extension addresses that feedback. Truck routing remains outside scope. The assignment permits changes from the proposal and prioritizes completion and refinement.

The course requires a completed working project, GitHub source/build inputs, a README explaining purpose, installation, operation, design and resources, and a concise final demonstration. The owner's requested duration is approximately 3:30, covering the problem, technology, code, working behavior, strongest results and important limits, rather than every feature.

## Grading criteria

| Original grading dimension | Status | Concrete evidence |
|---|---|---|
| Scope, complexity and sophistication | Complete | Exact two-stage inventory MILP; linked-trip simulation; local service search; live data, strict replay and empirical state validation. No new algorithms added during audit. |
| Design and technical quality | Complete | Immutable scenarios; independent physical validators; numerical solver guards; separate ingestion, forecasting, planning, scoring and presentation. Audit corrected capacity admission and reproducibility defects. |
| Functionality and reliability | Verified | Fresh CPython 3.12 environment, complete tests, examples, actual dashboard across six workspaces, zero-budget and changed-input checks; controlled failure tests. [Verification](final-audit.md#verification) |
| User experience | Complete | Grouped navigation, progress/error/retry states, plan invalidation, map keys, provenance labels and horizontal tables. Desktop and compact browser inspection; dense tables favor desktop. |
| Documentation and reproducibility | Complete | README, pinned dependencies/sources, runnable studies, aggregate artifacts, attribution and current audit. Original evidence preserved separately from corrected replay. |
| Presentation | Prepared; owner delivery pending | [210-second walkthrough](final-demo.md) covers problem, stack, code, live behavior, numerical example, reversal and limits. Recording/upload remain owner actions. |
| Effort and craftsmanship | Complete | Live Planning, Historical Replay, Observed Availability and UI/UX milestones; independent reproduction and correction of a defect missed by 378 prior tests. |

## Instructor feedback

| Feedback from proposal or midpoint | Response and evidence |
|---|---|
| John: verify capacity/live fields | GBFS checks freshness, IDs, stock/service flags and usable versus nominal capacity. Live feed accepted all 18 stations during audit. Historical stability now uses the time a change is first observed. |
| John/Abel: hand-checkable optimum, binding/unreachable targets, zero budget, already balanced | Four-station 6-versus-10 result; analytic movement bound; exhaustive tiny cases and edge tests. Browser zero-budget plans conserve stock and move zero bikes. |
| Abel: precise Greedy and common limits | Deterministic nearest admissible pair, documented ties, donor/receiver and budget limits; same attainable balance as MILP, potentially worse distance. |
| Abel: reproducibility under solver ties | Feasibility/objectives independently evaluated; identical transfer ordering is not promised across solver versions. |
| John: distinguish balance/service and solver guarantees | Both metrics and their tradeoff shown; local service optimum is not called globally optimal; uncertified inventory results are not labeled proven. |
| Midpoint: integrate demand before interface expansion | Saved comparison includes two budgets, station forecast/stock, maps and four policies; still available offline. |
| Midpoint: show different balance/service moves | B=12 deviation 55→65 and simulated loss 1.50→1.25, with more distance. Explicitly a selected illustration, not representative evidence. |
| Midpoint: preserve linked return cancellation | Failed internal pickup cancels return; boundary/traveling/undocked ledger tests retained. Production simulator unchanged by audit. |
| John: preserve and investigate larger-budget reversal | B=20 evaluation 1.625 versus inventory 1.50 remains visible; sensitivity artifacts reproduced unchanged. |
| John: more held-out periods and uncertainty | October 28 dates × three clocks, August-only planning, date-cluster bootstrap; all five worse budget-period cases retained. Fixed-stock assumption disclosed. |
| Midpoint: compare observed availability | Earlier 468-pair diagnostic retained; stricter 58-pair check, persistence benchmark, duration sensitivity and unknown time shown. No observed failed-rider counts claimed. |
| John: explain operational assumptions and keep modularity | Pre-horizon moves; distance proxy; operator moves/diversion/latent demand absent. Domain validation remains independent of views. |

## Completed milestones

| Milestone | Final state |
|---|---|
| Live Planning | Current 18-station admission, August model, dynamic four-policy generation, zero budget, independent checks, timestamps, persistent errors and invalidation. Archive fallback cannot masquerade as a live plan. [Details](live-planning.md) |
| Historical Replay | As-of observations, strict quality rules, exact subsequent trip path, four corrected eligible dates in one fixed four-station subset. Full-network eligibility zero. Superseded seven-date evidence retained. [Results](historical-replay.md) |
| Observed Availability | 93,779 valid records, unknown time, conditional duration sensitivity and 58 stringent point-state comparisons; selected sample and uncertainty limits prominent. [Details](observed-availability.md) |
| UI/UX polish | Six workspaces, grouped discovery, terminology, maps, progress and retry guidance. October 14 screenshot explicitly superseded. [Milestone](ui-polish.md) |
| Independent audit | Code review, clean install, actual UI, numerical reproduction, capacity-timing fix, source-pin protection, standalone-study fix and current documentation. [Report](final-audit.md) |

## Handoff boundaries

Submit or merge the audited branch deliberately; `main` is not silently updated. Saved comparisons and tests work offline after installation. First historical/live model use depends on verified external downloads. Freshness is checked on interaction, with no continuous polling. Verification used Windows/CPython 3.12; macOS/Linux and public hosting were not independently exercised.

The owner needs to record/rehearse the 3:30 video, confirm the GitHub revision used for grading and submit the links/video. No further feature implementation is recommended. Seasonal validity, latent demand, operator interventions and global service optimality remain research limitations, not completed empirical claims.
