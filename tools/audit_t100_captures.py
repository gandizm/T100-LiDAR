"""Offline inventory of T100 control evidence in classic PCAPs and protocol examples."""

import argparse
import binascii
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
from t100_lidar.protocol import Frame, ProtocolError, decode_status


WIRE_EXAMPLE = re.compile(r"(?<![0-9A-Fa-f])55(?:[ \t\\|]+[0-9A-Fa-f]{2}(?![0-9A-Fa-f])){12,}")
PCAP_BYTE_ORDER = {b"\xd4\xc3\xb2\xa1": "<", b"\x4d\x3c\xb2\xa1": "<",
                   b"\xa1\xb2\xc3\xd4": ">", b"\xa1\xb2\x3c\x4d": ">"}


def ethernet_payload(packet):
    if len(packet) < 14:
        return None, b""
    start = 14
    protocol = int.from_bytes(packet[12:14], "big")
    while protocol in (0x8100, 0x88a8, 0x9100) and len(packet) >= start + 4:
        protocol = int.from_bytes(packet[start + 2:start + 4], "big")
        start += 4
    return protocol, packet[start:]


def udp_packet(packet, link):
    if link == 1:
        protocol, ip = ethernet_payload(packet)
        if protocol != 0x0800:
            return None
    else:
        ip = packet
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


def count_ptp(counts, transport, payload):
    if len(payload) < 34 or (payload[1] & 15) != 2:
        return
    if not 34 <= int.from_bytes(payload[2:4], "big") <= len(payload):
        return
    names = {0: "Sync", 1: "Delay_Req", 2: "Pdelay_Req", 3: "Pdelay_Resp", 8: "Follow_Up",
             9: "Delay_Resp", 10: "Pdelay_Resp_Follow_Up", 11: "Announce"}
    kind = payload[0] & 15
    clock_port = payload[20:30].hex()
    counts[f"{transport} v2.{payload[1] >> 4} domain={payload[4]} profile={payload[0] >> 4} "
           f"sourcePortIdentity={clock_port} {names.get(kind, hex(kind))}"] += 1


def state_push_fields(payload):
    if len(payload) < 4:
        raise ProtocolError("short state push")
    count = int.from_bytes(payload[:2], "little")
    offset = 4
    fields = {}
    for _ in range(count):
        if offset + 6 > len(payload):
            raise ProtocolError("truncated state key")
        key, size = struct.unpack_from("<IH", payload, offset)
        offset += 6
        if key in fields or offset + size > len(payload):
            raise ProtocolError("duplicate or truncated state value")
        fields[key] = payload[offset:offset + size]
        offset += size
    if offset != len(payload):
        raise ProtocolError("unexpected state push tail")
    return fields


def state_push_sample(frame, capture_ns):
    fields = state_push_fields(frame.payload)
    return {"capture_ns": capture_ns, "sequence": frame.sequence, "sender": frame.sender,
            "receiver": frame.receiver, "flags": frame.flags, "payload_hex": frame.payload.hex(),
            "fields_hex": {f"0x{k:08x}": fields[k].hex() for k in
                           (3, 4, 0x80000000) if k in fields}}


def state_push_pairs(samples):
    """Identify the observed dual-destination broadcasts while preserving every input frame."""
    pairs = []
    for i, (first, second) in enumerate(zip(samples, samples[1:])):
        delta_ns = second["capture_ns"] - first["capture_ns"]
        if (first["sender"] == second["sender"] == 0xad and
                first["flags"] == second["flags"] == 0 and
                {first["receiver"], second["receiver"]} == {0x28, 0x92} and
                (second["sequence"] - first["sequence"]) % 65536 == 1 and
                first["payload_hex"] == second["payload_hex"] and 0 <= delta_ns <= 5_000_000):
            if not pairs or pairs[-1]["second_index"] < i:
                pairs.append({"first_index": i, "second_index": i + 1, "separation_ns": delta_ns})
    return pairs


def retail_command(payload):
    if len(payload) < 24 or payload[:2] != b"\xaa\0":
        raise ProtocolError("invalid Livox command header")
    length, sequence, command, kind, sender = struct.unpack_from("<HIHBB", payload, 2)
    header_crc, data_crc = struct.unpack_from("<HI", payload, 18)
    body = payload[24:]
    if (length != len(payload) or header_crc != binascii.crc_hqx(payload[:18], 0xffff)
            or data_crc != zlib.crc32(body)):
        raise ProtocolError("invalid Livox command length or checksum")
    return sequence, command, kind, sender, body


def sync_status_sample(payload, capture_ns, sequence):
    fields = decode_status(payload)
    keys = (0x0019, 0x001a, 0x8002, 0x8006, 0x8009, 0x800a, 0x800b, 0x800c, 0x800e, 0x8011)
    sample = {"capture_ns": capture_ns, "sequence": sequence,
              "fields_hex": {f"0x{k:04x}": fields[k].hex() for k in keys if k in fields}}
    for key, name, size in ((0x8006, "actual_work_state", 1), (0x8009, "device_time_ns", 8), (0x800a, "last_sync_ns", 8),
                            (0x800b, "device_minus_source_ns", 8), (0x800c, "time_source", 1)):
        value = fields.get(key, b"")
        if len(value) == size:
            sample[name] = int.from_bytes(value, "little", signed=key == 0x800b)
    hms = fields.get(0x8011, b"")
    if len(hms) == 32:
        sample["hms_codes"] = [f"0x{word:08x}" for word in struct.unpack("<8I", hms) if word]
    return sample


def inspect_capture(path, address, *, include_gps_clock=False, model="agras"):
    counts, time_type, commands, bad_control = Counter(), Counter(), Counter(), 0
    examples = {}
    gps_clock = {}
    sync_status = []
    state_pushes = []
    time_references = []
    pending_references = {}
    ptp = Counter()
    if model not in ("agras", "mid360"):
        raise ValueError(f"unsupported model {model}")
    retail = model == "mid360"
    packet_version = 0 if retail else 1
    bad_retail = 0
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
            capture_ns = seconds * 10**9 + subseconds * subsecond_ns
            if length > 1 << 22:
                raise ValueError(f"{path}: unexpected record length {length}")
            packet = capture.read(length)
            if len(packet) != length:
                raise ValueError(f"{path}: truncated record data")
            if include_gps_clock and link == 1:
                ether_type, body = ethernet_payload(packet)
                if ether_type == 0x88f7:
                    count_ptp(ptp, "Ethernet", body)
                    continue
            parsed = udp_packet(packet, link)
            if parsed is None:
                continue
            source, destination, source_port, destination_port, payload = parsed
            if include_gps_clock and destination_port in (319, 320):
                count_ptp(ptp, "UDPv4", payload)
            if address not in (source, destination):
                continue
            direction = "from_device" if source == address else "to_device"
            counts[f"{direction} udp {source_port}>{destination_port}"] += 1
            if direction == "from_device" and len(payload) >= 36 and payload[0] == packet_version:
                length = int.from_bytes(payload[1:3], "little")
                points = int.from_bytes(payload[5:7], "little")
                stream = None
                if retail:
                    record_size = {1: 14, 2: 8, 3: 10}.get(payload[10])
                    if points == 96 and record_size and length == len(payload) == 36 + points * record_size:
                        checksum = int.from_bytes(payload[24:28], "little")
                        if checksum == 0 or checksum == zlib.crc32(payload[28:]):
                            stream = "point"
                elif length == len(payload) == 1380 and payload[10] == 1:
                    stream = "point"
                if (length == len(payload) == 60 and payload[10] == 0 and (not retail or points == 1)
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
            if retail and payload[:1] == b"\xaa":
                try:
                    seq, cmd, kind, sender, body = retail_command(payload)
                except ProtocolError:
                    bad_retail += 1
                    continue
                key = f"{direction} 0x{cmd:04X}"
                commands[key] += 1
                if include_gps_clock and cmd == 0x0102 and direction == "from_device" and kind == 0 and sender == 1:
                    try:
                        sync_status.append(sync_status_sample(body, capture_ns, seq))
                    except ProtocolError:
                        bad_retail += 1
                        continue
                if include_gps_clock and cmd == 0x0202:
                    item = {"command": "0x0202", "sequence": seq, "direction": direction, "kind": kind,
                            "sender_type": sender, "capture_ns": seconds * 10**9 + subseconds * subsecond_ns,
                            "payload_hex": body.hex()}
                    route = (source, source_port, destination, destination_port, seq)
                    if direction == "to_device" and kind == 0 and sender == 0 and len(body) == 9:
                        item["timestamp_type"], item["pps_rising_edge_ns"] = struct.unpack("<BQ", body)
                        pending_references[route] = len(time_references)
                    elif direction == "from_device" and kind == 1 and sender == 1 and len(body) == 1:
                        item["return_code"] = body[0]
                        item["matching_request_index"] = pending_references.pop(
                            (destination, destination_port, source, source_port, seq), None)
                    time_references.append(item)
            if not retail and payload[:1] == b"\x55":
                try:
                    frame = Frame.decode(payload)
                except ProtocolError:
                    bad_control += 1
                    continue
                key = f"{direction} {frame.command}"
                commands[key] += 1
                if include_gps_clock and frame.command == "01/02" and direction == "from_device":
                    try:
                        sync_status.append(sync_status_sample(frame.payload, capture_ns, frame.sequence))
                    except ProtocolError:
                        bad_control += 1
                        continue
                if include_gps_clock and frame.command == "32/57" and direction == "from_device":
                    try:
                        state_pushes.append(state_push_sample(frame, capture_ns))
                    except ProtocolError:
                        bad_control += 1
                        continue
                if include_gps_clock and frame.command == "00/68":
                    item = command_details(frame, direction)
                    item.update(capture_ns=seconds * 10**9 + subseconds * subsecond_ns,
                                sender=frame.sender, receiver=frame.receiver)
                    route = (source, source_port, destination, destination_port, frame.sender, frame.receiver, frame.sequence)
                    if not frame.flags & 0x80:
                        pending_references[route] = len(time_references)
                        if len(frame.payload) == 9:
                            item["candidate_channel"], item["candidate_timestamp_us"] = struct.unpack("<BQ", frame.payload)
                    else:
                        reverse = (destination, destination_port, source, source_port, frame.receiver, frame.sender, frame.sequence)
                        item["matching_request_index"] = pending_references.pop(reverse, None)
                    time_references.append(item)
                if key not in examples:
                    examples[key] = command_details(frame, direction)
    result = {"path": str(path), "link_type": link, "udp_flows": dict(counts), "data_time_types": dict(time_type),
              "commands": dict(commands), "control_examples": examples, "rejected_55_frames": bad_control}
    if include_gps_clock:
        result["gps_clock"] = gps_clock
        result["sync_status"] = sync_status
        result["state_pushes"] = state_pushes
        result["state_push_pairs"] = state_push_pairs(state_pushes)
        result["time_reference_frames"] = time_references
        result["ethernet_headers_available"] = link == 1
        result["ptp_messages_on_segment"] = dict(ptp)
    if retail:
        result["model"] = model
        result["rejected_aa_frames"] = bad_retail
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


def audit(inputs, documents, address, *, sync=False, model="agras"):
    scans, aliases, seen = [], {}, {}
    pcaps = [capture for item in inputs for capture in (sorted(item.rglob("*.pcap")) if item.is_dir() else [item])]
    for capture in pcaps:
        stat = capture.stat()
        inode = (stat.st_dev, stat.st_ino) if stat.st_ino else capture.resolve()
        if inode in seen:
            aliases[str(capture)] = seen[inode]
            continue
        seen[inode] = str(capture)
        scans.append(inspect_capture(capture, address.packed, include_gps_clock=sync, model=model))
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
    parser.add_argument("--model", choices=("agras", "mid360"), default="agras",
                        help="decode Agras DUML or ordinary MID-360 Livox capture format")
    parser.add_argument("--document", action="append", default=[], type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--sync", action="store_true", help="include time-source pushes, GPS clocks and 00/68 exchanges")
    args = parser.parse_args()
    result = audit(args.captures, args.document, args.device, sync=args.sync, model=args.model)
    if args.output is None:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        with args.output.open("x", encoding="utf-8") as out:
            json.dump(result, out, ensure_ascii=False, indent=2)
        print(json.dumps({"pcap_paths": result["pcap_paths"], "distinct_pcaps": result["distinct_pcaps"],
                          **result["aggregate"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
