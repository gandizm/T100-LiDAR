"""Exercise the installed Humble driver through its public UDP and ROS interfaces."""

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


def packet(kind, clock, stamp, sequence, count, payload):
    header = bytearray(36)
    struct.pack_into("<BHHHH", header, 0, 1, 36 + len(payload), 1000, count, sequence)
    header[10:12] = bytes((kind, clock))
    struct.pack_into("<Q", header, 28, stamp)
    struct.pack_into("<I", header, 24, zlib.crc32(header[28:] + payload))
    return header + payload


def timestamp(message):
    return message.header.stamp.sec * 10**9 + message.header.stamp.nanosec


def exercise(launch):
    node = rclpy.create_node("agras_loopback_test")
    counts = {1: [0, 0], 0: [0, 0]}
    synced_stamps = set()
    start_wall = time.time_ns()

    def check_stamp(clock, stamp):
        if clock == 1:
            assert stamp in synced_stamps, f"Lost device timestamp {stamp}"
        else:
            assert start_wall <= stamp <= time.time_ns(), f"Unexpected host timestamp {stamp}"

    def on_cloud(msg):
        assert msg.header.frame_id == "livox_frame" and msg.timebase == timestamp(msg)
        assert msg.point_num == len(msg.points) and msg.point_num and msg.point_num % 4 == 0
        clocks = set()
        for first in range(0, msg.point_num, 4):
            points = msg.points[first:first + 4]
            assert points[0].x in (1.0, 2.0)
            clocks.add(int(points[0].x == 1.0))
            for line, point in enumerate(points):
                assert (point.x, point.y, point.z) == (points[0].x, line * .25, -.5)
                assert (point.line, point.tag, point.reflectivity) == (line, 16, 40 + line)
                assert point.offset_time - points[0].offset_time == line * POINT_PERIOD_NS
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
                body = b"".join(struct.pack("<iiiBB", marker * 1000, i * 250, -500, 40 + i, 16)
                                for i in range(4))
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
                        tx.sendto(packet(1, clock, stamp, sequence, 4, body), (HOST, 60001))
                        tx.sendto(packet(0, clock, stamp, sequence, 1, imu), (HOST, 60003))
                        sequence += 1
                        next_send = now + .01
                    rclpy.spin_once(node, timeout_sec=.005)
        print("ROS frames and IMUs received by clock type:", counts)
    finally:
        node.destroy_node()


def main():
    with tempfile.TemporaryDirectory() as temp:
        os.environ.update(ROS_LOCALHOST_ONLY="1", ROS_LOG_DIR=temp)
        os.environ.setdefault("ROS_DOMAIN_ID", str(20 + os.getpid() % 70))
        command = ["ros2", "launch", "livox_ros_driver2", "msg_MID360_launch.py",
                   "passive:=true", f"bind_ip:={HOST}", f"device_ip:={LIDAR}"]
        log = Path(temp, "launch.log")
        rclpy.init()
        try:
            with log.open("w") as out:
                proc = subprocess.Popen(command, stdout=out, stderr=subprocess.STDOUT,
                                        start_new_session=True)
                try:
                    exercise(proc)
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
    main()
