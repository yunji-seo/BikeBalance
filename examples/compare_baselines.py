"""Compare all three strategies on hand-checkable and archived scenarios."""

from bikebalance.baselines import greedy, no_action
from bikebalance.demo import equator_frame, four_station_frame
from bikebalance.evaluate import Transfer, evaluate
from bikebalance.gbfs import load_snapshot
from bikebalance.optimize import optimize
from bikebalance.scenario import Scenario


def show(label, scenario, plan, *, details=True):
    result = evaluate(scenario, plan)
    print(f"{label}: deviation {result.total_deviation}, "
          f"moved {result.bikes_moved}, {result.bike_km:.6f} bike-km")
    if details:
        moves = ", ".join(f"{t.origin}->{t.destination} x {t.bikes}" for t in plan)
        final = ", ".join(f"{s.station_id}={s.final_bikes}" for s in result.stations)
        print(f"  {moves or '(empty)'} | final inventory {final}")


def compare(title, scenario, *, details=True):
    print(title)
    show("No Action", scenario, no_action(scenario), details=details)
    show("Greedy", scenario, greedy(scenario), details=details)
    result = optimize(scenario)
    print(f"Analytical optimum: q*={result.q_star}, D*={result.d_star}")
    for name, stage in [("Stage 1", result.stage1), ("Stage 2", result.stage2)]:
        if stage is None:
            print(f"{name}: skipped")
        else:
            print(f"{name}: status={stage.status}, {stage.message}, fun={stage.fun}, "
                  f"dual bound={stage.mip_dual_bound}, gap={stage.mip_gap}")
            if stage.issue:
                print(f"  {stage.issue}")
    if result.plan is None:
        print("MILP: no validated incumbent")
    else:
        show("MILP", scenario, result.plan.transfers, details=details)
        print(f"Primary optimal={result.primary_optimal}, distance optimal={result.distance_optimal}")


def main():
    three = Scenario.from_frame(equator_frame(["A", "B", "C"], [12, 2, 10], 16, [1, 0, 2]), budget=6)
    four = Scenario.from_frame(four_station_frame(), budget=2)
    compare("Proposal example", three)
    compare("Four-station example", four)
    # Only two complete matchings exist in the four-station example.
    show("Hand-checked optimum", four, (Transfer("A", "Y", 1), Transfer("B", "X", 1)))
    snapshot = load_snapshot()
    for budget in (12, 20):
        compare(f"Cambridge archive {snapshot.status_time.isoformat()}, budget {budget}",
                Scenario.from_frame(snapshot.stations, budget=budget), details=False)


if __name__ == "__main__":
    main()
