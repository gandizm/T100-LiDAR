"""Record a short, fixed-position T100 scan-mode comparison with raw UDP payloads."""

import argparse
from collections import Counter
import json
from pathlib import Path
import selectors
import socket
import struct
import sys
import time


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "references" / "sdcnm-T100-LiDAR" / "src"))
from t100_lidar.client import Client
from t100_lidar.recording import PcapWriter


POINT_PORT = 60001
IMU_PORT = 60003


class Capture:
    def __init__(self, selector, source, host):
        self.selector = selector
        self.source = source
        self.host = host
        self.latest_point_ns = None

    def receive(self, seconds, writer=None):
        end = time.monotonic() + seconds
        counts = Counter()
        while (remaining := end - time.monotonic()) > 0:
            for key, _ in self.selector.select(remaining):
                for _ in range(32):
                    try:
                        payload, peer = key.fileobj.recvfrom(65535)
                    except BlockingIOError:
                        break
                    if peer[0] != self.source:
                        continue
                    counts[key.data] += 1
                    if key.data == POINT_PORT and len(payload) == 1380:
                        self.latest_point_ns = struct.unpack_from("<Q", payload, 28)[0]
                    if writer is not None:
                        writer.write(payload, peer, (self.host, key.data))
        return counts

    def record(self, path, seconds):
        writer = PcapWriter(path)
        start = time.monotonic()
        try:
            counts = self.receive(seconds, writer)
        finally:
            writer.close()
        elapsed = time.monotonic() - start
        summary = {"file": path.name, "seconds": elapsed, "point_packets": counts[POINT_PORT],
                   "imu_packets": counts[IMU_PORT], "point_pps": counts[POINT_PORT] / elapsed}
        print(json.dumps(summary), flush=True)
        return summary


def read_mode(control):
    return {"target": control.target_state(), "roi_en": control.read("roi_en")}


def restore_boot(control, capture, result):
    before_ns = capture.latest_point_ns
    print("Requesting reboot and waiting for boot cadence", flush=True)
    try:
        control.reboot()
        result["reboot_ack"] = True
    except (OSError, ValueError, RuntimeError) as error:
        result["reboot_ack"] = str(error)
    clock_reset = False
    for _ in range(35):
        counts = capture.receive(1)
        after_ns = capture.latest_point_ns
        if before_ns is not None and after_ns is not None and after_ns + 500_000_000 < before_ns:
            clock_reset = True
        if counts[POINT_PORT] < 2500 or counts[IMU_PORT] < 150:
            continue
        try:
            mode = read_mode(control)
        except (OSError, ValueError, RuntimeError) as error:
            result["last_read_error"] = str(error)
            continue
        if mode == {"target": 2, "roi_en": 0} and (clock_reset or (before_ns is None and result["reboot_ack"] is True)):
            result.update(restored_mode=mode, clock_reset=clock_reset)
            return
    result["clock_reset"] = clock_reset
    raise RuntimeError("Could not confirm that the boot mode was restored")


def isolate_controls(args, run, control, capture):
    baseline_mode = {"target": 2, "roi_en": 0}
    initial = run["control"]["initial"] = read_mode(control)
    if initial["roi_en"] != 0:
        raise RuntimeError("Leave the existing custom ROI untouched; this comparison requires the boot ROI")
    initial_counts = capture.receive(1)
    if initial == baseline_mode and initial_counts[POINT_PORT] < 1600:
        raise RuntimeError("Point stream too weak to run the comparison")
    if initial != baseline_mode or initial_counts[POINT_PORT] < 2500:
        restore_boot(control, capture, run["control"].setdefault("prepare_boot", {}))
    baseline = capture.record(args.output / "boot.pcap", args.seconds)
    run["captures"]["boot"] = baseline
    if baseline["point_pps"] < 2500 or baseline["imu_packets"] < args.seconds * 150:
        raise RuntimeError("Unstable boot baseline; no control was changed")

    for name, target in (("roi_only", 2), ("target_only", 1)):
        result = run["control"][name] = {"before": read_mode(control)}
        if result["before"] != baseline_mode:
            raise RuntimeError(f"Unexpected state before {name}: {result['before']}")
        try:
            print(f"Testing {name}", flush=True)
            if name == "roi_only":
                result["write"] = {"roi_en": control.write("roi_en", 0)}
            else:
                control.set_target(1)
                result["write"] = {"target": 1}
            result["after_write"] = read_mode(control)
            if result["after_write"] != {"target": target, "roi_en": 0}:
                raise RuntimeError(f"Unexpected state after {name}: {result['after_write']}")
            capture.receive(1.5)
            run["captures"][name] = capture.record(args.output / (name + ".pcap"), args.seconds)
            result["after_capture"] = read_mode(control)
        finally:
            restore_boot(control, capture, result.setdefault("restore", {}))
    run["captures"]["restored"] = capture.record(args.output / "restored.pcap", args.seconds)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--source", default="192.168.1.10")
    parser.add_argument("--host", default="192.168.1.20")
    parser.add_argument("--seconds", type=int, choices=range(3, 11), default=7)
    comparison = parser.add_mutually_exclusive_group(required=True)
    comparison.add_argument("--compare", action="store_true", help="enable full scan once, then request software reboot")
    comparison.add_argument("--isolate", action="store_true", help="test ROI=0 and target=1 separately, rebooting in between")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    run = {"device": args.source, "host": args.host, "captures": {}, "control": {}}
    sockets = []
    try:
        with selectors.DefaultSelector() as selector, Client(args.source, timeout=2) as control:
            for port in (POINT_PORT, IMU_PORT):
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sockets.append(sock)
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8 << 20)
                sock.bind((args.host, port))
                sock.setblocking(False)
                selector.register(sock, selectors.EVENT_READ, port)
            capture = Capture(selector, args.source, args.host)
            if args.isolate:
                isolate_controls(args, run, control, capture)
                return
            initial_target, initial_roi = control.target_state(), control.read("roi_en")
            run["control"]["initial"] = {"target": initial_target, "roi_en": initial_roi}
            if initial_target != 2 or initial_roi != 0:
                raise RuntimeError(f"Initial state is not the expected boot state: {run['control']['initial']}")
            if capture.receive(1)[POINT_PORT] < 2500:
                raise RuntimeError("Boot-mode point stream not confirmed in preflight")
            print("Recording fixed-pose boot baseline", flush=True)
            baseline = run["captures"]["boot"] = capture.record(args.output / "boot.pcap", args.seconds)
            if baseline["point_pps"] < 2500 or baseline["imu_packets"] < args.seconds * 150:
                raise RuntimeError("Baseline stream interrupted; full scan was not enabled")

            try:
                print("Enabling full scan for one short recording", flush=True)
                control.write("roi_en", 0)
                control.set_target(1)
                run["control"]["full_target"] = control.target_state()
                if run["control"]["full_target"] != 1:
                    raise RuntimeError("Full scan target readback did not match")
                for _ in range(3):
                    settled = capture.receive(1)
                    if 1600 <= settled[POINT_PORT] <= 2500 and settled[IMU_PORT] >= 150:
                        break
                else:
                    raise RuntimeError("Full scan packet cadence did not settle")
                run["captures"]["full"] = capture.record(args.output / "full.pcap", args.seconds)
            finally:
                print("Requesting boot-mode restoration by software reboot", flush=True)
                try:
                    control.reboot()
                    run["control"]["reboot_ack"] = True
                except (OSError, ValueError, RuntimeError) as error:
                    run["control"]["reboot_ack"] = str(error)
                    print(f"Reboot acknowledgement: {error}", flush=True)
                for _ in range(24):
                    steady = capture.receive(1)
                    if steady[POINT_PORT] >= 2500 and steady[IMU_PORT] >= 150:
                        run["control"]["restored_target"] = control.target_state()
                        if run["control"]["restored_target"] == 2:
                            run["captures"]["restored"] = capture.record(args.output / "restored.pcap", args.seconds)
                            break
                else:
                    print("Boot cadence was not confirmed within 24 seconds", flush=True)
    finally:
        for sock in sockets:
            sock.close()
        (args.output / "capture.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
