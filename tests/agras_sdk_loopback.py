"""Replay a bench-style Agras peer against the installed SDK2 and ROS entry points."""
import argparse
import datetime
import math
import os
import socket
import struct
import subprocess
import tempfile
import time
from pathlib import Path

from agras_loopback import packet
from agras_telemetry_loopback import crc, frame, status_payload

LIDAR = "127.0.0.2"
STREAM_DEST = "127.0.0.4"


class Device:
    def __init__(self, udp):
        self.udp = udp
        self.state = 2
        self.resume = 0
        self.peer = None
        self.writes = []
        self.reports = []
        self.stream_queries = 0
        self.data = {
            7: b"BENCH-SDK2-001",
            0x10014: b"\x01", 0x10020: b"\0", 0x10021: b"\x01", 0x10023: b"\x01",
            0x1001b: bytes([5, 1, 168, 192]), 0x1001c: struct.pack("<H", 56301),
            0x1001d: bytes([5, 1, 168, 192]), 0x1001e: struct.pack("<H", 56401),
            0x70004: struct.pack("<fff", 0.001, 0.002, 0.003),
            0x70005: struct.pack("<fff", 0.01, 0.02, 0.03),
        }
        self.data.update({uid: struct.pack("<i", 0) for uid in range(0x10024, 0x1002d)})

    def receive(self, data, peer):
        assert data[:1] == b"\x55" and crc(data[:-2], 0x3692, 0x8408) == int.from_bytes(data[-2:], "little")
        self.peer = peer
        seq = int.from_bytes(data[6:8], "little")
        key = tuple(data[9:11])
        payload = data[11:-2]
        if time.monotonic() < self.resume:
            return
        if key == (0x32, 0x51):
            uid = struct.unpack("<HI", payload)[1]
            assert uid in (3, 0x80000000)
            reply = struct.pack("<BIHIHB", 0, 0, 1, uid, 1, self.state)
        elif key == (0x32, 0x50):
            self.state = payload[-1]
            assert self.state in (1, 2)
            reply = bytes(5)
        elif key == (0x32, 0x12):
            uid, size = struct.unpack("<II", payload)
            reply = struct.pack("<BII", 0, uid, size) + self.data[uid]
        elif key == (0x32, 0x42):
            count, *uids = struct.unpack("<H4I", payload)
            assert count == 4 and uids == list(range(0x1001b, 0x1001f))
            reply = struct.pack("<BIH", 0, 0, count)
            for uid in reversed(uids):
                value = self.data[uid]
                reply += struct.pack("<IH", uid, len(value)) + value
            self.stream_queries += 1
        elif key == (0x32, 0x13):
            uid, size = struct.unpack_from("<II", payload)
            assert uid in self.data and len(self.data[uid]) == size
            self.data[uid] = payload[8:]
            self.writes.append(uid)
            reply = b"\0"
        elif key == (0x00, 0x68):
            self.reports.append(struct.unpack("<BQ", payload))
            return
        elif key == (0x00, 0x0b):
            assert not payload
            reply = b"\0"
            self.state = 2
            self.data[0x10023] = b"\x01"
            self.resume = time.monotonic() + 3
        elif key == (0x00, 0x01):
            assert not payload
            reply = bytes.fromhex("000041473930314c443130000000000000000363121a2e01011a00000000")
        else:
            raise AssertionError(f"Unexpected command {key}")
        self.udp.sendto(frame(0x28, seq, 0x80, *key, reply), peer)

    def push(self):
        if self.peer and self.stream_queries:
            status = [(0x8002, bytes((26, 1, 1, 46))), (0x8006, bytes([self.state])),
                      (0x8007, struct.pack("<i", 6250)), (0x800c, b"\0"), (0x8010, b"\x01")]
            for key, uid in ((6, 0x1001b), (7, 0x1001d)):
                status.append((key, self.data[uid][::-1] + self.data[uid + 1] + b"\0\0"))
            self.udp.sendto(frame(0x4d, 0, 0, 1, 2, status_payload(status)), self.peer)


def exercise(executable, config, upstream_sample=False):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp, \
         socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as points, \
         socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as imu_socket:
        udp.bind((LIDAR, 60000))
        points.bind((LIDAR, 60101))
        imu_socket.bind((LIDAR, 60103))
        udp.settimeout(0.002)
        device = Device(udp)
        env = dict(os.environ, LIVOX_AGRAS_DEVICE_IP=LIDAR, LIVOX_AGRAS_BIND_IP="0.0.0.0", TZ="Asia/Shanghai")
        process = subprocess.Popen(["stdbuf", "-oL", str(executable), str(config)], stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, env=env)
        try:
            start = time.monotonic()
            sequence = 0
            next_data = next_push = start
            xyz = struct.pack("<iiiBB", 1234, 567, 890, 2, 0x10) * 96
            imu = struct.pack("<6f", 0.125, -0.5, 0.25, 0.25, 0.5, 0.75)
            while process.poll() is None:
                now = time.monotonic()
                if upstream_sample and now - start >= 6:
                    process.terminate()
                    break
                if now - start >= 22:
                    raise TimeoutError("SDK client did not exit")
                if now >= device.resume and now >= next_data:
                    stamp = int((now - start) * 1e9)
                    points.sendto(packet(1, 0, stamp, sequence & 65535, 96, xyz), (STREAM_DEST, 60001))
                    imu_socket.sendto(packet(0, 0, stamp, sequence & 65535, 1, imu), (STREAM_DEST, 60003))
                    sequence += 1
                    next_data = now + 0.018
                if now >= device.resume and now >= next_push:
                    device.push()
                    next_push = now + 0.1
                try:
                    data, peer = udp.recvfrom(2048)
                except TimeoutError:
                    continue
                device.receive(data, peer)
        finally:
            if process.poll() is None:
                process.terminate()
            output = process.communicate(timeout=5)[0].decode(errors="replace")
            print("\n".join(output.splitlines()[:10]))
        if upstream_sample:
            assert device.state == 1 and 0x10023 in device.writes, output
            assert "LidarInfoChangeCallback Lidar handle" in output and "WorkModeCallack, status:0" in output, output
            assert "Host point cloud ip addr:192.168.1.5, host point cloud port:56301" in output, output
            assert "Host imu ip addr:192.168.1.5, host imu port:56401" in output, output
            return
        assert process.returncode == 0, output
        assert device.state == 1 and device.data[0x10023] == b"\0"
        assert device.writes.count(0x70004) == 1
        assert all(math.isclose(a, b, abs_tol=1e-9)
                   for a, b in zip(struct.unpack("<fff", device.data[0x70004]), (.011, -.010, .004)))
        epoch_us = int(datetime.datetime(2026, 12, 3, tzinfo=datetime.timezone.utc).timestamp()) * 1000000
        assert device.reports == [(0, epoch_us)], device.reports
        assert len([i for i in device.writes if 0x10024 <= i <= 0x10027]) == 4
        print("SDK2 verified FOV, work state, reboot and rediscovery, gyro compare-and-write, and one UTC report")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", type=Path)
    parser.add_argument("upstream_sample", type=Path, nargs="?")
    args = parser.parse_args()
    prefix = args.prefix.resolve()
    config = Path(__file__).parents[1] / "config/MID360_config.json"
    source = Path(__file__).with_name("agras_sdk_client.cpp")
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "agras_sdk_client"
        def compile_program(src, out):
            subprocess.run(["c++", "-std=c++17", "-pthread", f"-I{prefix / 'include'}", str(src),
                            f"-L{prefix / 'lib'}", "-llivox_lidar_sdk_shared",
                            f"-Wl,-rpath,{prefix / 'lib'}", "-o", str(out)], check=True)

        compile_program(source, exe)
        exercise(exe, config)
        if args.upstream_sample is not None:
            # The second argument is the untouched vendor SDK2 sample source.
            compile_program(args.upstream_sample, exe)
            exercise(exe, config, upstream_sample=True)


if __name__ == "__main__":
    main()
