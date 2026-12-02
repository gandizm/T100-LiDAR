"""Exercise the installed Humble driver through its public UDP and ROS interfaces."""

import math
import os
import signal
import socket
import struct
import subprocess
import tempfile
import time
import zlib
from pathlib import Path

import rclpy
from livox_ros_driver2.msg import CustomMsg
from sensor_msgs.msg import Imu


HOST = "127.0.0.1"
LIDAR = "127.0.0.2"
UTC_NS = 1_700_000_000_000_000_000
PACKET_PERIOD_NS = 10_000_000
POINT_PERIOD_NS = 25_000
# (XYZ in mm, reflectivity, tag, whether the default input zeros XYZ)
DIRECTION_CASES = (
    ((199996, 0, 0), 1, 0x47, True),
    ((-200000, 0, 0), 32, 0x87, True),
    ((120000, 160000, 0), 2, 0xC7, True),
    ((0, -199995, 0), 1, 0x47, False),
    ((0, 0, 200001), 2, 0x87, False),
    ((200000, 0, 0), 33, 0xC7, False),
    ((0, 200000, 0), 25, 0x46, False),
    ((510, 740, 200), 1, 0x47, False),
    ((340, -2000, 70), 16, 0x87, False),
    ((-5100, 70, 80), 32, 0xC7, False),
    ((199990, 0, 0), 0, 0x20, True),
    ((0, 200010, 0), 0, 0x47, True),
    ((0, 0, 200011), 0, 0x87, False),
    ((199989, 0, 0), 0, 0xC7, False),
)


def point_cases(marker):
    normal = [((marker * 1000, line * 250, -500), 40 + line, 16, False)
              for line in range(4)]
    return normal + list(DIRECTION_CASES)


def packet(kind, clock, stamp, sequence, count, payload):
    header = bytearray(36)
    span_ticks = count * POINT_PERIOD_NS // 100 if kind == 1 else 1000
    struct.pack_into("<BHHHH", header, 0, 1, 36 + len(payload), span_ticks, count, sequence)
    header[10:12] = bytes((kind, clock))
    struct.pack_into("<Q", header, 28, stamp)
    struct.pack_into("<I", header, 24, zlib.crc32(header[28:] + payload))
    return header + payload


def timestamp(message):
    return message.header.stamp.sec * 10**9 + message.header.stamp.nanosec


def exercise(launch, preserve_markers):
    node = rclpy.create_node("agras_loopback_test")
    counts = {1: [0, 0], 0: [0, 0]}
    synced_stamps = set()
    start_wall = time.time_ns()
    case_count = len(point_cases(1))

    def check_stamp(clock, stamp):
        if clock == 1:
            assert stamp in synced_stamps, f"Lost device timestamp {stamp}"
        else:
            assert start_wall <= stamp <= time.time_ns(), f"Unexpected host timestamp {stamp}"

    def on_cloud(msg):
        assert msg.header.frame_id == "livox_frame" and msg.timebase == timestamp(msg)
        assert msg.point_num == len(msg.points) and msg.point_num and msg.point_num % case_count == 0
        clocks = set()
        for first in range(0, msg.point_num, case_count):
            points = msg.points[first:first + case_count]
            assert points[0].x in (1.0, 2.0)
            clocks.add(int(points[0].x == 1.0))
            for i, (xyz, reflectivity, tag, masked) in enumerate(point_cases(int(points[0].x))):
                point = points[i]
                expected = (0, 0, 0) if masked and not preserve_markers else xyz
                actual = (point.x, point.y, point.z)
                assert all(math.isclose(m, mm / 1000, rel_tol=0, abs_tol=2e-5)
                           for m, mm in zip(actual, expected)), (i, actual, expected)
                assert (point.line, point.tag, point.reflectivity) == (i % 4, tag, reflectivity)
                assert (point.offset_time - points[0].offset_time) % 2**32 == i * POINT_PERIOD_NS
        # Upstream can finish a partial frame across clock domains.
        if len(clocks) == 1:
            clock = clocks.pop()
            check_stamp(clock, msg.timebase)
            counts[clock][0] += 1

    def on_imu(msg):
        gyro, acc = msg.angular_velocity, msg.linear_acceleration
        assert msg.header.frame_id == "livox_frame"
        assert gyro.x in (1.0, 2.0) and (gyro.y, gyro.z) == (-.5, .125)
        assert (acc.x, acc.y, acc.z) == (.25, -.75, 1.0), "Livox IMU uses g"
        clock = int(gyro.x == 1.0)
        check_stamp(clock, timestamp(msg))
        counts[clock][1] += 1

    node.create_subscription(CustomMsg, "/livox/lidar", on_cloud, 10)
    node.create_subscription(Imu, "/livox/imu", on_imu, 50)
    try:
        deadline = time.monotonic() + 15
        while "livox_lidar_publisher" not in node.get_node_names():
            assert launch.poll() is None and time.monotonic() < deadline, "Driver did not start"
            rclpy.spin_once(node, timeout_sec=.05)
        time.sleep(2)  # The node starts before the simulated sensor.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as tx:
            tx.bind((LIDAR, 0))
            for clock in (1, 0):
                marker = 1 if clock == 1 else 2
                body = b"".join(struct.pack("<iiiBB", *xyz, reflectivity, tag)
                                for xyz, reflectivity, tag, _ in point_cases(marker))
                imu = struct.pack("<6f", marker, -.5, .125, .25, -.75, 1.)
                deadline = time.monotonic() + 15
                sequence, next_send = 0, time.monotonic()
                while counts[clock][0] < 3 or counts[clock][1] < 10:
                    now = time.monotonic()
                    assert launch.poll() is None and now < deadline, f"Timed out: {counts}"
                    if now >= next_send:
                        stamp = (UTC_NS if clock else 7_000_000_000) + sequence * PACKET_PERIOD_NS
                        if clock:
                            synced_stamps.add(stamp)
                        tx.sendto(packet(1, clock, stamp, sequence, case_count, body), (HOST, 60001))
                        tx.sendto(packet(0, clock, stamp, sequence, 1, imu), (HOST, 60003))
                        sequence += 1
                        next_send = now + .01
                    rclpy.spin_once(node, timeout_sec=.005)
        print(f"preserve_agras_markers={preserve_markers}: ROS frames and IMUs by clock type: {counts}")
    finally:
        node.destroy_node()


def run_driver(preserve_markers):
    with tempfile.TemporaryDirectory() as temp:
        os.environ.update(ROS_LOCALHOST_ONLY="1", ROS_LOG_DIR=temp)
        os.environ.setdefault("ROS_DOMAIN_ID", str(20 + os.getpid() % 70))
        command = ["ros2", "launch", "livox_ros_driver2", "msg_MID360_launch.py",
                   "passive:=true", f"bind_ip:={HOST}", f"device_ip:={LIDAR}"]
        if preserve_markers:
            command.append("preserve_agras_markers:=true")
        log = Path(temp, "launch.log")
        rclpy.init()
        try:
            with log.open("w") as out:
                proc = subprocess.Popen(command, stdout=out, stderr=subprocess.STDOUT,
                                        start_new_session=True)
                try:
                    exercise(proc, preserve_markers)
                finally:
                    if proc.poll() is None:
                        proc.send_signal(signal.SIGINT)
                        try:
                            proc.wait(timeout=12)
                        except subprocess.TimeoutExpired:
                            os.killpg(proc.pid, signal.SIGKILL)
                            proc.wait()
                            raise
            output = log.read_text()
            assert proc.returncode == 0 and "process has finished cleanly" in output
            assert "process has died" not in output
        except Exception:
            print(log.read_text())
            raise
        finally:
            rclpy.shutdown()


if __name__ == "__main__":
    for preserve_markers in (False, True):
        run_driver(preserve_markers)
