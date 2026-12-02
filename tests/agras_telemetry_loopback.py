"""Verify Agras telemetry through a real ROS node and an isolated loopback UDP peer."""
import os
import signal
import socket
import struct
import subprocess
import tempfile
import time
from pathlib import Path

import rclpy
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus
from sensor_msgs.msg import Temperature


def crc(data, initial, polynomial):
    value = initial
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = (value >> 1) ^ (polynomial if value & 1 else 0)
    return value


def frame(receiver, sequence, flags, command_set, command_id, payload):
    prefix = struct.pack("<BH", 0x55, 0x400 | (13 + len(payload)))
    header = prefix + struct.pack("<BBBHBBB", crc(prefix, 0x77, 0x8c), 0xad, receiver,
                                  sequence, flags, command_set, command_id)
    body = header + payload
    return body + struct.pack("<H", crc(body, 0x3692, 0x8408))


def status_payload(pairs, work_state=False):
    payload = struct.pack("<HH", len(pairs), 0)
    for key, value in pairs:
        payload += struct.pack("<IH" if work_state else "<HH", key, len(value)) + value
    return payload


def exercise(udp, node, passive):
    statuses, temperatures = [], []
    def receive(msg):
        statuses.extend(s for s in msg.status if s.name == "Agras telemetry")
    ds = node.create_subscription(DiagnosticArray, "/diagnostics", receive, 10)
    ts = node.create_subscription(Temperature, "/agras/temperature", temperatures.append, 10)
    peer = None
    read_count = 0

    def spin_until(condition, timeout):
        nonlocal read_count, peer
        end = time.monotonic() + timeout
        while not condition():
            if time.monotonic() >= end:
                raise AssertionError(f"Timeout after {timeout}s: {len(statuses)} diagnostics, {read_count} reads")
            try:
                data, peer = udp.recvfrom(2048)
            except BlockingIOError:
                pass
            else:
                assert not passive, "Passive driver sent a control request"
                seq = struct.unpack_from("<H", data, 6)[0]
                if data[9:11] == bytes([0x32, 0x12]):
                    uid, size = struct.unpack_from("<II", data, 11)
                    value = {7: b"BENCH-ONLY".ljust(14, b"\0"), 0x10021: b"\x01",
                             0x10020: b"\x00", 0x10014: b"\x01"}[uid]
                    assert len(value) == size
                    udp.sendto(frame(0x28, seq, 0x80, 0x32, 0x12,
                                     struct.pack("<BII", 0, uid, size) + value), peer)
                    continue
                assert data[9:11] == bytes([0x32, 0x51]), data.hex()
                key = struct.unpack_from("<I", data, 13)[0]
                assert key in (3, 0x80000000)
                if read_count == 0:
                    work = status_payload([(0x80000000, b"\x02")], True)
                    udp.sendto(frame(0x92, 0, 0, 0x32, 0x57, work), peer)
                reply = struct.pack("<BIHIHB", 0, 0, 1, key, 1, 1)
                udp.sendto(frame(0x28, seq, 0x80, 0x32, 0x51, reply), peer)
                read_count += 1
            rclpy.spin_once(node, timeout_sec=.015)

    def fields():
        return {kv.key: kv.value for kv in statuses[-1].values} if statuses else {}

    try:
        spin_until(lambda: bool(statuses) and (passive or read_count > 0), 12)
        assert statuses[-1].hardware_id == "127.0.0.2"
        if passive:
            spin_until(lambda: len(statuses) >= 2, 4)
            assert statuses[-1].level == DiagnosticStatus.STALE
            assert "core_temperature_c" not in fields() and not temperatures and read_count == 0
            return
        spin_until(lambda: fields().get("actual_work_state") == "2", 3)

        items = [(0x8002, bytes((26, 1, 1, 46))), (0x8006, b"\x01"),
                 (0x8007, struct.pack("<i", -1234)), (0x800c, b"\x02"),
                 (0x8000, b"BENCH-ONLY".ljust(16, b"\0")), (0x800b, struct.pack("<q", -303))]
        udp.sendto(frame(0x4d, 1, 0, 1, 2, status_payload(items)), peer)
        work = status_payload([(3, b"\x01"), (4, b"\x00"), (0x80000000, b"\x06")], True)
        udp.sendto(frame(0x28, 2, 0, 0x32, 0x57, work), peer)
        spin_until(lambda: bool(temperatures) and fields().get("actual_work_state") == "6", 4)
        assert temperatures[-1].header.frame_id == "livox_frame" and temperatures[-1].temperature == -12.34
        assert fields()["app_version"] == "26.01.01.46" and fields()["serial"] == "BENCH-ONLY"
        assert fields()["status_work_state"] == fields()["target_work_state"] == "1"
        assert fields()["time_sync_type"] == "2" and fields()["time_offset_ns"] == "-303"
        assert statuses[-1].level == DiagnosticStatus.OK

        # A duplicate TLV in a CRC-valid packet, truncated TLVs and a damaged wire CRC
        # must not refresh stale readings or generate extra temperature observations.
        bad = frame(0x4d, 3, 0, 1, 2, status_payload(items + [items[2]]))
        udp.sendto(bad, peer)
        udp.sendto(frame(0x4d, 4, 0, 1, 2, status_payload(items)[:-1]), peer)
        good = frame(0x4d, 5, 0, 1, 2, status_payload(items))
        udp.sendto(good[:-1] + bytes([good[-1] ^ 0xff]), peer)
        spin_until(lambda: statuses[-1].level == DiagnosticStatus.STALE, 9)
        assert len(temperatures) == 1 and float(fields()["status_age_s"]) >= 6
        assert "core_temperature_c" not in fields() and "actual_work_state" not in fields()
        assert fields()["target_work_state"] == "1"
        print(f"{read_count} read-only state queries; valid, corrupt and stale pushes checked")
    finally:
        node.destroy_subscription(ds)
        node.destroy_subscription(ts)


def main():
    os.environ.update(ROS_LOCALHOST_ONLY="1")
    os.environ.setdefault("ROS_DOMAIN_ID", str(40 + os.getpid() % 70))
    with tempfile.TemporaryDirectory() as temp, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
        os.environ["ROS_LOG_DIR"] = temp
        udp.bind(("127.0.0.2", 60000))
        udp.setblocking(False)
        rclpy.init()
        node = rclpy.create_node("agras_telemetry_observer")
        try:
            for passive in (False, True):
                cmd = ["ros2", "launch", "livox_ros_driver2", "msg_MID360_launch.py",
                       "device_ip:=127.0.0.2", "bind_ip:=127.0.0.1", "unlock_360:=false",
                       f"passive:={str(passive).lower()}"]
                log = Path(temp) / f"launch-{passive}.log"
                with log.open("w") as output:
                    proc = subprocess.Popen(cmd, stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
                    try:
                        exercise(udp, node, passive)
                    finally:
                        if proc.poll() is None:
                            proc.send_signal(signal.SIGINT)
                        try:
                            proc.wait(timeout=12)
                        except subprocess.TimeoutExpired:
                            os.killpg(proc.pid, signal.SIGKILL)
                            proc.wait()
                            raise
                assert proc.returncode == 0 and "process has finished cleanly" in log.read_text(), log.read_text()
        finally:
            node.destroy_node()
            rclpy.shutdown()


if __name__ == "__main__":
    main()
