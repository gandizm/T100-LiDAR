"""Short IEEE 1588-2008 UDP/IPv4 E2E compatibility probe for a direct bench link."""

import argparse
from collections import Counter
from contextlib import ExitStack
import ipaddress
import json
from pathlib import Path
import select
import socket
import struct
import time

from capture_target_pair import finish_recording, request


GROUP = "224.0.1.129"
HEADER = struct.Struct("!BBHBBHqI8sHHBb")
SYNC, DELAY_REQ, FOLLOW_UP, DELAY_RESP, ANNOUNCE = 0, 1, 8, 9, 11
EVENT, GENERAL = 319, 320
TYPE_LABEL = {SYNC: "sync", DELAY_REQ: "delay_req", FOLLOW_UP: "follow_up",
              DELAY_RESP: "delay_resp", ANNOUNCE: "announce"}


def stamp(ns):
    second, nano = divmod(ns, 10**9)
    return second.to_bytes(6, "big") + nano.to_bytes(4, "big")


def packet(source, kind, sequence, payload, *, flags=0, interval=0, correction=0):
    control = {SYNC: 0, DELAY_REQ: 1, FOLLOW_UP: 2, DELAY_RESP: 3}.get(kind, 5)
    return HEADER.pack(kind, 2, HEADER.size + len(payload), 0, 0, flags,
                       correction, 0, source, 1, sequence % 65536, control, interval) + payload


def open_port(stack, host, port):
    interface = socket.inet_aton(host)
    listener = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP))
    transmitter = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP))
    # A wildcard sender can choose the primary address even when IP_MULTICAST_IF
    # selects the right adapter. Bind sends to the selected address explicitly.
    for sock, address in ((listener, ""), (transmitter, host)):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((address, port))
        sock.setblocking(False)
    transmitter.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, interface)
    transmitter.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
    transmitter.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
    listener.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(GROUP) + interface)
    return listener, transmitter


def smoke_test(event, general, device, source, seconds, utc_offset, log):
    def emit(sock, udp_port, message, address=GROUP):
        sock.sendto(message, (address, udp_port))
        kind = TYPE_LABEL[message[0]]
        sent[kind] += 1

    def receive(until, active):
        now = time.monotonic()
        while now < until:
            ready, _, _ = select.select((*event, *general), (), (), min(until - now, 0.1))
            for sock in ready:
                data, (address, _) = sock.recvfrom(2048)
                rx_ns = time.time_ns()
                if len(data) < HEADER.size:
                    continue
                kind, version, length, domain, _, flags, correction, _, identity, _, sequence, _, interval = (
                    HEADER.unpack_from(data)
                )
                if version & 0xf != 2 or domain or length != len(data):
                    continue
                label = TYPE_LABEL.get(kind, f"type_{kind}")
                if identity == source:
                    looped[address, label] += 1
                    continue
                incoming[address, label] += 1
                if kind in (ANNOUNCE, SYNC):
                    raise RuntimeError(f"Existing PTP clock detected at {address}; probe stopped")
                if active and kind == DELAY_REQ and address == device and len(data) >= 44:
                    reply = packet(source, DELAY_RESP, sequence,
                                   stamp(rx_ns + utc_offset * 10**9) + data[20:30],
                                   flags=flags & 0x0400, interval=0, correction=correction)
                    emit(general[1], GENERAL, reply, device if flags & 0x0400 else GROUP)
                    exchanges.append({"sequence": sequence, "arrival_utc_ns": rx_ns, "log_interval": interval})
            now = time.monotonic()

    sent, incoming, looped = Counter(), Counter(), Counter()
    exchanges = []
    start = time.monotonic()
    try:
        receive(start + 4, False)
        print(f"Sending bounded PTPv2.0 two-step E2E multicast on {event[1].getsockname()[0]}", flush=True)
        announce = bytes(10) + struct.pack("!hBBBBHB8sHB", utc_offset, 0, 128, 248, 0xfe,
                                           0xffff, 128, source, 0, 0xa0)
        start = time.monotonic()
        for index in range(seconds):
            if index % 2 == 0:
                emit(general[1], GENERAL, packet(source, ANNOUNCE, index // 2, announce, flags=0x000c, interval=1))
            emit(event[1], EVENT, packet(source, SYNC, index, bytes(10), flags=0x0200))
            transmit_ns = time.time_ns()
            emit(general[1], GENERAL, packet(source, FOLLOW_UP, index, stamp(transmit_ns + utc_offset * 10**9)))
            receive(start + index + 1, True)
    finally:
        log.update(sent=dict(sent), local_multicast_loopback={f"{ip} {kind}": count for (ip, kind), count in looped.items()},
                   received={f"{ip} {kind}": count for (ip, kind), count in incoming.items()},
                   delay_exchanges=exchanges)


def bench(output, host, device, mac, viewer, seconds, utc_offset):
    source = mac[:3] + b"\xff\xfe" + mac[3:]
    log = {"host": host, "device": device, "profile": "IEEE 1588-2008 UDPv4 multicast, domain 0, two-step E2E",
           "utc_offset_seconds": utc_offset, "timestamping": "host software", "records": {}}
    output.mkdir(parents=True, exist_ok=False)
    with ExitStack() as stack:
        event = open_port(stack, host, EVENT)
        general = open_port(stack, host, GENERAL)
        before = request(viewer, "/api/fov", {"action": "record", "value": 5})
        log["records"]["before"] = finish_recording(viewer, before, 5, output / "before.pcap")
        capture_duration = min(seconds + 6, 30)
        active = request(viewer, "/api/fov", {"action": "record", "value": capture_duration})
        try:
            smoke_test(event, general, device, source, seconds, utc_offset, log)
        finally:
            (output / "probe.json").write_text(json.dumps(log, indent=2) + "\n", encoding="utf-8")
        log["records"]["during"] = finish_recording(viewer, active, capture_duration, output / "during.pcap")
    after = request(viewer, "/api/fov", {"action": "record", "value": 6})
    log["records"]["after"] = finish_recording(viewer, after, 6, output / "after.pcap")
    (output / "probe.json").write_text(json.dumps(log, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in log.items() if key != "records"}, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--host", required=True, type=ipaddress.IPv4Address)
    parser.add_argument("--device", default="192.168.1.10", type=ipaddress.IPv4Address)
    parser.add_argument("--mac", required=True)
    parser.add_argument("--viewer", default=18766, type=int)
    parser.add_argument("--seconds", default=22, type=int, choices=range(10, 25))
    parser.add_argument("--utc-offset", default=37, type=int)
    args = parser.parse_args()
    mac = bytes.fromhex(args.mac.replace("-", "").replace(":", ""))
    if len(mac) != 6:
        parser.error("--mac requires the wired host adapter's 48-bit MAC")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
        route.connect((str(args.device), EVENT))
        if route.getsockname()[0] != str(args.host):
            parser.error("--host must be the local IPv4 used to route to the device")
    bench(args.output, str(args.host), str(args.device), mac, args.viewer, args.seconds, args.utc_offset)


if __name__ == "__main__":
    main()
