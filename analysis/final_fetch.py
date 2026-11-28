"""Fetch the prespecified untouched month; pin bytes before evaluating outcomes."""
import json
from datetime import datetime, timezone

import requests

from fetch import HERE, RAW, digest


def main():
    RAW.mkdir(exist_ok=True)
    manifest = HERE / "final_inputs.json"
    records = json.loads(manifest.read_text()) if manifest.exists() else {}
    sources = {
        "202610-bluebikes-tripdata.zip": "https://s3.amazonaws.com/hubway-data/202610-bluebikes-tripdata.zip",
        "202610-blue-bikes-stats.parquet": "https://data.citybik.es/dumps/by-network/2026/202610-blue-bikes-stats.parquet",
    }
    # Once pinned, use the exact published filename/URL on every subsequent run.
    if records:
        if "202610-bluebikes-tripdata.csv" in records:
            sources.pop("202610-bluebikes-tripdata.zip")
        sources.update({name: record["url"] for name, record in records.items()})
    for name, url in sources.items():
        path = RAW / name
        if not path.exists():
            with requests.get(url, stream=True, timeout=(20, 120)) as response:
                # Recent operator releases have used either ZIP or CSV.
                if response.status_code == 404 and name.endswith(".zip") and not records:
                    name, url = name[:-4] + ".csv", url[:-4] + ".csv"
                    path = RAW / name
                    response.close()
                    response = requests.get(url, stream=True, timeout=(20, 120))
                response.raise_for_status()
                temporary = path.with_suffix(".part")
                with temporary.open("wb") as stream:
                    for chunk in response.iter_content(1024 * 1024):
                        stream.write(chunk)
                temporary.replace(path)
                metadata = records.get(name, dict(url=url, retrieved_utc=datetime.now(timezone.utc).isoformat(),
                                last_modified=response.headers.get("Last-Modified")))
        else:
            metadata = records.get(name, {"url": url})
        record = {**metadata, "bytes": path.stat().st_size, "sha256": digest(path)}
        if name in records and record["sha256"] != records[name]["sha256"]:
            raise ValueError(f"Source revision: {name}")
        records[name] = record
        manifest.write_text(json.dumps(records, indent=2) + "\n")
        print(name, record["bytes"], record["sha256"], flush=True)


if __name__ == "__main__":
    main()
