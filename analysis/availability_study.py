"""Reproduce the frozen station-level October analysis without changing prior results."""
import hashlib
import json
from pathlib import Path
from time import perf_counter

from bikebalance import availability, availability_validation, gbfs, live_demand
from bikebalance.historical_replay import SOURCES

ROOT = Path(__file__).resolve().parents[1]


def main():
    started = perf_counter()
    archive = availability.load_archive(ROOT/".bikebalance", ROOT/"analysis/raw")
    quality = availability.summarize(archive)
    print("Availability audit complete:", quality["valid_records"], "valid rows", flush=True)
    model = live_demand.load_model(ROOT/".bikebalance", ROOT/"analysis/raw"/live_demand.FILENAME)
    validation = availability_validation.validate(archive, model)
    report = dict(protocol="docs/availability-protocol.md",
        protocol_sha256=hashlib.sha256((ROOT/"docs/availability-protocol.md").read_text(encoding="utf-8").encode()).hexdigest(),
        source=json.loads(SOURCES.read_text(encoding="utf-8"))["202610-blue-bikes-stats.parquet"],
        training_sha256=live_demand.SHA256, whole_file_records=len(archive.rows),
        quality=quality, validation=validation, runtime_seconds=perf_counter()-started)
    # Derived analytical results only; raw station records and individual trips stay untracked.
    path = gbfs.DATA/"availability_results.json"
    path.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps({"runtime_seconds":report["runtime_seconds"], "overall":validation["overall"],
                      "exclusions":validation["exclusions"], "durations":quality["durations"]}, indent=2), flush=True)


if __name__ == "__main__":
    main()
