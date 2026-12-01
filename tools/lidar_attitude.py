"""Six-axis attitude for the viewer. Gravity corrects tilt, leaving heading relative."""

import math
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import time
from uuid import uuid4

from gyro_calibration import CALIBRATION_DURATIONS, estimate_calibration


CALIBRATION_WORKER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="imu-calibration")


def multiply(a, b):
    w, x, y, z = a
    u, i, j, k = b
    return (w*u - x*i - y*j - z*k, w*i + x*u + y*k - z*j,
            w*j - x*k + y*u + z*i, w*k + x*j - y*i + z*u)


def normalize(vector):
    length = math.hypot(*vector)
    return tuple(v / length for v in vector)


def step(angular_velocity, seconds):
    speed = math.hypot(*angular_velocity)
    if speed < 1e-12:
        return (1.0, 0.0, 0.0, 0.0)
    angle = speed * seconds * 0.5
    factor = math.sin(angle) / speed
    return (math.cos(angle), *(v * factor for v in angular_velocity))


def rotate(q, v):
    w, x, y, z = q
    return multiply(multiply(q, (0.0, *v)), (w, -x, -y, -z))[1:]


class Attitude:
    """Body-to-world quaternion with a gravity reference and no heading reference."""

    def __init__(self, default_bias=None, default_mode=None):
        self.q = None
        self.previous_ns = None
        self.epoch = 0
        self.bias = default_bias
        self.bias_source = None if default_bias is None else "default"
        self.bias_mode = default_mode
        self.bias_temperature = None
        self.work_mode = None
        self.candidate_bias = None
        self.candidate_id = None
        self.calibration_samples = None
        self.calibration_start_ns = None
        self.calibration_result = "unavailable" if default_bias is None else "ready"
        self.calibration_duration = CALIBRATION_DURATIONS[0]
        self.calibration_elapsed = 0.0
        self.calibration_total = 0
        self.calibration_plot = []
        self.calibration_report = None
        self.calibration_future = None
        self.calibration_mode = None
        self.calibration_started_at = None
        self.calibration_started_monotonic = None
        self.calibration_temperature = []

    def reset(self):
        self.q = None
        self.previous_ns = None
        self.epoch += 1
        if self.calibration_samples is not None:
            self.finish_calibration("interrupted")

    def set_work_mode(self, mode):
        if mode == self.work_mode:
            return
        self.work_mode = mode
        if self.calibration_samples is not None:
            self.finish_calibration("interrupted")

    def start_calibration(self, duration=CALIBRATION_DURATIONS[0]):
        self.poll_calibration()
        if self.calibration_samples is not None or self.calibration_future is not None:
            raise ValueError("陀螺零偏正在标定")
        if type(duration) is not int or duration not in CALIBRATION_DURATIONS:
            raise ValueError("标定时长必须为 4、60 或 300 秒")
        if self.work_mode not in (1, 2):
            raise ValueError("等待雷达工作模式回读后再采集")
        self.candidate_bias = None
        self.candidate_id = None
        self.calibration_samples = []
        self.calibration_start_ns = None
        self.calibration_result = "collecting"
        self.calibration_duration = duration
        self.calibration_elapsed = 0.0
        self.calibration_total = 0
        self.calibration_plot = []
        self.calibration_report = None
        self.calibration_mode = self.work_mode
        self.calibration_started_at = datetime.now(timezone.utc).isoformat()
        self.calibration_started_monotonic = time.monotonic()
        self.calibration_temperature = []

    def observe_temperature(self, celsius, received_at):
        if self.calibration_samples is not None:
            elapsed = max(0.0, received_at - self.calibration_started_monotonic)
            self.calibration_temperature.append([round(elapsed, 3), celsius])

    def apply_calibration(self, candidate_id):
        self.poll_calibration()
        if self.candidate_bias is None or self.candidate_id != candidate_id:
            raise ValueError("该零偏候选已过期，请重新标定")
        if self.calibration_mode is None or self.calibration_mode != self.work_mode:
            raise ValueError("请在本次标定的工作模式下应用零偏")
        self.bias = self.candidate_bias
        self.bias_source = "manual"
        self.bias_mode = self.calibration_mode
        self.bias_temperature = self.temperature_summary()
        self.candidate_bias = None
        self.candidate_id = None
        self.calibration_result = "ready"

    def finish_calibration(self, result):
        self.calibration_samples = None
        self.calibration_start_ns = None
        self.calibration_result = result

    def stop_calibration(self):
        if self.calibration_future is not None:
            self.calibration_future.cancel()
            self.calibration_future = None
        elif self.calibration_samples is None:
            return
        self.finish_calibration("stopped")

    def clear_calibration(self):
        self.poll_calibration()
        if self.calibration_samples is not None or self.calibration_future is not None:
            raise ValueError("请先停止标定")
        self.candidate_bias = None
        self.candidate_id = None
        self.calibration_report = None
        self.calibration_plot.clear()
        self.calibration_mode = None
        self.calibration_started_at = None
        self.calibration_temperature.clear()
        self.calibration_elapsed = 0.0
        self.calibration_total = 0
        self.calibration_result = "unavailable" if self.bias is None else "ready"

    def restore_calibration(self, saved):
        status = saved["state"]
        if status not in ("pending", "ready", "unavailable", "stopped", "interrupted", "motion"):
            raise ValueError("请先结束采集或分析，再恢复网页会话")
        duration, elapsed, samples = (saved[key] for key in ("duration_s", "elapsed_s", "samples"))
        if duration not in CALIBRATION_DURATIONS or not 0 <= elapsed <= duration or not 0 <= samples <= 1_000_000:
            raise ValueError("无效标定会话进度")
        trace = saved["trace_deg_s"]
        if len(trace) > 202 or any(len(row) != 4 or not all(math.isfinite(value) for value in row) for row in trace):
            raise ValueError("无效标定会话曲线")
        bias = saved["bias_deg_s"]
        candidate = saved["candidate_deg_s"]
        for values in (bias, candidate):
            if values is not None and (len(values) != 3 or not all(math.isfinite(value) for value in values)):
                raise ValueError("无效标定会话零偏")
        candidate_id = saved["candidate_id"]
        if status == "pending" and (candidate is None or not isinstance(candidate_id, str) or len(candidate_id) != 32):
            raise ValueError("标定会话缺少待确认结果")
        self.bias = None if bias is None else tuple(map(math.radians, bias))
        self.bias_source = saved["bias_source"]
        self.bias_mode = saved.get("bias_work_mode")
        self.bias_temperature = saved.get("bias_temperature")
        self.calibration_result = status
        self.calibration_duration = duration
        self.calibration_elapsed = elapsed
        self.calibration_total = samples
        self.calibration_plot = [[row[0], 1, *map(math.radians, row[1:])] for row in trace]
        self.calibration_report = saved["report"]
        self.calibration_mode = saved.get("work_mode")
        self.calibration_started_at = saved.get("started_at_utc")
        temperature = saved.get("temperature_trace_c", [])
        if any(len(row) != 2 or not all(math.isfinite(value) for value in row) for row in temperature):
            raise ValueError("无效标定会话温度曲线")
        self.calibration_temperature = temperature
        self.candidate_bias = tuple(map(math.radians, candidate)) if status == "pending" else None
        self.candidate_id = candidate_id if status == "pending" else None

    def poll_calibration(self):
        future = self.calibration_future
        if future is None or not future.done():
            return
        self.calibration_future = None
        try:
            self.calibration_report = future.result()
        except (ArithmeticError, ValueError):
            self.calibration_result = "interrupted"
            return
        self.calibration_result = self.calibration_report["state"]
        if self.calibration_result == "pending":
            self.candidate_bias = self.calibration_report["bias_rad_s"]
            self.candidate_id = uuid4().hex

    def calibration_status(self, *, detail=False):
        self.poll_calibration()
        result = {
            "state": self.calibration_result,
            "duration_s": self.calibration_duration,
            "elapsed_s": min(self.calibration_elapsed, self.calibration_duration),
            "remaining_s": max(0.0, self.calibration_duration - self.calibration_elapsed)
            if self.calibration_samples is not None else None,
            "samples": self.calibration_total,
            "bias_deg_s": None if self.bias is None else [math.degrees(value) for value in self.bias],
            "bias_source": self.bias_source,
            "bias_active": self.active_bias() is not None,
            "bias_work_mode": self.bias_mode,
            "bias_temperature": self.bias_temperature,
            "candidate_deg_s": None if self.candidate_bias is None else [math.degrees(value) for value in self.candidate_bias],
            "candidate_id": self.candidate_id,
            "work_mode": self.calibration_mode,
            "active_work_mode": self.work_mode,
        }
        if detail:
            result["started_at_utc"] = self.calibration_started_at
            result["temperature_source"] = "core_temp_0x8007"
            result["temperature"] = self.temperature_summary()
            result["temperature_trace_c"] = self.calibration_temperature.copy()
            result["report"] = self.calibration_report
            result["trace_deg_s"] = [[row[0], *(math.degrees(total / row[1]) for total in row[2:])]
                                     for row in self.calibration_plot]
        return result

    def temperature_summary(self):
        samples = self.calibration_temperature
        if not samples:
            return None
        values = [row[1] for row in samples]
        return {"first_c": values[0], "last_c": values[-1], "min_c": min(values),
                "max_c": max(values), "samples": len(values)}

    def active_bias(self):
        return self.bias if self.work_mode is not None and self.work_mode == self.bias_mode else None

    def corrected_rate(self, gyro):
        bias = self.active_bias()
        if bias is None:
            return gyro
        return tuple(value - zero for value, zero in zip(gyro, bias))

    def observe_calibration(self, timestamp_ns, acc_g, gyro, interval):
        if self.calibration_start_ns is None:
            self.calibration_start_ns = timestamp_ns
        elif interval is None or interval > 0.08:
            self.finish_calibration("interrupted")
            return
        self.calibration_samples.append((timestamp_ns, acc_g, gyro))
        self.calibration_elapsed = (timestamp_ns - self.calibration_start_ns) * 1e-9
        self.calibration_total += 1
        spacing = self.calibration_duration / 200
        bucket = int(self.calibration_elapsed / spacing) * spacing
        if not self.calibration_plot or self.calibration_plot[-1][0] != bucket:
            self.calibration_plot.append([bucket, 0, 0.0, 0.0, 0.0])
        plotted = self.calibration_plot[-1]
        plotted[1] += 1
        for axis in range(3):
            plotted[axis + 2] += gyro[axis]
        if self.calibration_elapsed < self.calibration_duration:
            return
        self.calibration_future = CALIBRATION_WORKER.submit(estimate_calibration, self.calibration_samples, self.active_bias())
        self.finish_calibration("analyzing")

    def update(self, timestamp_ns, acc_g, gyro):
        if not all(math.isfinite(value) for value in (*acc_g, *gyro)):
            return
        interval = None if self.previous_ns is None else (timestamp_ns - self.previous_ns) * 1e-9
        if interval is not None and -0.04 <= interval <= 0:
            return
        if interval is not None and (interval < 0 or interval > 0.15):
            self.reset()
            interval = None
        self.previous_ns = timestamp_ns
        if self.calibration_samples is not None:
            self.observe_calibration(timestamp_ns, acc_g, gyro, interval)
        corrected = self.corrected_rate(gyro)
        magnitude = math.hypot(*acc_g)
        gravity_usable = 0.85 <= magnitude <= 1.15
        if self.q is None:
            if gravity_usable and math.hypot(*corrected) < 0.35:
                x, y, z = normalize(acc_g)
                self.q = normalize((1 + z, y, -x, 0)) if z > -0.999999 else (0.0, 1.0, 0.0, 0.0)
            return
        if interval is None:
            return

        self.q = normalize(multiply(self.q, step(corrected, interval)))
        if gravity_usable:
            # Cross the measured up vector in the world frame with +Z. No heading correction.
            gx, gy, _ = rotate(self.q, normalize(acc_g))
            correction = step((gy, -gx, 0.0), 1.8 * interval)
            self.q = normalize(multiply(correction, self.q))

    def up_in_body(self):
        if self.q is None:
            return None
        w, x, y, z = self.q
        return (2*(x*z - w*y), 2*(y*z + w*x), 1 - 2*(x*x + y*y))
