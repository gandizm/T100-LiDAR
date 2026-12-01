"""Analyze the raw point cloud and IMU in bench_capture.py recordings."""

import argparse
import json
from pathlib import Path
import struct
import zlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal


POINT_DTYPE = np.dtype([("x", "<i4"), ("y", "<i4"), ("z", "<i4"), ("r", "u1"), ("tag", "u1")])
PACKET_DTYPE = np.dtype([("header", "V36"), ("points", POINT_DTYPE, (96,))])
COLORS = {"boot": "#157baa", "full": "#d46128", "restored": "#478454",
          "roi_only": "#7352a6", "target_only": "#d46128"}


def sequence_stats(values):
    steps = np.diff(np.asarray(values, dtype=np.int64)) % 65536
    forward = steps[(steps > 0) & (steps < 32768)]
    return {"gap_slots": int(np.sum(forward - 1)), "duplicates": int(np.sum(steps == 0)),
            "backward": int(np.sum(steps >= 32768))}


def horizontal_gaps(counts):
    empty = counts == 0
    if np.all(empty):
        return [[0, 360, 360]]
    spans = []
    for start in np.flatnonzero(empty & ~np.roll(empty, 1)):
        width = 1
        while empty[(start + width) % 360]:
            width += 1
        spans.append([int(start), int((start + width) % 360), width])
    return sorted(spans, key=lambda span: -span[2])


def measure_imu(rows):
    data = np.asarray(rows)
    ts = (data[:, 0] - data[0, 0]) / 1e9
    motion = data[:, 1:].copy()
    motion[:, 3:] *= 9.80665
    intervals = np.diff(ts)
    fs = float(1 / np.median(intervals[intervals > 0]))
    segments = np.split(np.arange(len(ts)), np.flatnonzero((intervals > 0.02) | (intervals <= 0)) + 1)
    segment = max(segments, key=len)
    grid = np.arange(ts[segment[0]], ts[segment[-1]], 1 / fs)
    uniform = np.column_stack([np.interp(grid, ts[segment], column[segment]) for column in motion.T])
    low, high = 5, min(80, fs * 0.43)
    bandpass = signal.butter(3, [low, high], btype="bandpass", fs=fs, output="sos")
    filtered = signal.sosfiltfilt(bandpass, uniform, axis=0)
    center = filtered[round(fs * 0.2): -round(fs * 0.2)]
    frequency, psd = signal.welch(uniform, fs=fs, axis=0, nperseg=min(len(uniform), 400))
    use_band = (frequency >= low) & (frequency <= high)
    rms = np.sqrt(np.mean(center ** 2, axis=0))
    gyro_psd = psd[:, :3].sum(axis=1)
    acc_psd = psd[:, 3:].sum(axis=1)
    med_acc = np.median(motion[:, 3:], axis=0)
    result = {
        "period_median_hz": fs, "continuous_segment_s": float(grid[-1] - grid[0]),
        "max_device_interval_ms": float(1000 * np.max(intervals)), "median_acc_xyz_m_s2": med_acc.tolist(),
        "median_acc_norm_m_s2": float(np.median(np.linalg.norm(motion[:, 3:], axis=1))),
        "band_hz": [low, high], "gyro_rms_axes_rad_s": rms[:3].tolist(), "acc_rms_axes_m_s2": rms[3:].tolist(),
        "gyro_rms_rad_s": float(np.linalg.norm(rms[:3])), "acc_rms_m_s2": float(np.linalg.norm(rms[3:])),
        "dominant_gyro_hz": float(frequency[use_band][np.argmax(gyro_psd[use_band])]),
        "dominant_acc_hz": float(frequency[use_band][np.argmax(acc_psd[use_band])]),
    }
    return result, (frequency, gyro_psd, acc_psd)


def read_capture(path, elapsed):
    payloads, point_seq, imu_seq, imu, timestamps, intervals = [], [], [], [], [], []
    bad = {"point_header": 0, "imu_header_or_crc": 0}
    udp_bytes = 0
    with path.open("rb") as file:
        header = file.read(24)
        if header[:4] != b"\xd4\xc3\xb2\xa1" or struct.unpack_from("<I", header, 20)[0] != 101:
            raise ValueError(f"Expected little-endian raw IPv4 PCAP in {path}")
        while record := file.read(16):
            _, _, length, original = struct.unpack("<IIII", record)
            packet = file.read(length)
            if length != original or len(packet) != length or packet[0] != 0x45 or packet[9] != 17:
                raise ValueError(f"Unexpected PCAP packet in {path}")
            port = struct.unpack_from("!H", packet, 22)[0]
            payload = packet[28:]
            udp_bytes += len(payload)
            if port == 60001:
                if len(payload) != 1380 or payload[0] != 1 or payload[10] != 1:
                    bad["point_header"] += 1
                    continue
                size, duration, count, seq = struct.unpack_from("<HHHH", payload, 1)
                if size != len(payload) or count != 96:
                    bad["point_header"] += 1
                    continue
                payloads.append(payload)
                point_seq.append(seq)
                timestamps.append(struct.unpack_from("<Q", payload, 28)[0])
                intervals.append(duration)
            elif port == 60003:
                if (len(payload) != 60 or payload[0] != 1 or payload[10] != 0
                        or struct.unpack_from("<H", payload, 1)[0] != 60
                        or struct.unpack_from("<H", payload, 5)[0] != 1
                        or zlib.crc32(payload[28:]) != struct.unpack_from("<I", payload, 24)[0]):
                    bad["imu_header_or_crc"] += 1
                    continue
                imu.append(struct.unpack_from("<Q6f", payload, 28))
                imu_seq.append(struct.unpack_from("<H", payload, 7)[0])
    packed = np.frombuffer(b"".join(payloads), dtype=PACKET_DTYPE)["points"].ravel()
    xyz = np.column_stack([packed[name] for name in ("x", "y", "z")]).astype(np.float32) * 0.001
    distance = np.linalg.norm(xyz, axis=1)
    valid = (distance > 0.05) & (distance < 100)
    xyz = xyz[valid]
    azimuth = np.degrees(np.arctan2(xyz[:, 1], xyz[:, 0])) % 360
    elevation = np.degrees(np.arctan2(xyz[:, 2], np.hypot(xyz[:, 0], xyz[:, 1])))
    counts = np.histogram(azimuth, bins=360, range=(0, 360))[0]
    imu_stats, spectrum = measure_imu(imu)
    statistics = {
        "elapsed_s": elapsed, "point_packets": len(payloads), "imu_packets_crc_valid": len(imu),
        "point_pps": len(payloads) / elapsed, "imu_pps": len(imu) / elapsed,
        "udp_payload_mbps": udp_bytes * 8 / elapsed / 1e6,
        "raw_points": len(packed), "valid_points": len(xyz), "valid_points_per_s": len(xyz) / elapsed,
        "valid_fraction": len(xyz) / len(packed), "bad_packets": bad,
        "point_sequence": sequence_stats(point_seq), "imu_sequence": sequence_stats(imu_seq),
        "point_device_time_span_s": (timestamps[-1] - timestamps[0]) / 1e9,
        "point_time_interval_nonzero_fraction": float(np.count_nonzero(intervals) / len(intervals)),
        "point_time_interval_values": list(map(int, np.unique(intervals))),
        "covered_azimuth_bins": int(np.count_nonzero(counts)), "gaps_deg": horizontal_gaps(counts),
        "elevation_min_max_deg": [float(elevation.min()), float(elevation.max())],
        "distance_min_max_m": [float(distance[valid].min()), float(distance[valid].max())],
        "imu": imu_stats,
    }
    return statistics, xyz, azimuth, elevation, counts, spectrum


def compare_plane(data):
    """Choose a flat region in the boot capture and apply the same fit and ROI to all modes."""
    _, xyz, yaw, pitch, _, _ = data["boot"]
    common_azimuth = np.logical_and.reduce([item[4] > 0 for item in data.values()])
    best = None
    for a in range(0, 360, 12):
        if not np.all(common_azimuth[a:a + 12]):
            continue
        for e in range(-12, 60, 12):
            mask = (yaw >= a) & (yaw < a + 12) & (pitch >= e) & (pitch < e + 12)
            points = xyz[mask]
            if (len(points) < 400 or len(np.unique(yaw[mask].astype(int))) < 10
                    or np.linalg.norm(np.median(points, axis=0)) < 0.65):
                continue
            for _ in range(3):
                center = np.mean(points, axis=0)
                centered = points - center
                eigen, axes = np.linalg.eigh(centered.T @ centered / len(points))
                normal = axes[:, 0]
                residual = np.abs(centered @ normal)
                points = points[residual <= max(0.006, np.quantile(residual, .86))]
            if eigen[1] < 0.0015:
                continue
            key = float(np.quantile(np.abs((xyz[mask] - center) @ normal), .90))
            if best is None or key < best[0]:
                best = key, center, normal, a, e
    if best is None:
        return None
    _, center, normal, yaw_start, pitch_start = best
    residuals = {}
    for key, (_, xyz, yaw, pitch, _, _) in data.items():
        take = (yaw >= yaw_start) & (yaw < yaw_start + 12) & (pitch >= pitch_start) & (pitch < pitch_start + 12)
        delta = (xyz[take] - center) @ normal * 1000
        if len(delta):
            p05, median, p95 = np.quantile(delta, [.05, .5, .95])
            residuals[key] = {"points": len(delta), "central_90_width_mm": float(p95 - p05),
                              "median_mm": float(median), "absolute_p90_mm": float(np.quantile(np.abs(delta), .90))}
    return {"yaw": [yaw_start, yaw_start + 12], "pitch": [pitch_start, pitch_start + 12],
            "center_m": center.tolist(), "normal": normal.tolist(), "results": residuals}


def render(data, out):
    palette = COLORS
    fig, axes = plt.subplots(2, len(data), figsize=(4.8 * len(data), 8), layout="constrained")
    limit = max(1.0, max(float(np.quantile(np.abs(entry[1][:, :2]), .985)) for entry in data.values()))
    for (label, (metrics, points, azimuth, elevation, _, _)), top, angular in zip(data.items(), *axes):
        stride = max(1, len(points) // 40_000)
        samples = points[::stride]
        top.scatter(-samples[:, 1], samples[:, 0], s=0.9, alpha=0.35, color=palette[label], linewidths=0)
        top.scatter([0], [0], c="black", s=18, marker="+")
        top.set(xlim=(-limit, limit), ylim=(-limit, limit), xlabel="Right (m)", ylabel="Forward (m)",
                title=f"{label.upper()} | {metrics['valid_points_per_s']/1000:.1f}k valid points/s")
        top.set_aspect("equal")
        top.grid(alpha=.2)
        histogram = angular.hist2d(azimuth, elevation, bins=(360, 76), range=((0, 360), (-15, 61)),
                                   norm=matplotlib.colors.LogNorm(vmin=1, vmax=1000), cmap="viridis")
        angular.set(xlabel="Azimuth (deg, +left)", ylabel="Elevation (deg)",
                    title=f"{metrics['covered_azimuth_bins']}/360 azimuth bins with returns",
                    xticks=(0, 90, 180, 270, 360))
    fig.colorbar(histogram[3], ax=list(axes[1]), label="Returns per 1 degree × 1 degree bin")
    fig.savefig(out / "pointcloud_ab.png", dpi=150)
    plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), layout="constrained")
    for label, (_, _, _, _, _, spec) in data.items():
        freq, gyro, acc = spec
        for ax, power in zip(axes, (gyro, acc)):
            ax.semilogy(freq[1:], power[1:], label=label, color=palette[label])
    for ax, name, unit in zip(axes, ("Gyroscope", "Accelerometer"), ("(rad/s)²/Hz", "(m/s²)²/Hz")):
        ax.set(xlim=(5, 90), xlabel="Frequency (Hz)", ylabel=unit, title=f"{name} | sum of XYZ spectra")
        ax.grid(alpha=.25)
        ax.legend()
    fig.savefig(out / "imu_vibration.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture_directory", type=Path)
    args = parser.parse_args()
    out = args.capture_directory
    run = json.loads((out / "capture.json").read_text(encoding="utf-8"))
    data = {mode: read_capture(out / details["file"], details["seconds"])
            for mode, details in run["captures"].items()}
    run["measurements"] = {mode: item[0] for mode, item in data.items()}
    if len(data) >= 2:
        boot_gap = data["boot"][0]["gaps_deg"]
        if boot_gap:
            start, stop, width = boot_gap[0]
            for mode, (metrics, _, azimuth, _, _, _) in data.items():
                inside = np.count_nonzero((azimuth - start) % 360 < width)
                metrics["boot_gap_comparison"] = {
                    "sector_deg": [start, stop],
                    "inside_valid_per_s": inside / metrics["elapsed_s"],
                    "outside_valid_per_s": (len(azimuth) - inside) / metrics["elapsed_s"],
                }
        run["common_plane"] = compare_plane(data)
        first = np.asarray(run["measurements"]["boot"]["imu"]["median_acc_xyz_m_s2"])
        run["relative_gravity_angle_deg"] = {}
        for key, metrics in run["measurements"].items():
            if key != "boot":
                second = np.asarray(metrics["imu"]["median_acc_xyz_m_s2"])
                cos = np.dot(first, second) / np.linalg.norm(first) / np.linalg.norm(second)
                run["relative_gravity_angle_deg"][key] = float(np.degrees(np.arccos(np.clip(cos, -1, 1))))
        render(data, out)
    (out / "measurements.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(run, indent=2))


if __name__ == "__main__":
    main()
