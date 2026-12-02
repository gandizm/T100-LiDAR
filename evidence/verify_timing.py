"""Recompute timing statistics from the published packet-header extracts."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
SECOND = 1_000_000_000


def intervals(stamps):
    diffs = [new - old for old, new in zip(stamps, stamps[1:])]
    seconds = [value // SECOND for value in stamps]
    return {
        "backsteps": sum(delta < 0 for delta in diffs),
        "duplicate_values": len(stamps) - len(set(stamps)),
        "step_ns_min_median_max": [min(diffs), median(diffs), max(diffs)],
        "second_boundaries": sum(b == a + 1 for a, b in zip(seconds, seconds[1:])),
        "skipped_seconds": sum(max(0, b - a - 1) for a, b in zip(seconds, seconds[1:])),
    }


def audit(dataset, packets):
    expected_type = {"startup": 0, "ptp": 1, "pps": 2}[dataset]
    windows = {"ptp": (1795709700, 1795709705), "pps": (1796143468, 1796143490)}
    window = windows.get(dataset)
    result = {}
    for stream in ("points", "imu"):
        rows = [(int(r["host_ns"]), int(r["device_ns"]), int(r["sequence"]))
                for r in packets if r["stream"] == stream and int(r["time_type"]) == expected_type]
        if window:
            rows = [row for row in rows if window[0] * SECOND <= row[1] < window[1] * SECOND]
        host, device, seq = zip(*rows)
        result[stream] = {
            "packets": len(rows),
            "time_type": expected_type,
            "device": intervals(device),
            "host": intervals(host),
            "nonconsecutive_sequences": sum((b - a) % 65536 != 1 for a, b in zip(seq, seq[1:])),
        }
    return result


def main():
    sources = json.loads((ROOT / "timestamp-sources.json").read_text(encoding="utf-8"))
    summary = {}
    for item in sources:
        path = ROOT / item["published_file"]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != item["published_sha256"]:
            raise ValueError(f"Checksum mismatch for {path.name}")
        with gzip.open(path, "rt", encoding="ascii", newline="") as stream:
            rows = list(csv.DictReader(stream))
        if len(rows) != item["rows"]:
            raise ValueError(f"Row count differs for {path.name}")
        summary[item["dataset"]] = audit(item["dataset"], rows)
    print(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
