"""Offline inventory of T100 control evidence in classic PCAPs and protocol examples."""

import argparse
from collections import Counter
import ipaddress
import json
from pathlib import Path
import re
import struct
import sys
import zlib


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "references" / "sdcnm-T100-LiDAR" / "src"))
from t100_lidar.protocol import Frame, ProtocolError


WIRE_EXAMPLE = re.compile(r"(?<![0-9A-Fa-f])55(?:[ \t\\|]+[0-9A-Fa-f]{2}(?![0-9A-Fa-f])){12,}")
PCAP_BYTE_ORDER = {b"\xd4\xc3\xb2\xa1": "<", b"\x4d\x3c\xb2\xa1": "<",
                   b"\xa1\xb2\xc3\xd4": ">", b"\xa1\xb2\x3c\x4d": ">"}


def udp_packet(packet, link):
    if link == 1:
        if len(packet) < 14:
            return None
        start = 14
        protocol = int.from_bytes(packet[12:14], "big")
        while protocol in (0x8100, 0x88a8, 0x9100) and len(packet) >= start + 4:
            protocol = int.from_bytes(packet[start + 2:start + 4], "big")
            start += 4
        if protocol != 0x0800:
            return None
    else:
        start = 0
    ip = packet[start:]
    if len(ip) < 28 or ip[0] >> 4 != 4 or ip[9] != 17 or int.from_bytes(ip[6:8], "big") & 0x3fff:
        return None
    header_size = (ip[0] & 15) * 4
    if header_size < 20 or len(ip) < header_size + 8:
        return None
    source_port, dest_port, length = struct.unpack_from("!HHH", ip, header_size)
    if length < 8 or header_size + length > len(ip):
        return None
    return ip[12:16], ip[16:20], source_port, dest_port, ip[header_size + 8:header_size + length]


def command_details(frame, direction):
    data = {"direction": direction, "command": frame.command, "sequence": frame.sequence,
            "flags": f"0x{frame.flags:02X}", "payload_bytes": len(frame.payload),
            "payload_hex": frame.payload.hex()}
    if direction == "to_device" and frame.command in ("32/12", "32/13") and len(frame.payload) >= 8:
        uid, size = struct.unpack_from("<II", frame.payload)
        data.update(uid=f"0x{uid:08X}", parameter_bytes=size)
    return data


def inspect_capture(path, address, *, include_gps_clock=False):
    counts, time_type, commands, bad_control = Counter(), Counter(), Counter(), 0
    examples = {}
    gps_clock = {}
    with path.open("rb") as capture:
        table = capture.read(24)
        if len(table) != 24 or table[:4] not in PCAP_BYTE_ORDER:
            raise ValueError(f"{path}: unsupported PCAP format")
        endian = PCAP_BYTE_ORDER[table[:4]]
        link = struct.unpack_from(endian + "I", table, 20)[0] & 0xffff
        if link not in (1, 101, 228):
            raise ValueError(f"{path}: unsupported PCAP link type {link}")
        header = struct.Struct(endian + "IIII")
        subsecond_ns = 1 if table[0:4] in (b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d") else 1000
        while record := capture.read(header.size):
            if len(record) != header.size:
                raise ValueError(f"{path}: truncated record header")
            seconds, subseconds, length, _ = header.unpack(record)
            if length > 1 << 22:
                raise ValueError(f"{path}: unexpected record length {length}")
            packet = capture.read(length)
            if len(packet) != length:
                raise ValueError(f"{path}: truncated record data")
            parsed = udp_packet(packet, link)
            if parsed is None:
                continue
            source, destination, source_port, destination_port, payload = parsed
            if address not in (source, destination):
                continue
            direction = "from_device" if source == address else "to_device"
            counts[f"{direction} udp {source_port}>{destination_port}"] += 1
            if direction == "from_device" and len(payload) >= 36 and payload[0] == 1:
                length = int.from_bytes(payload[1:3], "little")
                stream = None
                if length == len(payload) == 1380 and payload[10] == 1:
                    stream = "point"
                if (length == len(payload) == 60 and payload[10] == 0
                        and zlib.crc32(payload[28:]) == int.from_bytes(payload[24:28], "little")):
                    stream = "imu"
                if stream:
                    time_type[f"{stream}_{payload[11]}"] += 1
                    if include_gps_clock and payload[11] == 2:
                        timestamp = int.from_bytes(payload[28:36], "little")
                        difference = timestamp - (seconds * 10**9 + subseconds * subsecond_ns)
                        stats = gps_clock.setdefault(stream, {
                            "first_device_ns": timestamp, "last_device_ns": timestamp,
                            "min_device_minus_capture_ns": difference, "max_device_minus_capture_ns": difference,
                            "backwards": 0, "duplicates": 0,
                        })
                        if time_type[f"{stream}_2"] > 1:
                            step = timestamp - stats["last_device_ns"]
                            stats["backwards"] += step < 0
                            stats["duplicates"] += step == 0
                        stats["last_device_ns"] = timestamp
                        stats["min_device_minus_capture_ns"] = min(stats["min_device_minus_capture_ns"], difference)
                        stats["max_device_minus_capture_ns"] = max(stats["max_device_minus_capture_ns"], difference)
            if payload[:1] == b"\x55":
                try:
                    frame = Frame.decode(payload)
                except ProtocolError:
                    bad_control += 1
                    continue
                key = f"{direction} {frame.command}"
                commands[key] += 1
                if key not in examples:
                    examples[key] = command_details(frame, direction)
    result = {"path": str(path), "link_type": link, "udp_flows": dict(counts), "data_time_types": dict(time_type),
              "commands": dict(commands), "control_examples": examples, "rejected_55_frames": bad_control}
    if include_gps_clock:
        result["gps_clock"] = gps_clock
    return result


def inspect_document(path):
    found = {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        for match in WIRE_EXAMPLE.finditer(line):
            try:
                frame = Frame.decode(bytes.fromhex(re.sub(r"[^0-9A-Fa-f]", "", match[0])))
            except ProtocolError:
                continue
            key = ("reply" if frame.flags & 0x80 else "frame") + f" {frame.command}"
            found.setdefault(key, []).append(line_number)
    return {"path": str(path), "crc_valid_wire_example_lines": found}


def audit(inputs, documents, address):
    scans, aliases, seen = [], {}, {}
    pcaps = [capture for item in inputs for capture in (sorted(item.rglob("*.pcap")) if item.is_dir() else [item])]
    for capture in pcaps:
        stat = capture.stat()
        inode = (stat.st_dev, stat.st_ino) if stat.st_ino else capture.resolve()
        if inode in seen:
            aliases[str(capture)] = seen[inode]
            continue
        seen[inode] = str(capture)
        scans.append(inspect_capture(capture, address.packed))
    aggregate = {}
    for field in ("udp_flows", "data_time_types", "commands"):
        counts = Counter()
        for scan in scans:
            counts.update(scan[field])
        aggregate[field] = dict(counts)
    return {"device": str(address), "pcap_paths": len(pcaps), "distinct_pcaps": len(scans),
            "hardlink_aliases": aliases, "aggregate": aggregate, "captures": scans,
            "document_examples": [inspect_document(p) for p in documents]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", nargs="+", type=Path)
    parser.add_argument("--device", default="192.168.1.10", type=ipaddress.IPv4Address)
    parser.add_argument("--document", action="append", default=[], type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = audit(args.captures, args.document, args.device)
    if args.output is None:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        with args.output.open("x", encoding="utf-8") as out:
            json.dump(result, out, ensure_ascii=False, indent=2)
        print(json.dumps({"pcap_paths": result["pcap_paths"], "distinct_pcaps": result["distinct_pcaps"],
                          **result["aggregate"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
