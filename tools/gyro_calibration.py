"""Stationary gyro bias and time-domain noise estimates from device-timed samples."""

from bisect import bisect_right
import math
from statistics import fmean, median, stdev


CALIBRATION_DURATIONS = (4, 60, 300)
TAU_SECONDS = (0.02, 0.04, 0.08, 0.16, 0.32, 0.64, 1.28, 2.5, 5.0, 10.0, 20.0)


def mean_vector(vectors):
    return tuple(fmean(axis) for axis in zip(*vectors))


def stationary_bias(samples, previous_bias):
    """Return the gyro mean only when acceleration and rotation look stationary."""
    if len(samples) < 8:
        return None
    accelerations, rates = zip(*samples)
    gravity = mean_vector(accelerations)
    bias = mean_vector(rates)
    if not 0.9 <= math.hypot(*gravity) <= 1.1:
        return None
    reference = previous_bias if previous_bias is not None else (0.0, 0.0, 0.0)
    if math.dist(bias, reference) > math.radians(1.5 if previous_bias is not None else 5.0):
        return None
    accel_deviation = [math.dist(sample, gravity) for sample in accelerations]
    gyro_deviation = [math.dist(sample, bias) for sample in rates]
    if max(accel_deviation) > 0.10 or max(gyro_deviation) > math.radians(5):
        return None
    if (math.hypot(*accel_deviation) > 0.035 * math.sqrt(len(samples))
            or math.hypot(*gyro_deviation) > math.radians(0.9) * math.sqrt(len(samples))):
        return None
    block = len(samples) // 4
    beginning = mean_vector(accelerations[:block])
    ending = mean_vector(accelerations[-block:])
    if not min(math.hypot(*beginning), math.hypot(*ending)) > 0.5:
        return None
    start_up = tuple(value / math.hypot(*beginning) for value in beginning)
    end_up = tuple(value / math.hypot(*ending) for value in ending)
    if math.dist(start_up, end_up) > math.radians(1):
        return None
    return bias


def contiguous_runs(samples, interval):
    start = 0
    for index in range(1, len(samples)):
        gap = (samples[index][0] - samples[index - 1][0]) * 1e-9
        if gap <= 0 or gap > 1.8 * interval:
            if index - start >= 3:
                yield samples[start:index]
            start = index
    if len(samples) - start >= 3:
        yield samples[start:]


def angle_series(run):
    times = [(timestamp - run[0][0]) * 1e-9 for timestamp, _, _ in run]
    angles = [(0.0, 0.0, 0.0)]
    for index in range(1, len(run)):
        dt = times[index] - times[index - 1]
        angles.append(tuple(angle + math.degrees((a + b) * dt / 2)
                            for angle, a, b in zip(angles[-1], run[index - 1][2], run[index][2])))
    return times, angles


def interpolated_angle(times, angles, when):
    index = min(bisect_right(times, when) - 1, len(times) - 2)
    weight = (when - times[index]) / (times[index + 1] - times[index])
    return tuple(a + weight * (b - a) for a, b in zip(angles[index], angles[index + 1]))


def allan_deviation(segments, interval):
    """Overlapping rate deviation at time lags, using integrated angle on each run."""
    series = [angle_series(run) for segment in segments for run in contiguous_runs(segment, interval)]
    rows = []
    for tau in TAU_SECONDS:
        if tau < 3 * interval or sum(int(times[-1] / (2 * tau)) for times, _ in series) < 6:
            continue
        totals = [0.0, 0.0, 0.0]
        windows = 0
        stride = max(interval, tau / 4)
        for times, angles in series:
            latest = times[-1] - 2 * tau
            if latest < 0:
                continue
            for index in range(int(latest / stride) + 1):
                t = index * stride
                a = interpolated_angle(times, angles, t)
                b = interpolated_angle(times, angles, t + tau)
                c = interpolated_angle(times, angles, t + 2 * tau)
                for axis in range(3):
                    totals[axis] += (c[axis] - 2*b[axis] + a[axis]) ** 2
                windows += 1
        if windows:
            rows.append({"tau_s": tau, "sigma_deg_s": [math.sqrt(value / (2 * windows)) / tau
                                                        for value in totals], "windows": windows})
    return rows


def angular_random_walk(rows, axis):
    """Estimate °/√h only over a short-scale region with white-rate-noise slope."""
    points = [(math.log(row["tau_s"]), math.log(row["sigma_deg_s"][axis]))
              for row in rows if row["tau_s"] <= 1.28 and row["sigma_deg_s"][axis] > 0]
    fits = []
    for start in range(len(points) - 2):
        for stop in range(start + 3, len(points) + 1):
            xs, ys = zip(*points[start:stop])
            x0, y0 = fmean(xs), fmean(ys)
            slope = sum((x - x0)*(y - y0) for x, y in zip(xs, ys)) / sum((x - x0)**2 for x in xs)
            residual = max(abs(y - y0 - slope*(x - x0)) for x, y in zip(xs, ys))
            if abs(slope + 0.5) <= 0.15 and residual <= 0.18:
                arw = 60 * math.exp(fmean(y + 0.5*x for x, y in zip(xs, ys)))
                fits.append((stop - start, -residual, arw, slope, xs[0], xs[-1]))
    if not fits:
        return None
    _, _, arw, slope, first, last = max(fits)
    return {"deg_sqrt_h": arw, "slope": slope, "tau_start_s": math.exp(first), "tau_end_s": math.exp(last)}


def estimate_calibration(samples, previous_bias=None):
    """Find usable stationary blocks without treating noisy drift as a fixed offset."""
    if len(samples) < 100:
        return {"state": "interrupted", "samples": len(samples)}
    times = [record[0] for record in samples]
    scale = 1e-9
    elapsed = (times[-1] - times[0]) * scale
    intervals = [(b-a) * scale for a, b in zip(times, times[1:])]
    if min(intervals) <= 0 or elapsed < 3.8:
        return {"state": "interrupted", "samples": len(samples)}
    interval = median(intervals)
    block_length = 5.0
    blocks = []
    first = 0
    for index, timestamp in enumerate(times):
        if (timestamp - times[first]) * scale >= block_length:
            blocks.append(samples[first:index])
            first = index
    if not blocks or (times[-1] - times[first]) * scale >= block_length * 0.7:
        blocks.append(samples[first:])

    stable_blocks = []
    segments = []
    current_run = []
    for block in blocks:
        duration = (block[-1][0] - block[0][0]) * scale
        bias = stationary_bias([sample[1:] for sample in block], previous_bias)
        if bias is not None and len(block) * interval >= 0.90 * duration:
            stable_blocks.append(bias)
            current_run.extend(block)
        elif current_run:
            segments.append(current_run)
            current_run = []
    if current_run:
        segments.append(current_run)
    clean = [sample for segment in segments for sample in segment]
    meta = {"samples": len(samples), "accepted_samples": len(clean), "elapsed_s": elapsed,
            "sample_rate_hz": (len(samples) - 1) / elapsed, "median_interval_s": interval,
            "max_gap_s": max(intervals), "blocks": len(blocks), "accepted_blocks": len(stable_blocks)}
    if len(clean) < 0.8 * len(samples):
        return {"state": "motion", **meta}
    bias = stationary_bias([sample[1:] for sample in clean], previous_bias)
    if bias is None:
        return {"state": "motion", **meta}
    acc = mean_vector(sample[1] for sample in clean)
    up = tuple(value / math.hypot(*acc) for value in acc)
    curve = allan_deviation(segments, interval)
    return {"state": "pending", **meta, "bias_rad_s": bias,
            "bias_deg_s": [math.degrees(value) for value in bias],
            "bias_block_std_deg_s": [math.degrees(stdev(axis)) for axis in zip(*stable_blocks)]
            if len(stable_blocks) > 1 else None,
            "acc_mean_g": acc, "acc_norm_g": math.hypot(*acc),
            "yaw_bias_deg_min": 60 * math.degrees(sum(a*b for a, b in zip(up, bias))),
            "allan": curve, "arw": [angular_random_walk(curve, axis) if elapsed >= 20 else None for axis in range(3)]}
