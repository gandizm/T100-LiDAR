"""Compare time-resolved LiDAR returns and audit device clocks in UDP PCAPs."""

import argparse
from collections import Counter
import json
from pathlib import Path
import struct
import zlib

import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import find_peaks


POINT = np.dtype([("x", "<i4"), ("y", "<i4"), ("z", "<i4"), ("tail", "V2")])
PACKET = np.dtype([("head", "V36"), ("points", POINT, (96,))])
WINDOWS_MS = (20, 40, 100, 500)
TICK_NS = 500_000
MAX_LAG = 4000


def read_capture(path):
    headers = {60001: [], 60003: []}
    point_payloads = []
    bad = Counter()
    with path.open("rb") as source:
        header = source.read(24)
        if len(header) != 24 or header[:4] != b"\xd4\xc3\xb2\xa1" or struct.unpack_from("<I", header, 20)[0] != 101:
            raise ValueError(f"{path}: expected little-endian IPv4 UDP PCAP")
        while record := source.read(16):
            seconds, micros, length, _ = struct.unpack("<IIII", record)
            data = source.read(length)
            if length != len(data) or len(data) < 28 or data[0] != 0x45 or data[9] != 17:
                raise ValueError(f"{path}: unexpected IPv4 record")
            port = struct.unpack_from("!H", data, 22)[0]
            if port not in headers:
                continue
            payload = data[28:]
            expected = 1380 if port == 60001 else 60
            if len(payload) != expected or payload[0] != 1:
                bad[port] += 1
                continue
            duration, slots, seq = struct.unpack_from("<HHH", payload, 3)
            if (payload[10], slots) != ((1, 96) if port == 60001 else (0, 1)):
                bad[port] += 1
                continue
            if port == 60003 and zlib.crc32(payload[28:]) != struct.unpack_from("<I", payload, 24)[0]:
                bad[port] += 1
                continue
            timestamp = struct.unpack_from("<Q", payload, 28)[0]
            headers[port].append((timestamp, payload[11], duration, seq, seconds * 10**9 + micros * 1000))
            if port == 60001:
                point_payloads.append(payload)
    return {p: np.asarray(h, dtype=np.int64).reshape(-1, 5) for p, h in headers.items()}, point_payloads, bad


def clock_stats(header):
    if not len(header):
        return {"packets": 0}
    ns, clocks, duration, seq, host = header.T
    changes = np.flatnonzero(clocks[1:] != clocks[:-1]) + 1
    step = np.diff(ns)
    seq_step = np.diff(seq) % 65536
    forward = (seq_step > 0) & (seq_step < 32768)
    same_clock = (clocks[1:] == clocks[:-1]) & (step > 0)
    single_gaps = step[same_clock & (seq_step == 1)] * 1e-3
    if not len(single_gaps):
        single_gaps = step[same_clock] * 1e-3
    info = {
        "packets": len(ns), "time_type_counts": dict(Counter(map(int, clocks))),
        "first_ns": int(ns[0]), "last_ns": int(ns[-1]),
        "backward": int((step < 0).sum()), "duplicate_times": int((step == 0).sum()),
        "sequence_missing": int((seq_step[forward] - 1).sum()),
        "sequence_backward": int((seq_step >= 32768).sum()),
        "device_step_us_p05_p50_p95": np.percentile(single_gaps, [5, 50, 95]).tolist() if len(single_gaps) else [],
        "duration_field_values_us": (np.unique(duration) / 10).tolist(),
        "type_transitions": [{"host_elapsed_s": float((host[i] - host[0]) / 1e9),
                              "from": int(clocks[i - 1]), "to": int(clocks[i]),
                              "device_jump_s": float(step[i - 1] / 1e9)} for i in changes],
    }
    discontinuities = np.flatnonzero((step < 0) | (step > 100_000_000))
    info["discontinuities"] = [
        {"host_elapsed_s": float((host[i + 1] - host[0]) / 1e9), "device_step_ms": float(step[i] / 1e6),
         "time_type_before": int(clocks[i]), "time_type_after": int(clocks[i + 1]),
         "sequence_before": int(seq[i]), "sequence_after": int(seq[i + 1])}
        for i in discontinuities[:64]
    ]
    if len(ns) > 1 and not len(changes):
        info["host_elapsed_s"] = float((host[-1] - host[0]) / 1e9)
        info["device_elapsed_s"] = float((ns[-1] - ns[0]) / 1e9)
    if np.any(clocks == 1):
        offset = (ns[clocks == 1] - host[clocks == 1]) / 1e9
        info["ptp_minus_host_utc_s_p05_p50_p95"] = np.percentile(offset, [5, 50, 95]).tolist()
    return info


def shared_clock(points, imu):
    if not len(points) or len(imu) < 2:
        return {}
    point_time, imu_time = points[:, 0], imu[:, 0]
    same_source = set(points[:, 1]) == set(imu[:, 1]) and len(set(imu[:, 1])) == 1
    if not same_source or np.any(np.diff(imu_time) < 0) or np.any(np.diff(point_time) < 0):
        return {}
    valid = (point_time >= imu_time[0]) & (point_time <= imu_time[-1])
    if not valid.any():
        return {"point_packet_bracket_fraction": 0.0}
    p = point_time[valid]
    pos = np.searchsorted(imu_time, p).clip(1, len(imu_time) - 1)
    distance = np.minimum(p - imu_time[pos - 1], imu_time[pos] - p)
    return {"point_packet_bracket_fraction": float(valid.mean()),
            "nearest_imu_ms_p50_p95_max": (np.percentile(distance, [50, 95, 100]) / 1e6).tolist()}


def project(points, payloads):
    packed = np.frombuffer(b"".join(payloads), dtype=PACKET)["points"]
    x, y, z = (packed[k].astype(np.float32) for k in ("x", "y", "z"))
    horizontal = np.hypot(x, y)
    radius = np.hypot(horizontal, z)
    valid = (radius >= 200) & (radius <= 30000)
    slot = np.arange(96) / 96
    estimated_time = (points[:, 0] - points[0, 0])[:, None] + points[:, 2, None] * 100 * slot
    times = estimated_time[valid].astype(np.int64)
    order = np.argsort(times, kind="stable")
    return (times[order], np.degrees(np.arctan2(y, x))[valid][order] % 360,
            np.degrees(np.arctan2(z, horizontal))[valid][order])


def cell_ids(azimuth, elevation, degrees):
    return (np.floor(azimuth / degrees).astype(np.int64) * round(181 / degrees)
            + np.floor((elevation + 90) / degrees).astype(np.int64))


def window_stats(times, cells, elevation, total_ns):
    result = {}
    for width in WINDOWS_MS:
        window_ns = width * 10**6
        breaks = np.searchsorted(times, np.arange(total_ns // window_ns + 1) * window_ns)
        slices = [np.unique(cells[a:b]) for a, b in zip(breaks, breaks[1:])]
        elevation_spans = []
        for a, b in zip(breaks, breaks[1:]):
            if b > a:
                low, high = np.percentile(elevation[a:b], [5, 95])
                elevation_spans.append(high - low)
        overlap = []
        for first, second in zip(slices, slices[1:]):
            common = len(np.intersect1d(first, second, assume_unique=True))
            total = len(first) + len(second) - common
            if total:
                overlap.append(common / total)
        result[width] = {
            "angle_cells_median": float(np.median([len(s) for s in slices])),
            "returns_median": float(np.median(np.diff(breaks))),
            "adjacent_jaccard_median": float(np.median(overlap)) if overlap else None,
            "elevation_p05_p95_span_median_deg": float(np.median(elevation_spans)) if elevation_spans else None,
        }
    return result


def recurrence(times, cells):
    """Fraction of observed angular cells revisited at the same 0.5 ms phase."""
    ticks = times // TICK_NS
    duration = int(ticks[-1]) + 1
    occupied = np.unique(cells * duration + ticks)
    grouped = np.split(occupied % duration, np.flatnonzero(np.diff(occupied // duration)) + 1)
    histogram = np.zeros(MAX_LAG + 1, dtype=np.int64)
    triangles = {}
    for sequence in grouped:
        size = len(sequence)
        if size < 2:
            continue
        if size not in triangles:
            triangles[size] = np.triu_indices(size, 1)
        early, late = triangles[size]
        lag = sequence[late] - sequence[early]
        histogram += np.bincount(lag[lag <= MAX_LAG], minlength=MAX_LAG + 1)
    time_order = np.sort(occupied % duration)
    opportunities = np.searchsorted(time_order, duration - np.arange(MAX_LAG + 1))
    score = histogram / np.maximum(opportunities, 1)
    background = median_filter(score, size=41)
    peaks, properties = find_peaks(score[10:], distance=8, prominence=0.0003)
    peaks += 10
    strongest = peaks[np.argsort(properties["prominences"])[-12:][::-1]]
    reports = [{"lag_ms": float(i / 2), "match_percent": float(100 * score[i]),
                "local_background_percent": float(100 * background[i])} for i in strongest]
    return reports, score


def phase_overlap(times, cells, lag_ms, width_ms=40):
    """Overlap of equal-duration windows separated by the measured peak lag."""
    width = width_ms * 10**6
    lag = int(round(lag_ms * 10**6))
    start = np.arange(0, int(times[-1]) - lag - width, width)
    windows = np.searchsorted(times, np.column_stack((start, start + width, start + lag, start + lag + width)))
    overlap = []
    for a, b, c, d in windows:
        first, second = np.unique(cells[a:b]), np.unique(cells[c:d])
        common = len(np.intersect1d(first, second, assume_unique=True))
        union = len(first) + len(second) - common
        if union:
            overlap.append(common / union)
    return np.percentile(overlap, [10, 50, 90]).tolist() if overlap else []


def run(paths, output, clocks_only):
    states = {}
    trajectories = []
    for path in paths:
        headers, payloads, bad = read_capture(path)
        point, imu = headers[60001], headers[60003]
        info = states[path.stem] = {
            "file": str(path), "point_clock": clock_stats(point), "imu_clock": clock_stats(imu),
            "bad_packets": dict(bad), "point_imu_clock_overlap": shared_clock(point, imu),
        }
        if clocks_only:
            continue
        if len(point) < 1000 or np.any(np.diff(point[:, 0]) < 0) or len(set(point[:, 1])) != 1:
            raise ValueError(f"{path}: trajectory comparison needs a continuous device clock")
        times, az, el = project(point, payloads)
        if len(times) == 0:
            raise ValueError(f"{path}: no valid returns between 0.2 m and 30 m")
        total_ns = int(point[-1, 0] - point[0, 0])
        scores = {}
        info["grid"] = {}
        for scale in (0.1, 0.25):
            cells = cell_ids(az, el, scale)
            peaks, scores[scale] = recurrence(times, cells)
            summary = {"windows": window_stats(times, cells, el, total_ns), "recurrence": peaks}
            if peaks:
                summary["strongest_lag_40ms_jaccard_p10_p50_p90"] = phase_overlap(times, cells, peaks[0]["lag_ms"])
            info["grid"][scale] = summary
        trajectories.append((path.stem, times, az, el, scores))
    output.mkdir(parents=True, exist_ok=True)
    (output / "trajectory_metrics.json").write_text(json.dumps(states, indent=2) + "\n", encoding="utf-8")
    if trajectories:
        render(trajectories, output / "trajectory.png")


def render(trajectories, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, len(trajectories), figsize=(4.5 * len(trajectories), 6.3), squeeze=False,
                             layout="constrained", sharex="row", sharey="row")
    for (label, times, az, el, scores), upper, lower in zip(trajectories, axes[0], axes[1]):
        for start, color in [(0.5, "#1567b0"), (0.54, "#da6d2b")]:
            mask = (times >= start * 1e9) & (times < (start + 0.04) * 1e9)
            upper.scatter((az[mask] + 180) % 360 - 180, el[mask], s=2, alpha=.66, color=color,
                          label=f"{start:.2f}–{start + .04:.2f} s", rasterized=True)
        upper.set(title=label.replace("_", " "), xlabel="Azimuth (deg)", xlim=(-180, 180))
        upper.legend(loc="lower right", fontsize=8, markerscale=2)
        lags = np.arange(MAX_LAG + 1) / 2
        for scale, color in [(0.1, "#1567b0"), (0.25, "#da6d2b")]:
            lower.plot(lags[10:], scores[scale][10:] * 100, label=f"{scale}° cell", lw=.7, color=color)
        lower.set(xlabel="Time lag (ms)", xlim=(5, 2000))
        lower.legend(loc="upper right", fontsize=8)
        for axis in (upper, lower):
            axis.grid(alpha=.22)
    axes[0, 0].set_ylabel("Elevation (deg)")
    axes[1, 0].set_ylabel("Same angular cell at lag (%)")
    fig.savefig(output, dpi=170)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--clocks-only", action="store_true")
    parser.add_argument("captures", nargs="+", type=Path)
    args = parser.parse_args()
    run(args.captures, args.output, args.clocks_only)


if __name__ == "__main__":
    main()
