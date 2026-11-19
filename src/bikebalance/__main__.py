import argparse

from .gbfs import SnapshotError, load_snapshot


def main():
    parser = argparse.ArgumentParser(description="Inspect the 18-station Cambridge snapshot.")
    parser.add_argument("--live", action="store_true", help="try live GBFS before using the archive")
    args = parser.parse_args()
    try:
        snapshot = load_snapshot(live=args.live)
    except SnapshotError as exc:
        parser.exit(1, f"No valid snapshot: {exc}\n")
    if snapshot.fallback_reason:
        print(f"Live snapshot rejected: {snapshot.fallback_reason}")
    print(f"Source: {snapshot.source} | information: {snapshot.information_time.isoformat()}"
          f" | status: {snapshot.status_time.isoformat()}")
    print(snapshot.stations.to_string(index=False))


if __name__ == "__main__":
    main()
