"""Fixed chronological comparison of one-hour completed pickup and return counts."""
import json

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.sparse.linalg import lsqr

from pilot import HERE, LOCAL, TZ


def categorical(keys, train):
    """Fit category vocabulary on training rows. Unseen levels get zero contribution."""
    levels = pd.Index(keys[train].unique())
    col = levels.get_indexer(keys)
    rows = np.flatnonzero(col >= 0)
    return sparse.csr_matrix((np.ones(len(rows)), (rows, col[rows])), shape=(len(keys), len(levels)))


def numeric(frame, train):
    """Train-only centering, scaling and imputation, retaining missingness."""
    values = frame.astype(float)
    z = (values - values[train].mean()) / values[train].std().replace(0, 1)
    return sparse.csr_matrix(pd.concat([z.fillna(0), values.isna()], axis=1).to_numpy(float))


def compare(p, train_until="2026-09-14"):
    cutoff = pd.Timestamp("2026-09-14", tz=TZ)
    train = (p.hour_utc < pd.Timestamp(train_until, tz=TZ)).to_numpy()
    test = (p.hour_utc >= cutoff).to_numpy()
    assert not (train & test).any()
    clock = p.hour.astype(str) + "/" + p.weekday.ge(5).astype(str)
    station = categorical(p.station_id, train)
    seasonal = [station, categorical(clock, train), categorical(p.station_id + "/" + clock, train)]
    weather = numeric(p[["tmpf", "sknt", "precip_in", "precip_trace"]], train)
    calendar = numeric(p[["fall_classes_started", "registration_day", "labor_day"]], train)
    prev = p.groupby("station_id")[["seen", "source_time", "last_bikes", "last_free"]].shift()
    fresh = (p.hour_utc - prev.source_time).dt.total_seconds().between(0, 900)
    assert (prev.seen.dropna() < p.loc[prev.seen.notna(), "hour_utc"]).all()
    availability = numeric(prev[["last_bikes", "last_free"]].where(fresh, axis=0), train)
    models = {"station": [station], "station + clock": seasonal,
              "+ weather": seasonal + [weather], "+ MIT dates": seasonal + [calendar],
              "+ prior availability": seasonal + [availability],
              "+ weather and prior availability": seasonal + [weather, availability],
              "all preceding features": seasonal + [weather, calendar, availability]}
    scores = {}
    for name, blocks in models.items():
        x = sparse.hstack(blocks, format="csr")
        scores[name] = {}
        for yname in ["departures", "arrivals"]:
            y = p[yname].to_numpy()
            mean = y[train].mean()
            # Fixed L2 penalty 12; shrink sparse station/time cells towards main effects.
            coef = lsqr(x[train], y[train] - mean, damp=np.sqrt(12), atol=1e-8, btol=1e-8)[0]
            pred = np.maximum(0, mean + x[test] @ coef)
            scores[name][yname] = round(float(np.abs(y[test] - pred).mean()), 4)
    return dict(training_rows=int(train.sum()), test_rows=int(test.sum()),
                test_recent_status_rows=int((test & fresh).sum()), mae=scores)


if __name__ == "__main__":
    panel = pd.read_parquet(LOCAL / "station_hour.parquet").sort_values(["station_id", "hour_utc"])
    result = {"six_week_retrospective": compare(panel),
              "august_trip_labels_only": compare(panel, "2026-09-01")}
    (HERE / "scores.json").write_text(json.dumps(result, indent=2) + "\n")
