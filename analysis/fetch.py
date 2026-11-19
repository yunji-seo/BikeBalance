"""Download published pilot inputs once. Retain exact bytes and verify pinned hashes."""
import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode

import requests

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
MANIFEST = HERE / "inputs.json"
MONTHS = ("202608", "202609")
URLS = {}
for month in MONTHS:
    extension = "zip" if month == "202608" else "csv"
    trip_file = f"{month}-bluebikes-tripdata.{extension}"
    URLS[trip_file] = f"https://s3.amazonaws.com/hubway-data/{trip_file}"
    status_file = f"{month}-blue-bikes-stats.parquet"
    URLS[status_file] = f"https://data.citybik.es/dumps/by-network/2026/{status_file}"

URLS["weather.csv"] = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?" + urlencode({
    "network": "MA_ASOS", "station": "BOS", "data": ["tmpf", "sknt", "p01i"],
    "year1": 2026, "month1": 8, "day1": 1, "year2": 2026, "month2": 10,
    "day2": 1, "tz": "Etc/UTC", "format": "onlycomma", "missing": "M",
    "trace": "T", "report_type": 3,
}, doseq=True)
URLS["cambridge-check.json"] = "https://data.cambridgema.gov/resource/bdjh-g8un.json?" + urlencode({
    "$select": "start_station_id,count(*) as rides",
    "$where": "started_at >= '2026-09-14T00:00:00' AND started_at < '2026-09-15T00:00:00' AND start_station_location='Cambridge'",
    "$group": "start_station_id", "$order": "start_station_id",
    "$limit": 5000,
})


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def main():
    RAW.mkdir(exist_ok=True)
    pinned = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    records = {}
    for name, url in URLS.items():
        path = RAW / name
        if not path.exists():
            tmp = path.with_suffix(".part")
            with requests.get(url, stream=True, timeout=(20, 120)) as response:
                response.raise_for_status()
                with tmp.open("wb") as file:
                    for chunk in response.iter_content(1024 * 1024):
                        file.write(chunk)
            tmp.replace(path)
        records[name] = dict(url=url, bytes=path.stat().st_size, sha256=digest(path))
        print(name, records[name]["bytes"], flush=True)
        if pinned and pinned.get(name) != records[name]:
            raise ValueError(f"Source revision: {name}. Review before rebuilding.")
    if not pinned:
        MANIFEST.write_text(json.dumps(records, indent=2) + "\n")


if __name__ == "__main__":
    main()
