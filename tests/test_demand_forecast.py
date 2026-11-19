"""Saved forecasts, held-out scoring, partial windows and local calendar boundaries."""
import pandas as pd
import pytest

from bikebalance.forecast import HistoricalDemand, TZ, backtest
from bikebalance.scenario import Scenario, Station
from bikebalance.simulation import simulate


def local(value):
    return pd.Timestamp(value, tz=TZ)


def rides(*rows):
    f = pd.DataFrame(rows, columns=["ride_id", "origin", "destination", "started_at", "ended_at"])
    for col in ("started_at", "ended_at"):
        f[col] = pd.to_datetime(f[col], format="mixed").dt.tz_localize(TZ)
    return f


HISTORY = rides(
    ("1", "A", "B", "2026-08-03 08:20", "2026-08-03 08:35"),
    ("2", "B", "A", "2026-08-04 07:58", "2026-08-04 08:05"),
    ("3", None, "B", "2026-08-04 08:57", "2026-08-04 09:00"),
    ("4", "B", None, "2026-08-04 09:29", "2026-08-04 09:32"),
    ("5", "B", "B", "2026-08-02 08:00", "2026-08-02 08:02"),
    ("future", "A", "B", "2026-08-10 08:00", "2026-08-10 08:05"),
)


def fit(frame=HISTORY):
    return HistoricalDemand(frame, ["C", "B", "A"], train_start=local("2026-08-02"),
                            train_end=local("2026-08-05"), available_at=local("2026-08-06"))


def test_separate_rates_match_completed_endpoints_and_clock():
    model = fit()
    weekday = model.forecast(local("2026-08-10 08:00"))
    assert len(weekday.paths) == 2
    assert weekday.expected.pickups.to_dict() == {"A": .5, "B": 0, "C": 0}
    assert weekday.expected.returns.to_dict() == {"A": .5, "B": .5, "C": 0}
    weekend = model.forecast(local("2026-08-09 08:00"))
    assert weekend.expected.loc["B"].tolist() == [1, 1]
    assert weekend.expected.loc["A"].tolist() == [0, 0]


def test_partial_and_multi_hour_forecast_half_open_boundaries():
    f = fit().forecast(local("2026-08-10 08:30"), 60)
    assert f.expected.loc["B"].tolist() == [.5, 1]
    assert f.expected.loc["A"].tolist() == [0, 0]
    f = fit().forecast(local("2026-08-10 08:00"), 120)
    assert f.expected.loc["B"].tolist() == [.5, 1]
    assert fit().forecast(local("2026-08-10 08:00"), 5).expected.to_numpy().sum() == 0


def test_scenario_reproducibility_shuffle_and_future_rows():
    a = fit().forecast(local("2026-08-10 08:00"))
    b = fit(HISTORY.iloc[:-1].sample(frac=1, random_state=7)).forecast("2026-08-10T12:00:00Z")
    pd.testing.assert_frame_equal(a.expected, b.expected)
    assert a.paths == b.paths
    paths = a.sample(32, 1125)
    assert paths == b.sample(32, 1125)
    assert paths != b.sample(32, 1126)
    s = Scenario(tuple(Station(k, 0, 2, 1, 0, 0) for k in "ABC"), 0)
    pd.testing.assert_frame_equal(simulate(s, paths).runs, simulate(s, b.sample(32, 1125)).runs)


def test_model_excludes_outcomes_not_completed_by_training_cutoff():
    extra = rides(("late", "A", "B", "2026-08-04 08:20", "2026-08-05 00:00"))
    t = fit(pd.concat([HISTORY, extra], ignore_index=True))
    assert t.forecast(local("2026-08-10 08:00")).paths == fit().forecast(local("2026-08-10 08:00")).paths
    pd.testing.assert_frame_equal(t.hourly_average, fit().hourly_average)


def test_path_retains_internal_trip_with_both_events_outside_window():
    t = fit(rides(("long", "A", "B", "2026-08-03 07:50", "2026-08-03 10:05")))
    f = t.forecast(local("2026-08-10 08:00"))
    assert f.expected.to_numpy().sum() == 0
    assert len(f.paths[0].journeys) == 1
    assert f.paths[0].journeys[0].pickup_ms < 0 < f.paths[0].horizon_ms < f.paths[0].journeys[0].return_ms


def test_matching_a_friday_window_crossing_into_saturday_requires_both_day_types():
    model = HistoricalDemand(HISTORY, ["A", "B"], train_start=local("2026-08-01"),
                             train_end=local("2026-08-10"), available_at=local("2026-08-10"))
    f = model.forecast(local("2026-08-14 23:30"), 90)
    assert list(f.historical_starts) == [local("2026-08-07 23:30")]


def test_chronological_scoring_and_station_average():
    model = fit()
    a, b, c = map(local, ("2026-08-10 08:00", "2026-08-10 09:00", "2026-08-10 10:00"))
    grid = pd.MultiIndex.from_product([[a, b], model.ids], names=["hour_utc", "station_id"])
    labels = pd.DataFrame({"departures": 0, "arrivals": 0}, index=grid).reset_index()
    def score(frame):
        return backtest(model, frame, validation_start=a, test_start=b, stop=c).set_index(["split", "model"])
    result = score(labels)
    assert result.station_hours.eq(3).all()
    assert result.loc[("validation", "station_clock"), "pickup_mae"] == pytest.approx(.5/3)
    assert result.loc[("test", "station_clock"), "return_mae"] == pytest.approx(.5/3)
    assert result.loc[("test", "station_average"), "pickup_mae"] == pytest.approx(4/72/3)
    labels.loc[labels.hour_utc.eq(b), "departures"] = 10
    pd.testing.assert_frame_equal(result.loc["validation"], score(labels).loc["validation"])
    with pytest.raises(ValueError, match="scoring grid"):
        score(labels.iloc[1:])
    with pytest.raises(ValueError, match="cutoffs"):
        backtest(model, labels, validation_start=b, test_start=a, stop=c)


def test_dst_fall_back_counts_both_real_hours():
    f = rides(("x", "A", None, "2026-10-31 01:00", "2026-10-31 01:10"))
    model = HistoricalDemand(f, ["A"], train_start=local("2026-10-31"), train_end=local("2026-11-02"),
                             available_at=local("2026-11-03"))
    windows = model.forecast(local("2026-11-07 01:00")).historical_starts
    assert len(windows) == 3 and len(set(windows)) == 3


@pytest.mark.parametrize("issue,minutes", [("2026-08-10 08:00", 60), (local("2026-08-05"), 60),
                                           (local("2026-08-10"), 0), (local("2026-08-10"), 1.5),
                                           (local("2026-08-10"), 6*24*60)])
def test_invalid_forecast_requests(issue, minutes):
    with pytest.raises(ValueError):
        fit().forecast(issue, minutes)


def test_invalid_ride_input_and_sampling():
    with pytest.raises(ValueError, match="ride ID"):
        fit(pd.concat([HISTORY, HISTORY.iloc[:1]]))
    with pytest.raises(ValueError, match="endpoints"):
        fit(HISTORY.assign(origin="unknown"))
    f = fit().forecast(local("2026-08-10"))
    for n, seed in ((0, 1), (1, -1), (True, 0)):
        with pytest.raises(ValueError):
            f.sample(n, seed)
