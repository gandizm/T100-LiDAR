"""Capture 2 → 1 → 2 with a fixed ROI through the running local T100 viewer."""

import argparse
import json
import os
from pathlib import Path
import shutil
import time
from urllib.request import Request, urlopen


def request(port, path, body=None):
    origin = f"http://127.0.0.1:{port}"
    data = None if body is None else json.dumps(body).encode()
    with urlopen(Request(origin + path, data=data, headers={
        "Origin": origin, "Content-Type": "application/json"
    }), timeout=8) as response:
        return json.load(response)


def finish_recording(port, started, seconds, destination):
    deadline = time.monotonic() + seconds + 10
    while time.monotonic() < deadline:
        time.sleep(0.25)
        result = request(port, "/api/record")
        if not result["recording"] and result["path"] == started["path"]:
            break
    else:
        raise RuntimeError("Recording did not finish")
    if result.get("error") or not result["point_packets"] or not result["imu_packets"]:
        raise RuntimeError(f"Incomplete recording: {result}")
    raw = Path(result["path"])
    try:
        os.link(raw, destination)
    except OSError:
        shutil.copyfile(raw, destination)
    return result


def capture(port, output, seconds):
    def status():
        return request(port, "/api/device")

    initial = status()
    parameters = initial["parameters"]
    roi = {key: value for key, value in parameters.items() if key.startswith("roi_")}
    profile = initial["telemetry"]["scan_profile"]
    if initial["target"] not in (1, 2) or profile not in ("full", "boot"):
        raise RuntimeError("Need an active point stream and a readable target state")
    run = {"initial_target": initial["target"], "roi": roi, "profile": profile, "captures": []}
    output.mkdir(parents=True, exist_ok=False)
    try:
        for label, desired in (("state_2_before", 2), ("state_1", 1), ("state_2_after", 2)):
            previous = status()
            if previous["target"] != desired:
                request(port, "/api/fov", {"action": "target", "value": desired})
                time.sleep(1.5)
            before = status()
            if before["target"] != desired or before["telemetry"]["scan_profile"] != profile:
                raise RuntimeError(f"{label}: unexpected target or point packet profile")
            if any(before["parameters"].get(key) != value for key, value in roi.items()):
                raise RuntimeError(f"{label}: ROI changed")
            print(f"Recording {label} for {seconds}s", flush=True)
            started = request(port, "/api/fov", {"action": "record", "value": seconds})
            result = finish_recording(port, started, seconds, output / f"{label}.pcap")
            after = status()
            run["captures"].append({
                "label": label, "target": desired, "seconds": seconds, **result,
                "before": before["telemetry"]["sequence"], "after": after["telemetry"]["sequence"],
                "pattern_mode": before["parameters"]["pattern_mode"],
            })
            if (after["target"] != desired or after["telemetry"]["scan_profile"] != profile
                    or any(after["parameters"].get(key) != value for key, value in roi.items())):
                raise RuntimeError(f"{label}: controls changed during capture")
    finally:
        try:
            if status()["target"] != initial["target"]:
                request(port, "/api/fov", {"action": "target", "value": initial["target"]})
            restored = status()
            run["restored_target"] = restored["target"]
            run["restored_profile"] = restored["telemetry"]["scan_profile"]
            if (restored["target"] != initial["target"] or restored["telemetry"]["scan_profile"] != profile
                    or any(restored["parameters"].get(key) != value for key, value in roi.items())):
                raise RuntimeError("Original target state and ROI could not be confirmed")
        finally:
            (output / "capture.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--port", type=int, default=18766)
    parser.add_argument("--seconds", type=int, choices=range(3, 31), default=8)
    args = parser.parse_args()
    capture(args.port, args.output, args.seconds)


if __name__ == "__main__":
    main()
