"""Control the RP2040 fixture over USB and record the local viewer's raw timing data."""

import argparse
from datetime import datetime, timezone
import ipaddress
import json
import math
from pathlib import Path
import time

import serial
from serial.tools import list_ports

from audit_t100_captures import inspect_capture
from capture_target_pair import finish_recording, request


def find_port(explicit):
    if explicit:
        return explicit
    candidates = [p.device for p in list_ports.comports() if p.vid == 0x2e8a]
    if len(candidates) != 1:
        raise RuntimeError(f"Expected exactly one Raspberry Pi USB serial device, found {candidates}")
    return candidates[0]


def write(serial_port, command):
    serial_port.write((command + "\n").encode("ascii"))
    serial_port.flush()


def lines_until(serial_port, seconds, terminal, log):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        line = serial_port.readline().decode("ascii", errors="replace").strip()
        if line:
            log.append({"host_utc_ns": time.time_ns(), "text": line})
            if line.startswith("ERR "):
                raise RuntimeError(line)
            if line.startswith(terminal):
                return line
    raise RuntimeError(f"No reply matching {terminal!r} from {serial_port.port}")


def fixture_identity(serial_port, log):
    write(serial_port, "PING")
    reply = lines_until(serial_port, 3, "T100-PPS/1 RP2040", log)
    if not reply.endswith(" IDLE"):
        raise RuntimeError(f"Fixture is already running: {reply}")
    return reply


def clock_summary(path, device):
    capture = inspect_capture(path, device.packed, include_gps_clock=True)
    return {"time_types": capture["data_time_types"], "gps_clock": capture["gps_clock"]}


def edge_summary(log, first_utc, seconds):
    edges = [tuple(map(int, row["text"].split()[1:])) for row in log if row["text"].startswith("EDGE ")]
    if [epoch for epoch, _ in edges] != list(range(first_utc, first_utc + seconds)):
        raise RuntimeError(f"Expected {seconds} consecutive Pico edge reports, got {edges}")
    periods_us = [(end[1] - start[1]) % (1 << 32) for start, end in zip(edges, edges[1:])]
    if any(abs(period - 1_000_000) > 1000 for period in periods_us):
        raise RuntimeError(f"Pico timer periods deviate from 1 second: {periods_us}")
    return {"count": len(edges), "periods_us": periods_us}


def observe_input(connection, log, command="OBSERVE"):
    write(connection, command)
    _, samples, high, transitions = lines_until(connection, 4, "OBS ", log).split()
    return {"samples": int(samples), "high": int(high), "transitions": int(transitions)}


def rmc_summary(log, first_utc, edge_count, fault):
    sent = []
    for row in log:
        if not row["text"].startswith("RMC "):
            continue
        _, epoch, delay_us, sentence = row["text"].split(maxsplit=3)
        payload, checksum = sentence[1:].split("*")
        actual = 0
        for value in payload.encode("ascii"):
            actual ^= value
        fields = payload.split(",")
        utc = datetime.strptime(fields[9] + fields[1], "%d%m%y%H%M%S.%f").replace(tzinfo=timezone.utc)
        if sentence[0] != "$" or fields[0] != "GPRMC" or fields[2] != "A" or actual != int(checksum, 16):
            raise RuntimeError(f"Invalid RMC: {sentence}")
        if int(utc.timestamp()) != int(epoch):
            raise RuntimeError(f"RMC UTC does not match the Pico pulse label: {sentence}")
        sent.append((int(epoch), int(delay_us)))
    expected_count = len(sent) if fault else edge_count
    if len(sent) > edge_count or [epoch for epoch, _ in sent] != list(range(first_utc, first_utc + expected_count)):
        raise RuntimeError(f"Unexpected RMC labels: {sent}")
    return {"count": len(sent), "delays_after_pps_us": [delay for _, delay in sent]}


def trace_input(connection, command):
    log = []
    write(connection, command)
    _, length, start_level, count, truncated = lines_until(connection, 4, "TRACE ", log).split()
    lines_until(connection, 12, "TRACE_DONE", log)
    edges = [list(map(int, row["text"].split()[1:])) for row in log if row["text"].startswith("T ")]
    if len(edges) != int(count):
        raise RuntimeError(f"Expected {count} GPIO edges, received {len(edges)}")
    return {"capture_ms": int(length), "initial_level": int(start_level),
            "truncated": bool(int(truncated)), "edges_us_level": edges}


def bench(port, viewer, device, output, mode, seconds):
    output.mkdir(parents=True, exist_ok=False)
    log = {"port": port, "mode": mode, "device": str(device), "records": {}, "serial": []}
    try:
        with serial.Serial(port, 115200, timeout=0.2, write_timeout=2) as connection:
            log["fixture"] = fixture_identity(connection, log["serial"])
            if mode in ("WEAK", "DIRECT", "GPS"):
                capability = "GPS-GUARD" if mode == "GPS" else mode
                if f" {capability} " not in log["fixture"]:
                    raise RuntimeError(f"The Pico firmware does not support {mode}")
                log["input_before"] = observe_input(connection, log["serial"])
                unstable_pps = log["input_before"]["high"] or log["input_before"]["transitions"]
                if unstable_pps and mode == "GPS" and " PPS-BIAS " in log["fixture"]:
                    biased_input = trace_input(connection, "TRACE_DOWN")
                    log["pps_with_weak_pull_down"] = biased_input
                    unstable_pps = biased_input["initial_level"] or biased_input["edges_us_level"]
                if unstable_pps:
                    raise RuntimeError("GP2 was not steadily low during the PPS input check")
                if mode == "GPS":
                    log["gps_input_before"] = observe_input(connection, log["serial"], "OBSERVE GPS")
                    if log["gps_input_before"]["transitions"]:
                        raise RuntimeError("GP4 showed activity with its pulls disabled")
            baseline = request(viewer, "/api/fov", {"action": "record", "value": 4})
            finish_recording(viewer, baseline, 4, output / "before.pcap")
            log["records"]["before"] = clock_summary(output / "before.pcap", device)
            if set(log["records"]["before"]["time_types"]) != {"point_0", "imu_0"}:
                raise RuntimeError("The LiDAR baseline must use its startup clock on both streams")
            duration = seconds + 5
            active = request(viewer, "/api/fov", {"action": "record", "value": duration})
            now = time.time()
            first_utc = math.ceil(now) + 1
            delay_ms = round((first_utc - now) * 1000)
            log["issued"] = {"first_utc_unix": first_utc, "fixture_delay_ms": delay_ms}
            try:
                write(connection, f"RUN {mode} {seconds} {delay_ms} {first_utc}")
                lines_until(connection, 3, "OK RUN", log["serial"])
                lines_until(connection, seconds + 5, "DONE", log["serial"])
            except (Exception, KeyboardInterrupt):
                try:
                    write(connection, "STOP")
                except serial.SerialException:
                    pass
                raise
            else:
                write(connection, "STOP")
                lines_until(connection, 2, "OK STOP", log["serial"])
            finish_recording(viewer, active, duration, output / "during.pcap")
            log["records"]["during"] = clock_summary(output / "during.pcap", device)
            recovery = request(viewer, "/api/fov", {"action": "record", "value": 4})
            finish_recording(viewer, recovery, 4, output / "after.pcap")
            log["records"]["after"] = clock_summary(output / "after.pcap", device)
            faults = [row["text"] for row in log["serial"] if row["text"].startswith("FAULT ")]
            reported_edges = sum(row["text"].startswith("EDGE ") for row in log["serial"])
            log["edges"] = edge_summary(log["serial"], first_utc, reported_edges if faults else seconds)
            if faults:
                log["faults"] = faults
            if mode == "GPS":
                log["rmc"] = rmc_summary(log["serial"], first_utc, reported_edges, bool(faults))
            if mode == "WEAK":
                levels = [
                    tuple(map(int, row["text"].split()[1:]))
                    for row in log["serial"] if row["text"].startswith("LEVEL ")
                ]
                if [epoch for epoch, _, _ in levels] != list(range(first_utc, first_utc + seconds)):
                    raise RuntimeError("Missing Pico input-level readings")
                log["levels"] = {
                    "requested_edges": len(levels), "low_to_high": sum(low and high for _, low, high in levels),
                }
    finally:
        (output / "fixture_probe.json").write_text(json.dumps(log, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in log.items() if key != "serial"}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="Pico USB serial port; default is auto-detection")
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--run", choices=("PPS", "GPS", "WEAK", "DIRECT"),
                           help="emit a finite pulse train; DIRECT uses lowest drive with GPIO readback")
    operation.add_argument("--observe", action="store_true", help="sample GP2 without driving it")
    operation.add_argument("--trace", type=Path, help="save GP2 transition times without enabling the driver")
    parser.add_argument("--viewer", type=int, default=18766)
    parser.add_argument("--device", type=ipaddress.IPv4Address, default="192.168.1.10")
    parser.add_argument("--seconds", type=int, choices=range(1, 21), default=10)
    parser.add_argument("--output", type=Path, help="new directory for raw captures and GPIO-run log")
    args = parser.parse_args()
    if args.run and args.output is None:
        parser.error("--run requires --output")
    port = find_port(args.port)
    if args.run:
        bench(port, args.viewer, args.device, args.output, args.run, args.seconds)
    else:
        with serial.Serial(port, 115200, timeout=0.2, write_timeout=2) as connection:
            log = []
            identity = fixture_identity(connection, log)
            if args.trace:
                if " TRACE " not in identity:
                    raise RuntimeError("The Pico firmware does not support edge tracing")
                records = {key: trace_input(connection, command) for key, command in
                           (("no_pull", "TRACE"), ("weak_pull_down", "TRACE_DOWN"))}
                args.trace.write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
                print(json.dumps({key: {**trace, "edges_us_level": len(trace["edges_us_level"])}
                                  for key, trace in records.items()}, indent=2))
            elif args.observe:
                print(json.dumps(observe_input(connection, log)))
            else:
                print(f"{port} {identity}")


if __name__ == "__main__":
    main()
