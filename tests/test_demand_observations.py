"""An irregular observation check scores point states only on eligible pairs."""
from pathlib import Path

import pandas as pd

from bikebalance.forecast import DemandPath, Forecast, Journey


def test_check_excludes_stale_and_missing_and_clips_to_provider_time(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "analysis"))
    from demand_study import observation_check

    issue = pd.Timestamp("2026-09-14T12:00Z")
    rows = []
    for key in ("A", "stale", "missing", "capacity-change"):
        # Source time is distinct from collector time. Only A qualifies.
        for prior in (True, False):
            source = issue + pd.Timedelta(minutes=-3 if prior else 20)
            if prior and key == "stale":
                source -= pd.Timedelta(minutes=20)
            if not prior and key == "missing":
                source = pd.NaT
            bikes = int(prior)
            cap = 3 if not prior and key == "capacity-change" else 2
            rows.append(dict(station_id=key, hour_utc=issue-pd.Timedelta(hours=int(prior)),
                             seen=source+pd.Timedelta(seconds=10), source_time=source,
                             last_bikes=bikes, last_free=cap-bikes, directory_lat=0, directory_lon=0))
    class Fixed:
        def forecast(self, time):
            assert time == issue
            path = DemandPath(3600000, (Journey("A", None, 1200000, 1201000),
                                       Journey(None, "A", 0, 1205000)))
            return Forecast(time, ("A",), (time-pd.Timedelta(days=7),), (path,), pd.DataFrame())
    result = observation_check(pd.DataFrame(rows), Fixed(), issue, issue+pd.Timedelta(hours=1))
    assert (result["candidate_pairs"], result["eligible_pairs"]) == (4, 1)
    assert result["results"]["empty"] == dict(observed=1, predicted=1, brier=0, persistence_brier=1)
