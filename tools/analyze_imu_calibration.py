"""Analyze a stationary MID-360 Agras IMU PCAP without connecting to the radar."""

import argparse
from collections import Counter
import hashlib
import ipaddress
import json
from pathlib import Path
import struct

from audit_t100_captures import PCAP_BYTE_ORDER, udp_packet
from gyro_calibration import estimate_calibration
from t100_lidar.protocol import ProtocolError, decode_data


def analyze_capture(path, source):
    samples = []
    frames = Counter()
    timing = Counter()
    previous = None
    with path.open("rb") as capture:
        file_header = capture.read(24)
        endian = PCAP_BYTE_ORDER.get(file_header[:4])
        if len(file_header) != 24 or endian is None:
            raise ValueError("unsupported classic PCAP header")
        header = struct.Struct(endian + "IIII")
        link = struct.unpack_from(endian + "I", file_header, 20)[0] & 0xffff
        if link not in (1, 101, 228):
            raise ValueError(f"unsupported PCAP link type {link}")
        while record := capture.read(header.size):
            if len(record) != header.size:
                raise ValueError("truncated PCAP record header")
            _, _, length, _ = header.unpack(record)
            if length > 1 << 22:
                raise ValueError("unexpected PCAP record length")
            packet = capture.read(length)
            if len(packet) != length:
                raise ValueError("truncated PCAP record data")
            udp = udp_packet(packet, link)
            if udp is None or udp[0] != source.packed or udp[3] != 60003:
                continue
            try:
                frame = decode_data(udp[4])
            except ProtocolError:
                frames["invalid"] += 1
                continue
            if frame.kind != "imu":
                continue
            timing[frame.time_type] += 1
            if previous is not None:
                seq_delta = (frame.sequence - previous.sequence) & 0xffff
                if seq_delta == 0:
                    frames["duplicate_sequence"] += 1
                elif seq_delta < 0x8000:
                    frames["missing_sequence"] += seq_delta - 1
                else:
                    frames["backwards_sequence"] += 1
                frames["identical_neighbor_measurement"] += (
                    frame.gyro == previous.gyro and frame.acceleration == previous.acceleration)
            previous = frame
            samples.append((frame.timestamp_ns, frame.acceleration, frame.gyro))
    with path.open("rb") as capture:
        digest = hashlib.file_digest(capture, "sha256").hexdigest()
    return {"path": str(path), "pcap_sha256": digest, "device": str(source), "time_type_counts": dict(timing),
            "packet_checks": dict(frames), "calibration": estimate_calibration(samples)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path, nargs="+")
    parser.add_argument("--device", type=ipaddress.IPv4Address, default="192.168.1.10")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    reports = [analyze_capture(path, args.device) for path in args.captures]
    output = json.dumps(reports, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.json_out:
        args.json_out.write_text(output, encoding="utf-8")
    else:
        print(output, end="")


if __name__ == "__main__":
    main()
