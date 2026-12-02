"""Serve the physical T100's UDP stream on localhost for a bench test."""

import argparse
from array import array
from collections import deque
from dataclasses import dataclass
from datetime import datetime
import ipaddress
import json
import math
from queue import Empty, Full, Queue
import select
import socket
import struct
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from gyro_calibration import CALIBRATION_DURATIONS
from lidar_attitude import Attitude


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "references" / "sdcnm-T100-LiDAR" / "src"))
from t100_lidar.client import Client, DeviceError
from t100_lidar.parameters import PARAMETERS, ROI_PARAMETERS
from t100_lidar.protocol import Frame, ProtocolError, decode_status
from t100_lidar.recording import PcapWriter
from t100_lidar.stream import StreamReceiver


WINDOW_MS = {"live": 40, "history": 500, "accumulate": 500}
MIN_ACCUMULATION_MS = 100
MAX_ACCUMULATION_MS = 5_000
# A completed time window may lie behind almost another full window.
POINT_HISTORY_NS = 2 * MAX_ACCUMULATION_MS * 1_000_000
MAX_JSON_POINTS = 4800
VIBRATION_WINDOW_S = 2
POINT_PORT = 60001
IMU_PORT = 60003
TELEMETRY_POLL_S = 2
TEMPERATURE_FRESH_S = 6
DEVICE_GYRO_UID = 0x00070004
DEVICE_GYRO_FORMAT = struct.Struct("<fff")
VERIFIED_GYRO_APP = bytes((26, 1, 1, 46))
CONTROL_ERRORS = (OSError, ValueError, DeviceError, ProtocolError)
BENCH_DIR = ROOT / "captures"


def read_device_gyro_bias(client):
    uid, size = DEVICE_GYRO_UID, DEVICE_GYRO_FORMAT.size
    reply = client.request(0x32, 0x12, struct.pack("<II", uid, size))
    if len(reply) != 9 + size or struct.unpack_from("<BII", reply) != (0, uid, size):
        raise DeviceError("雷达未返回有效的设备端陀螺零偏")
    if not all(math.isfinite(value) for value in DEVICE_GYRO_FORMAT.unpack_from(reply, 9)):
        raise DeviceError("雷达返回的设备端零偏包含无效数值")
    return reply[9:]


def merge_gyro_bias(baseline, residual):
    values = tuple(old + delta for old, delta in zip(DEVICE_GYRO_FORMAT.unpack(baseline), residual, strict=True))
    if not all(math.isfinite(value) for value in values):
        raise ValueError("合并后的零偏数值无效")
    return DEVICE_GYRO_FORMAT.pack(*values)


def load_gyro_default(path, source_ip):
    if path is None:
        return None, None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, None
    if not isinstance(data, dict):
        raise ValueError(f"Invalid gyro calibration in {path}")
    if data.get("source_ip") != source_ip:
        return None, None
    bias = data.get("bias_rad_s")
    mode = data.get("work_mode")
    if (not isinstance(bias, list) or len(bias) != 3 or any(type(v) not in (float, int) for v in bias) or
            not math.hypot(*bias) <= math.radians(5)):
        raise ValueError(f"Invalid gyro calibration in {path}")
    if mode is not None and (type(mode) is not int or mode not in (1, 2)):
        raise ValueError(f"Invalid gyro work mode in {path}")
    return tuple(bias), mode


@dataclass(frozen=True)
class SweepFrame:
    serial: int
    received_ns: int
    duration_ms: float
    low_deg: float
    high_deg: float
    points: bytes


class ElevationSweep:
    """Reconstruct one lower-to-upper pass from ordered T100 shot directions."""

    # The lowest observed directions on this unit are around -6.5 degrees.
    lower_edge_deg = -6.25
    upper_edge_deg = 52
    band_count = 30  # 2 degree bands across the nominal -7 to +52 degree span
    # Discard stalled candidates so separate partial passes cannot span several scans.
    timeout_ns = 140_000_000
    direction_radius_min_sq = 199_990 ** 2
    direction_radius_max_sq = 200_010 ** 2

    def __init__(self):
        self.latest = None
        self.serial = 0
        self.reset()

    def reset(self):
        self.begin_ns = None
        self.next_band = 0
        self.low = 0.0
        self.high = 0.0
        self.points = array("f")

    def observe(self, elevation, xyz_m, packet_ns, interval, slot, received_ns):
        if not -8 <= elevation <= 53:
            if self.begin_ns is not None and xyz_m is not None:
                self.points.extend(xyz_m)
            return
        if elevation <= self.lower_edge_deg and (self.begin_ns is None or self.high >= 0):
            # A return to the lower edge after leaving it starts a new pass.
            self.reset()
            self.begin_ns = packet_ns + interval * 100 * slot // 96
            self.low = self.high = elevation
            self.next_band = 1  # The lower-edge shot already covers band zero.
        if self.begin_ns is None:
            return

        if elevation < self.low:
            self.low = elevation
        if elevation > self.high:
            self.high = elevation
        band_start = 2 * self.next_band - 7
        if self.next_band < self.band_count and band_start <= elevation < band_start + 2:
            self.next_band += 1
        if xyz_m is not None:
            self.points.extend(xyz_m)
        if elevation >= self.upper_edge_deg:
            if self.next_band == self.band_count:
                self.serial += 1
                end_ns = packet_ns + interval * 100 * slot // 96
                if sys.byteorder != "little":
                    self.points.byteswap()
                self.latest = SweepFrame(self.serial, received_ns, (end_ns - self.begin_ns) / 1_000_000,
                                         self.low, self.high, self.points.tobytes())
            self.reset()


def vibration_rms(samples):
    """Estimate three-axis acceleration RMS in 28–31 Hz from a Hann-windowed spectrum."""
    times = [(ns - samples[0][0]) * 1e-9 for ns, _ in samples]
    spacing = times[-1] / (len(times) - 1)
    duration = spacing * len(times)
    window = [0.5 - 0.5 * math.cos(math.tau * t / times[-1]) for t in times]
    axes = []
    for axis in zip(*(values for _, values in samples)):
        mean = sum(axis) / len(axis)
        axes.append([(value - mean) * weight for value, weight in zip(axis, window)])
    power = 0.0
    for index in range(math.ceil(28 * duration), math.floor(31 * duration) + 1):
        rate = math.tau * index / duration
        cosine = [math.cos(rate * t) for t in times]
        sine = [math.sin(rate * t) for t in times]
        for axis in axes:
            real = sum(v * c for v, c in zip(axis, cosine))
            imaginary = sum(v * s for v, s in zip(axis, sine))
            power += real * real + imaginary * imaginary
    return 9.80665 * math.sqrt(2 * power / (len(window) * sum(w * w for w in window)))


class PreviewReceiver(StreamReceiver):
    """Count exact XYZ totals and retain all valid points for local display."""

    xyz = struct.Struct("<iii2x")
    max_range_sq_mm = 150_000 ** 2

    def __init__(self, *, default_gyro_bias=None, default_gyro_mode=None, **kwargs):
        super().__init__(**kwargs)
        self.counters["raw_points"] = 0
        self.batches = deque()
        self.frame_origin_ns = round(self.started_at * 1_000_000_000)
        self.last_device_point_ns = None
        self.point_time_type = None
        self.point_epoch = 0
        self.point_profile = None
        self.profile_streak = 0
        self.sweep = ElevationSweep()
        self.last_imu_at = None
        self.attitude = Attitude(default_gyro_bias, default_gyro_mode)
        self.core_temperature = None
        self.device_app_version = None
        self.status_received_at = None
        self.vibration_samples = deque()
        self.vibration_at = 0
        self.vibration = None

    def ingest(self, data):
        if len(data) != 1380 or data[0] != 1 or data[10] != 1:
            previous_imu = self.imu
            super().ingest(data)
            if self.imu is not previous_imu:
                self.update_imu()
            return

        length, interval, count, sequence = struct.unpack_from("<HHHH", data, 1)
        device_time = struct.unpack_from("<Q", data, 28)[0]
        if length != len(data) or count != 96:
            with self.lock:
                self.counters["bytes"] += len(data)
                self.counters["bad_packets"] += 1
            return

        with self.lock:
            received_ns = time.monotonic_ns()
            device_delta = None if self.last_device_point_ns is None else device_time - self.last_device_point_ns
            if device_delta is not None and device_delta < -500_000_000:
                self.batches.clear()
                self.profile_streak = 0
                self.point_epoch += 1
                for tracker in self.trackers.values():
                    tracker.last = None
            # Match the two signatures measured in this unit's fixed-position PCAPs.
            profile = "full" if interval == 4750 else "boot" if 3163 <= interval <= 4462 else None
            tracker = self.trackers["points"]
            sequence_delta = 1 if tracker.last is None else (sequence - tracker.last) & 0xFFFF
            settings_changed = data[11] != self.point_time_type or profile != self.point_profile
            if settings_changed or (device_delta is not None and abs(device_delta) > 500_000_000):
                self.sweep.latest = None
            if (settings_changed or sequence_delta != 1 or
                    (device_delta is not None and not 0 < device_delta <= 2_000_000) or
                    (self.sweep.begin_ns is not None and device_time - self.sweep.begin_ns > self.sweep.timeout_ns)):
                self.sweep.reset()
            in_order = 0 < sequence_delta < 32768

            xyz_m = array("f")
            for slot, (x, y, z) in enumerate(self.xyz.iter_unpack(memoryview(data)[36:])):
                distance_sq = x * x + y * y + z * z
                point = None
                if 0 < distance_sq <= self.max_range_sq_mm:
                    point = (x / 1000, y / 1000, z / 1000)
                    xyz_m.extend(point)
                if (in_order and (self.sweep.begin_ns is not None or z < 0) and
                        (point is not None or self.sweep.direction_radius_min_sq <= distance_sq <= self.sweep.direction_radius_max_sq)):
                    elevation = math.degrees(math.atan2(z, math.hypot(x, y)))
                    self.sweep.observe(elevation, point, device_time, interval, slot, received_ns)
            valid = len(xyz_m) // 3
            if sys.byteorder != "little":
                xyz_m.byteswap()
            point_bytes = xyz_m.tobytes()

            if in_order:
                self.last_device_point_ns = device_time
                self.point_time_type = data[11]
            self.profile_streak = self.profile_streak + 1 if self.point_profile == profile else 1
            self.point_profile = profile
            self.counters["bytes"] += len(data)
            self.counters["point_packets"] += 1
            self.counters["raw_points"] += count
            self.counters["valid_points"] += valid
            self.counters["filtered_points"] += count - valid
            tracker.update(sequence)
            if point_bytes:
                self.batches.append((received_ns, point_bytes))
            while self.batches and self.batches[0][0] < received_ns - POINT_HISTORY_NS:
                self.batches.popleft()
            self.last_point_at = received_ns / 1_000_000_000

    def update_imu(self):
        now = time.monotonic()
        with self.lock:
            if self.last_imu_at is not None and now - self.last_imu_at > 0.6:
                self.attitude.reset()
            self.last_imu_at = now
            timestamp = self.imu["timestamp_ns"]
            self.attitude.update(timestamp, self.imu["acc_g"], self.imu["gyro_rad_s"])
            samples = self.vibration_samples
            if samples:
                interval = timestamp - samples[-1][0]
                if interval == 0:
                    return
                if not 0 < interval <= 12_000_000:
                    samples.clear()
                    self.vibration = None
            samples.append((timestamp, self.imu["acc_g"]))
            cutoff = timestamp - VIBRATION_WINDOW_S * 1_000_000_000
            while len(samples) > 1 and samples[1][0] <= cutoff:
                samples.popleft()
            if samples[0][0] <= cutoff and now - self.vibration_at >= 0.35:
                self.vibration = vibration_rms(samples)
                self.vibration_at = now

    def reset_vibration(self):
        with self.lock:
            self.vibration_samples.clear()
            self.vibration = None
            if self.attitude.calibration_samples is not None:
                self.attitude.finish_calibration("interrupted")

    def update_work_mode(self, target):
        with self.lock:
            mode = target if target in (1, 2) else None
            if mode != self.attitude.work_mode:
                self.core_temperature = None
                self.attitude.set_work_mode(mode)

    def update_status(self, fields):
        now = time.monotonic()
        with self.lock:
            self.status_received_at = now
            self.device_app_version = fields.get(0x8002)
            temp = fields.get(0x8007)
            if temp is not None and len(temp) == 4:
                celsius = struct.unpack("<i", temp)[0] / 100
                self.core_temperature = (now, celsius)
                self.attitude.observe_temperature(celsius, now)

    def supports_device_gyro_write(self, now):
        return (self.device_app_version == VERIFIED_GYRO_APP and self.status_received_at is not None
                and now - self.status_received_at < TEMPERATURE_FRESH_S)

    def temperature_at(self, now):
        if self.core_temperature is None:
            return None
        last_at, celsius = self.core_temperature
        return celsius if now - last_at < TEMPERATURE_FRESH_S else None

    def calibrate_gyro(self, duration, baseline):
        with self.lock:
            if self.last_imu_at is None or time.monotonic() - self.last_imu_at >= 0.5:
                raise DeviceError("没有新鲜的 IMU 数据")
            self.attitude.start_calibration(duration, device_baseline=baseline)
            return self.attitude.calibration_status()

    def gyro_calibration_detail(self):
        with self.lock:
            now = time.monotonic()
            if self.last_imu_at is None or now - self.last_imu_at >= 0.5:
                if self.attitude.calibration_samples is not None:
                    self.attitude.finish_calibration("interrupted")
                imu = None
            else:
                imu = {"gyro_deg_s": [math.degrees(value) for value in self.imu["gyro_rad_s"]],
                       "acc_g": self.imu["acc_g"]}
            calibration = self.attitude.calibration_status(detail=True)
            baseline, residual = self.attitude.calibration_device_baseline, self.attitude.candidate_bias
            plan = None
            if baseline is not None and residual is not None:
                merged = merge_gyro_bias(baseline, residual)
                plan = {"baseline_rad_s": DEVICE_GYRO_FORMAT.unpack(baseline),
                        "residual_rad_s": residual, "merged_rad_s": DEVICE_GYRO_FORMAT.unpack(merged),
                        "ready": self.supports_device_gyro_write(now)
                        and self.attitude.work_mode == self.attitude.calibration_mode}
            return {"calibration": calibration, "imu": imu, "device_write_plan": plan,
                    "core_temperature_c": self.temperature_at(now)}

    def stop_gyro_calibration(self):
        with self.lock:
            self.attitude.stop_calibration()
            return self.attitude.calibration_status()

    def clear_gyro_calibration(self):
        with self.lock:
            self.attitude.clear_calibration()
            return self.attitude.calibration_status()

    def apply_gyro_calibration(self, candidate_id):
        with self.lock:
            self.attitude.apply_calibration(candidate_id)
            return self.attitude.calibration_status()

    def enable_gyro_bias(self, enabled):
        with self.lock:
            self.attitude.set_bias_enabled(enabled)
            return self.attitude.calibration_status()

    def device_gyro_calibration(self, candidate_id):
        with self.lock:
            self.attitude.require_candidate(candidate_id)
            baseline = self.attitude.calibration_device_baseline
            if baseline is None:
                raise DeviceError("这次采集没有设备零偏基线，请重新采集")
            if not self.supports_device_gyro_write(time.monotonic()):
                raise DeviceError("等待已验证固件 26.01.01.46 的状态回读")
            merged = merge_gyro_bias(baseline, self.attitude.candidate_bias)
            return baseline, merged, self.attitude.calibration_status(detail=True)

    def device_gyro_write_finished(self, write):
        with self.lock:
            self.attitude.device_bias_changed(write)

    def preview(self, window_ms, *, framed=False, sweep=False, after=None):
        with self.lock:
            now_ns = time.monotonic_ns()
            now = now_ns / 1_000_000_000
            sweep_frame = self.sweep.latest if sweep else None
            sweep_state = None
            frame_id = None
            start_ns = end_ns = now_ns + 1
            if sweep:
                serial = 0 if sweep_frame is None else sweep_frame.serial
                frame_id = f"{self.frame_origin_ns}:{self.point_epoch}:sweep:{serial}"
                if sweep_frame is not None:
                    sweep_state = {
                        "low_deg": sweep_frame.low_deg, "high_deg": sweep_frame.high_deg,
                        "duration_ms": sweep_frame.duration_ms,
                        "age_ms": (now_ns - sweep_frame.received_ns) // 1_000_000,
                    }
            else:
                duration_ns = window_ms * 1_000_000
                if framed:
                    boundary = (now_ns - self.frame_origin_ns) // duration_ns
                    end_ns = self.frame_origin_ns + boundary * duration_ns
                    frame_id = f"{self.frame_origin_ns}:{self.point_epoch}:{window_ms}:{boundary}"
                start_ns = end_ns - duration_ns
            unchanged = frame_id is not None and frame_id == after
            rate_start_ns = now_ns - 1_000_000_000
            batches = []
            valid_bytes_per_second = 0
            earliest_ns = rate_start_ns if unchanged else min(start_ns, rate_start_ns)
            for received_ns, points in reversed(self.batches):
                if received_ns < earliest_ns:
                    break
                if received_ns >= rate_start_ns:
                    valid_bytes_per_second += len(points)
                if not unchanged and start_ns <= received_ns < end_ns:
                    batches.append(points)
            state = dict(self.counters)
            state["point_age_ms"] = None if self.last_point_at is None else round((now - self.last_point_at) * 1000)
            state["point_epoch"] = self.point_epoch
            state["scan_profile"] = self.point_profile if state["point_age_ms"] is not None and state["point_age_ms"] < 500 and self.profile_streak >= 16 else None
            state["uptime_s"] = now - self.started_at
            imu_age = None if self.last_imu_at is None else round((now - self.last_imu_at) * 1000)
            imu_fresh = imu_age is not None and imu_age < 500
            if not imu_fresh and self.attitude.calibration_samples is not None:
                self.attitude.finish_calibration("interrupted")
            state["core_temperature_c"] = self.temperature_at(now)
            state["gyro_calibration"] = self.attitude.calibration_status()
            state["imu"] = None if self.imu is None else {
                **self.imu, "age_ms": imu_age,
                "acc_m_s2": [v * 9.80665 for v in self.imu["acc_g"]],
                "gyro_deg_s": [math.degrees(v) for v in self.imu["gyro_rad_s"]],
                "gyro_corrected_deg_s": None if not state["gyro_calibration"]["bias_active"] else [
                    math.degrees(v) for v in self.attitude.corrected_rate(self.imu["gyro_rad_s"])
                ],
                "up": self.attitude.up_in_body() if imu_fresh else None,
                "orientation": self.attitude.q if imu_fresh else None,
                "orientation_epoch": self.attitude.epoch,
                "vibration_m_s2": self.vibration if imu_fresh else None,
            }
            state["sequence"] = {name: vars(tracker).copy() for name, tracker in self.trackers.items()}
        if sweep_frame is not None and not unchanged:
            packed_points = sweep_frame.points
        else:
            packed_points = b"".join(reversed(batches))
        state.update(
            source_ip=self.source_ip, window_ms=window_ms, frame_id=frame_id, sweep=sweep_state,
            window_points=None if unchanged else len(packed_points) // 12,
            valid_points_per_second=valid_bytes_per_second // 12,
        )
        return state, packed_points


class ScanMode:
    def __init__(self, source, bind, receiver, record_control=None):
        self.source = source
        self.receiver = receiver
        self.lock = threading.Lock()
        self.saved_roi = 1
        self.client = Client(source, timeout=0.7, bind=bind)
        self.record_control = record_control
        self.stop_event = threading.Event()
        self.telemetry = threading.Thread(target=self.watch_telemetry, name="t100-telemetry", daemon=True)

    def start(self):
        self.telemetry.start()

    def close(self):
        self.stop_event.set()
        if self.telemetry.is_alive():
            self.telemetry.join()
        self.client.close()

    def watch_telemetry(self):
        # Agras returns status traffic to the control source port after a read.
        client = self.client
        next_poll = 0
        while not self.stop_event.wait(0.12):
            if not self.lock.acquire(blocking=False):
                continue
            try:
                for _ in range(64):
                    if not select.select([client.socket], [], [], 0)[0]:
                        break
                    raw, source = client.socket.recvfrom(65535)
                    if source != client.destination or not raw or raw[0] != 0x55:
                        continue
                    try:
                        frame = Frame.decode(raw)
                        if self.record_control and frame.command in ("01/02", "00/68", "32/57"):
                            self.record_control(raw, source, client.socket.getsockname())
                        if (frame.command_set, frame.command_id) != (1, 2):
                            continue
                        self.receiver.update_status(decode_status(frame.payload))
                    except ProtocolError:
                        continue
                if time.monotonic() >= next_poll:
                    next_poll = time.monotonic() + TELEMETRY_POLL_S
                    self.receiver.update_work_mode(client.target_state())
                    client.read_many(("imu_en",))
            except CONTROL_ERRORS:
                self.receiver.update_work_mode(None)
            finally:
                self.lock.release()

    def status(self):
        with self.lock:
            return self.read(self.client)

    def calibrate_gyro(self, duration):
        with self.lock:
            target = self.client.target_state()
            self.receiver.update_work_mode(target)
            try:
                baseline = read_device_gyro_bias(self.client)
            except CONTROL_ERRORS:
                baseline = None
            return self.receiver.calibrate_gyro(duration, baseline)

    def merge_device_gyro(self, candidate_id, directory):
        if directory is None:
            raise DeviceError("请先用 --capture-dir 指定备份目录")
        with self.lock:
            self.receiver.update_work_mode(self.client.target_state())
            baseline, merged, calibration = self.receiver.device_gyro_calibration(candidate_id)
            if read_device_gyro_bias(self.client) != baseline:
                raise DeviceError("设备零偏已变化，请重新采集")
            directory.mkdir(parents=True, exist_ok=True)
            backup = directory / f"device_gyro_{datetime.now():%Y%m%d_%H%M%S_%f}.json"
            write = {"status": "unverified", "path": str(backup), "uid": f"0x{DEVICE_GYRO_UID:08x}",
                     "original_hex": baseline.hex(), "merged_hex": merged.hex()}
            record = {"source_ip": self.source, "app_version": "26.01.01.46",
                      "calibration": calibration, "write": write}
            with backup.open("x", encoding="utf-8") as output:
                json.dump(record, output, ensure_ascii=False, indent=2, allow_nan=False)
            try:
                ack = self.client.request(0x32, 0x13, struct.pack("<II", DEVICE_GYRO_UID, len(merged)) + merged)
                write["ack_hex"] = ack.hex()
                if ack != b"\0":
                    raise DeviceError(f"设备端写入应答 {ack.hex() or '为空'}")
                readback = read_device_gyro_bias(self.client)
                write["readback_hex"] = readback.hex()
                if readback != merged:
                    raise DeviceError("设备端读回值与目标不一致")
                write["status"] = "verified"
            except CONTROL_ERRORS as exc:
                write["error"] = str(exc)
                raise DeviceError(f"{exc} · 原值备份 {backup}") from exc
            finally:
                self.receiver.device_gyro_write_finished(write.copy())
                updated = backup.with_suffix(".tmp")
                updated.write_text(json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
                updated.replace(backup)
            return write

    @staticmethod
    def read(client):
        target = client.target_state()
        roi = client.read("roi_en")
        windows = []
        for index in range(2):
            if roi & (1 << index):
                prefix = f"roi_cfg{index}"
                windows.append([client.read(f"{prefix}.{field}") for field in
                                ("yaw_start", "yaw_stop", "pitch_start", "pitch_stop")])
        return {"target": target, "roi": roi, "windows": windows}

    def apply(self, action, value):
        with self.lock:
            client = self.client
            self.receiver.update_work_mode(None)
            if action == "reboot":
                client.reboot()
                return {"reboot_requested": True}
            before = self.read(client)
            expected_target, expected_roi = before["target"], before["roi"]
            if action == "roi":
                if before["roi"]:
                    self.saved_roi = before["roi"]
                expected_roi = 0 if value else self.saved_roi
                client.write("roi_en", expected_roi)
            elif action == "target":
                client.set_target(value)
                expected_target = value
            elif action in ("custom_roi", "boot_roi"):
                expected_roi = self.configure_roi(client, value if action == "custom_roi" else None)
                self.saved_roi = expected_roi
            elif action == "sampling":
                client.sampling_enable(value)
            elif action == "local_stream":
                host = local_ip(self.source)
                self.set_destinations(client, {
                    "host_pcl_ip": host, "host_pcl_port": POINT_PORT,
                    "host_imu_ip": host, "host_imu_port": IMU_PORT,
                })
                client.sampling_enable(True)
            elif action == "destination":
                channel, host, port = value
                self.set_destinations(client, {f"host_{channel}_ip": host, f"host_{channel}_port": port})
            after = self.read(client)
            if after["target"] != expected_target or after["roi"] != expected_roi:
                raise DeviceError("雷达控制回读和请求不一致")
            self.receiver.update_work_mode(after["target"])
            return after

    @staticmethod
    def read_parameters(client, parameters):
        try:
            return client.read_many(parameters)
        except (DeviceError, ProtocolError):
            return {item.name: client.read(item) for item in parameters}

    @staticmethod
    def set_destinations(client, values):
        original = {key: client.read(key) for key in values}
        ScanMode.write_all(client, original, values)

    @staticmethod
    def write_all(client, original, values, final_roi=None):
        attempted = []
        try:
            if final_roi is not None:
                attempted.append("roi_en")
                client.write("roi_en", 0)
            for key, value in values.items():
                if value != original[key]:
                    attempted.append(key)
                    client.write(key, value)
            if final_roi is not None:
                client.write("roi_en", final_roi)
        except CONTROL_ERRORS as exc:
            failures = []
            for key in reversed(attempted):
                try:
                    client.write(key, original[key])
                except CONTROL_ERRORS:
                    failures.append(key)
            if failures:
                raise DeviceError(f"{exc} · 恢复原值未确认：{', '.join(failures)}") from exc
            raise

    @staticmethod
    def configure_roi(client, value):
        original = ScanMode.read_parameters(client, ROI_PARAMETERS)
        if value is None:
            fields = (0, 0, -7, 52)
            angles = [fields, fields]
            mask = 1
        else:
            start, stop, low, high = value
            angles = [(start, stop, low, high)] if start < stop else [(start, 360, low, high), (0, stop, low, high)]
            mask = 1 if len(angles) == 1 else 3
        changes = {
            f"roi_cfg{index}.{field}": angle
            for index, angles_for_window in enumerate(angles)
            for field, angle in zip(("yaw_start", "yaw_stop", "pitch_start", "pitch_stop"), angles_for_window)
        }
        ScanMode.write_all(client, original, changes, final_roi=mask)
        return mask

    def diagnostics(self):
        with self.lock:
            client = self.client
            try:
                settings = client.read_many(PARAMETERS)
            except (DeviceError, ProtocolError):
                settings = {}
                for item in PARAMETERS:
                    try:
                        settings[item.name] = client.read(item)
                    except (DeviceError, ProtocolError) as exc:
                        settings[item.name] = {"error": str(exc)}
            return {"device": self.source, "target": client.target_state(), "parameters": settings}


def local_ip(device):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
        route.connect((device, 60000))
        return route.getsockname()[0]


class BenchRecording:
    def __init__(self, directory, source):
        self.directory = directory
        self.source = source
        self.lock = threading.Lock()
        self.pending = None
        self.result = {"recording": False}

    def start(self, seconds, *, imu_only=False):
        with self.lock:
            if self.pending is not None:
                raise DeviceError("已有一段正在录制")
            if self.directory is None:
                raise DeviceError("请用 --capture-dir 指定录包目录")
            host = local_ip(self.source)
            self.directory.mkdir(parents=True, exist_ok=True)
            prefix = "imu" if imu_only else "t100"
            path = self.directory / f"{prefix}_{datetime.now():%Y%m%d_%H%M%S_%f}.pcap"
            writer = PcapWriter(path)
            self.record_port = IMU_PORT if imu_only else None
            self.pending = Queue(maxsize=4096)
            self.deadline = time.monotonic() + seconds
            self.result = {"recording": True, "path": str(path), "packets": 0, "queue_dropped": 0, "imu_only": imu_only}
            threading.Thread(target=self.drain, args=(writer, host), name="pcap-writer", daemon=True).start()
            return self.result.copy()

    def enqueue(self, payload, source, destination):
        if self.pending is None:
            return
        with self.lock:
            if (self.pending is not None and time.monotonic() < self.deadline
                    and (self.record_port is None or destination[1] == self.record_port)):
                try:
                    self.pending.put_nowait((payload, source, destination[1]))
                except Full:
                    self.result["queue_dropped"] += 1

    def drain(self, writer, host):
        buffer = self.pending
        counts = {"point_packets": 0, "imu_packets": 0, "control_packets": 0}
        try:
            while time.monotonic() < self.deadline or not buffer.empty():
                try:
                    payload, source, port = buffer.get(timeout=0.1)
                except Empty:
                    continue
                writer.write(payload, source, (host, port))
                kind = {POINT_PORT: "point_packets", IMU_PORT: "imu_packets"}.get(port, "control_packets")
                counts[kind] += 1
        except OSError as exc:
            with self.lock:
                self.result["error"] = str(exc)
        finally:
            try:
                writer.close()
            finally:
                with self.lock:
                    self.result.update(counts, recording=False, packets=sum(counts.values()))
                    self.pending = None

    def status(self):
        with self.lock:
            return self.result.copy()


def parse_action(data):
    if not isinstance(data, dict):
        raise ValueError("无效控制参数")
    action, value = data.get("action"), data.get("value")
    if action in ("roi", "sampling") and type(value) is bool:
        return action, value
    if action == "target" and type(value) is int and value in (1, 2):
        return action, value
    if action == "record" and type(value) is int and 3 <= value <= 30:
        return action, value
    if action == "record_imu" and type(value) is int and 3 <= value <= 300:
        return action, value
    if action in ("reboot", "local_stream", "boot_roi", "save_diagnostics") and value is None:
        return action, value
    if action == "custom_roi" and isinstance(value, list) and len(value) == 4 and all(type(v) is int for v in value):
        start, stop, low, high = value
        if 0 <= start < 360 and 0 <= stop <= 360 and start != stop and -7 <= low < high <= 52:
            return action, value
    if action == "destination" and isinstance(value, list) and len(value) == 3:
        channel, host, port = value
        if channel in ("pcl", "imu", "msg") and isinstance(host, str) and type(port) is int and 1 <= port <= 65535:
            return action, (channel, str(ipaddress.IPv4Address(host)), port)
    raise ValueError("无效控制参数，请刷新网页后重试")


class ViewerHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/":
            content = self.server.page
            mime = "text/html"
        elif path in ("/api/live", "/api/view"):
            try:
                options = parse_qs(query, max_num_fields=8)
                mode = options.get("mode", ["live"])[0]
                window_ms = None if mode == "frame" else WINDOW_MS.get(mode, WINDOW_MS["live"])
                if mode == "accumulate":
                    window_ms = int(options.get("window_ms", [window_ms])[0])
                    if not MIN_ACCUMULATION_MS <= window_ms <= MAX_ACCUMULATION_MS or window_ms % 100:
                        raise ValueError
            except ValueError:
                self.send_error(400, "Invalid view options. Accumulation window must be 100-5000 ms in 100 ms steps")
                return
            state, packed_points = self.server.receiver.preview(
                window_ms, framed=mode == "accumulate", sweep=mode == "frame",
                after=options.get("after", [None])[0] if path == "/api/view" else None,
            )
            if path == "/api/view":
                # A padded JSON header followed by every valid XYZ point as little-endian float32.
                header = json.dumps(state, separators=(",", ":"), allow_nan=False).encode()
                padding = b"\0" * (-len(header) % 4)
                content = struct.pack("<I", len(header)) + header + padding + packed_points
                mime = "application/octet-stream"
            else:
                stride = max(1, math.ceil(state["window_points"] / MAX_JSON_POINTS))
                state["points"] = [struct.unpack_from("<fff", packed_points, i)
                                   for i in range(0, len(packed_points), stride * 12)]
                content = json.dumps(state, separators=(",", ":"), allow_nan=False).encode()
                mime = "application/json"
        elif path == "/api/fov":
            self.send_control_result(self.server.scan_mode.status)
            return
        elif path == "/api/device":
            self.send_control_result(self.device_info)
            return
        elif path == "/api/record":
            self.send_control_result(self.server.recording.status)
            return
        elif path == "/api/imu/calibration":
            self.send_control_result(self.server.receiver.gyro_calibration_detail)
            return
        else:
            self.send_error(404)
            return

        self.reply(200, content, mime)

    def do_POST(self):
        gyro_controls = {"/api/imu/stop-calibration": self.server.receiver.stop_gyro_calibration,
                         "/api/imu/clear-calibration": self.server.receiver.clear_gyro_calibration,
                         "/api/imu/save-calibration": self.save_calibration}
        candidate_actions = ("/api/imu/apply-calibration", "/api/imu/merge-device-calibration")
        if self.path not in ("/api/fov", "/api/imu/calibrate", "/api/imu/enable-compensation",
                             *candidate_actions, *gyro_controls):
            self.send_error(404)
            return
        hosts = {f"{host}:{self.server.server_port}" for host in ("localhost", "127.0.0.1")}
        if (self.headers.get("Host") not in hosts
                or self.headers.get("Origin") not in {f"http://{host}" for host in hosts}
                or self.headers.get_content_type() != "application/json"):
            self.send_error(403)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 256:
                raise ValueError
            data = json.loads(self.rfile.read(length))
            if self.path == "/api/imu/calibrate":
                if not isinstance(data, dict) or data.keys() - {"duration_s"}:
                    raise ValueError
                duration = data.get("duration_s", CALIBRATION_DURATIONS[0])
                if type(duration) is not int or duration not in CALIBRATION_DURATIONS:
                    raise ValueError
            elif self.path in candidate_actions:
                if (not isinstance(data, dict) or data.keys() != {"candidate_id"} or
                        not isinstance(data["candidate_id"], str) or len(data["candidate_id"]) != 32):
                    raise ValueError
            elif self.path == "/api/imu/enable-compensation":
                if not isinstance(data, dict) or data.keys() != {"enabled"} or type(data["enabled"]) is not bool:
                    raise ValueError
            elif self.path in gyro_controls:
                if data != {}:
                    raise ValueError
            else:
                action, value = parse_action(data)
        except ValueError:
            self.reply(400, '{"error":"控制参数无效，请刷新网页后重试"}'.encode(), "application/json")
            return
        if self.path == "/api/imu/calibrate":
            self.send_control_result(lambda: self.server.scan_mode.calibrate_gyro(duration))
        elif self.path == "/api/imu/apply-calibration":
            self.send_gyro_control(lambda: self.server.receiver.apply_gyro_calibration(data["candidate_id"]))
        elif self.path == "/api/imu/enable-compensation":
            self.send_gyro_control(lambda: self.server.receiver.enable_gyro_bias(data["enabled"]))
        elif self.path == "/api/imu/merge-device-calibration":
            self.send_control_result(lambda: self.server.scan_mode.merge_device_gyro(
                data["candidate_id"], self.server.recording.directory))
        elif self.path in gyro_controls:
            self.send_gyro_control(gyro_controls[self.path])
        elif action in ("record", "record_imu"):
            self.send_control_result(lambda: self.server.recording.start(value, imu_only=action == "record_imu"))
        elif action == "save_diagnostics":
            self.send_control_result(self.save_diagnostics)
        else:
            self.send_control_result(lambda: self.apply_scan_action(action, value))

    def apply_scan_action(self, action, value):
        try:
            return self.server.scan_mode.apply(action, value)
        finally:
            self.server.receiver.reset_vibration()

    def device_info(self):
        diagnostics = self.server.scan_mode.diagnostics()
        telemetry, _ = self.server.receiver.preview(0)
        diagnostics["telemetry"] = telemetry
        return diagnostics

    def save_calibration(self):
        directory = self.server.recording.directory
        if directory is None:
            raise DeviceError("请用 --capture-dir 指定保存目录")
        calibration = self.server.receiver.gyro_calibration_detail()["calibration"]
        if calibration["samples"] == 0 or calibration["state"] in ("collecting", "analyzing"):
            raise DeviceError("请先完成或停止标定采集")
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"gyro_calibration_{datetime.now():%Y%m%d_%H%M%S_%f}.json"
        with path.open("x", encoding="utf-8") as output:
            json.dump({"source_ip": self.server.receiver.source_ip, "calibration": calibration},
                      output, ensure_ascii=False, indent=2, allow_nan=False)
        return {"path": str(path)}

    def save_diagnostics(self):
        directory = self.server.recording.directory
        if directory is None:
            raise DeviceError("请用 --capture-dir 指定保存目录")
        diagnostics = self.device_info()
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"t100_{datetime.now():%Y%m%d_%H%M%S_%f}.json"
        with path.open("x", encoding="utf-8") as output:
            json.dump(diagnostics, output, ensure_ascii=False, indent=2)
        return {"path": str(path)}

    def send_gyro_control(self, operation):
        with self.server.scan_mode.lock:
            self.send_control_result(operation)

    def send_control_result(self, operation):
        try:
            status, data = 200, operation()
        except CONTROL_ERRORS as exc:
            status, data = 502, {"error": str(exc)}
        self.reply(status, json.dumps(data, ensure_ascii=False).encode(), "application/json")

    def reply(self, status, content, mime):
        self.send_response(status)
        self.send_header("Content-Type", mime if mime == "application/octet-stream" else f"{mime}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="0.0.0.0", help="local IPv4 address (all interfaces by default for link recovery)")
    parser.add_argument("--source", default="192.168.1.10", help="LiDAR IPv4 address")
    parser.add_argument("--port", type=int, default=18766, help="localhost HTTP port")
    parser.add_argument("--capture-dir", type=Path, default=BENCH_DIR / "web_recordings")
    gyro_options = parser.add_mutually_exclusive_group()
    gyro_options.add_argument("--gyro-default", type=Path, default=BENCH_DIR / "gyro_default.json",
                              help="host-side IMU calibration JSON for this LiDAR")
    gyro_options.add_argument("--no-host-gyro", action="store_true", help="skip loading host-side bias at startup")
    gyro_options.add_argument("--gyro-session", type=Path, help="restore an exported idle or completed web calibration session")
    args = parser.parse_args()
    try:
        for address in (args.bind, args.source):
            socket.inet_pton(socket.AF_INET, address)
        page = Path(__file__).with_suffix(".html").read_bytes()
        gyro_bias, gyro_mode = ((None, None) if args.no_host_gyro or args.gyro_session is not None
                                else load_gyro_default(args.gyro_default, args.source))
        with ThreadingHTTPServer(("127.0.0.1", args.port), ViewerHandler) as server:
            server.recording = BenchRecording(args.capture_dir, args.source)
            receiver = PreviewReceiver(default_gyro_bias=gyro_bias, default_gyro_mode=gyro_mode,
                                       bind=args.bind, point_port=POINT_PORT, imu_port=IMU_PORT,
                                       source_ip=args.source, on_datagram=server.recording.enqueue)
            try:
                if args.gyro_session is not None:
                    saved = json.loads(args.gyro_session.read_text(encoding="utf-8"))
                    if saved["source_ip"] != args.source:
                        raise ValueError("网页标定会话和雷达地址不匹配")
                    receiver.attitude.restore_calibration(saved["calibration"])
                receiver.start()
                server.receiver = receiver
                server.scan_mode = ScanMode(args.source, args.bind, receiver, server.recording.enqueue)
                try:
                    server.scan_mode.start()
                    server.page = page
                    print(f"Live T100 {args.source} → {args.bind}:60001/60003", flush=True)
                    print(f"http://127.0.0.1:{server.server_port}/", flush=True)
                    server.serve_forever(poll_interval=0.2)
                finally:
                    server.scan_mode.close()
            finally:
                receiver.close()
    except KeyboardInterrupt:
        return
    except (OSError, ValueError, OverflowError, KeyError, TypeError) as exc:
        parser.exit(1, f"Cannot start live viewer: {exc}\n")


if __name__ == "__main__":
    main()
