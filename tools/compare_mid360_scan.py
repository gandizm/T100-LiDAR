"""Compare observed angular trajectories in a MID-360 LVX2 and T100 PCAPs."""

import argparse
from collections import Counter
import json
from pathlib import Path
import struct

import numpy as np

from analyze_trajectory import POINT, cell_ids, read_capture


LVX2_HEADER = struct.Struct("<16s4sIIB")
LVX2_FRAME = struct.Struct("<QQQ")
LVX2_PACKET = struct.Struct("<BIBBQHBIB4x")
SECOND_NS = 1_000_000_000
SLOTS_PER_PACKET = 96


def read_lvx2(path, seconds, device_index):
    stamps, packet_types, sequences, payloads = [], [], [], []
    with path.open("rb") as source:
        length = path.stat().st_size
        name, layout, magic, frame_ms, devices = LVX2_HEADER.unpack(source.read(LVX2_HEADER.size))
        if name.rstrip(b"\0") != b"livox_tech" or layout != b"\x02\0\0\0" or magic != 0xAC0EA767:
            raise ValueError("Expected an LVX2 v2 file")
        inventory = source.read(devices * 63)
        if not 0 <= device_index < devices or len(inventory) != devices * 63:
            raise ValueError("Invalid LVX2 device index or truncated device inventory")
        device = inventory[device_index * 63:(device_index + 1) * 63]
        if device[37] != 9:
            raise ValueError("Expected the base MID-360 device type 9")
        device_id, = struct.unpack_from("<I", device, 32)
        metadata = {"frame_ms": frame_ms, "device_type": device[37],
                    "device_index": device_index, "devices_in_file": devices}
        while source.tell() + LVX2_FRAME.size <= length:
            offset = source.tell()
            current, following, _ = LVX2_FRAME.unpack(source.read(LVX2_FRAME.size))
            if current != offset or following <= source.tell():
                raise ValueError(f"Invalid LVX2 frame at offset {offset}")
            if following > length:
                metadata["ended_with_partial_frame"] = True
                break
            while source.tell() < following:
                if source.tell() + LVX2_PACKET.size > following:
                    raise ValueError("Incomplete LVX2 packet header")
                version, record_device, _, clock, timestamp, seq, point_type, size, _ = LVX2_PACKET.unpack(
                    source.read(LVX2_PACKET.size))
                if version != 0 or source.tell() + size > following:
                    raise ValueError("Invalid LVX2 packet record")
                if record_device != device_id:
                    source.seek(size, 1)
                    continue
                if point_type != 1 or size != SLOTS_PER_PACKET * POINT.itemsize:
                    raise ValueError("Expected a complete LVX2 96-slot XYZ packet")
                stamps.append(timestamp)
                packet_types.append(clock)
                sequences.append(seq)
                payloads.append(source.read(size))
            if stamps and stamps[-1] - stamps[0] >= seconds * SECOND_NS:
                break
    # LVX2 preserves first-point time, but does not preserve the UDP duration field.
    header = np.column_stack((stamps, packet_types, np.zeros(len(stamps), dtype=np.int64), sequences))
    return header, b"".join(payloads), metadata


def read_t100(path):
    headers, payloads, bad = read_capture(path)
    return headers[60001][:, :4], b"".join(payload[36:] for payload in payloads), {
        "rejected_packets": dict(bad), "imu_packets": len(headers[60003]),
    }


def prepare(path, recording):
    header, payload, metadata = recording
    if len(header) < 2 or len(np.unique(header[:, 1])) != 1:
        raise ValueError(f"Expected one clock and at least two point packets in {path}")
    if np.any(np.diff(header[:, 0]) <= 0):
        raise ValueError(f"Point packet timestamps did not increase in {path}")
    stamps = header[:, 0] - header[0, 0]
    step = np.diff(stamps)
    sequence_step = np.diff(header[:, 3]) % 65536
    gap_ns = float(np.median(step[sequence_step == 1])) if np.any(sequence_step == 1) else float(np.median(step))
    return stamps, header[:, 2], gap_ns, np.frombuffer(payload, dtype=POINT).reshape(-1, SLOTS_PER_PACKET), metadata


def describe(prepared, seconds):
    stamps, duration, gap, points, metadata = prepared
    selected = stamps < seconds * SECOND_NS
    stamps, duration, points = stamps[selected], duration[selected], points[selected]
    # UDP duration is first-to-last. LVX2 supplies packet start times only.
    stride = np.where(duration > 0, duration * 100 / (SLOTS_PER_PACKET - 1), gap / SLOTS_PER_PACKET)
    times = (stamps[:, None] + np.arange(SLOTS_PER_PACKET) * stride[:, None])
    x, y, z = (points[key].astype(np.float64) for key in ("x", "y", "z"))
    horizontal = np.hypot(x, y)
    distance = np.hypot(horizontal, z)
    azimuth = np.degrees(np.arctan2(y, x))
    elevation = np.degrees(np.arctan2(z, horizontal))
    cutoff = times < seconds * SECOND_NS
    valid = (distance >= 200) & (distance <= 30_000) & cutoff
    sentinel = (np.abs(distance - 200_000) <= 10) & cutoff
    if not valid.any():
        raise ValueError("No returns within 0.2–30 m in the comparison window")
    by_lag = {}
    for lag in (1, 2, 3, 4, 5, 6, 7, 8):
        pairs = valid[:, lag:] & valid[:, :-lag]
        delta = (azimuth[:, lag:] - azimuth[:, :-lag] + 180) % 360 - 180
        vertical = elevation[:, lag:] - elevation[:, :-lag]
        if pairs.any():
            by_lag[lag] = {"pairs": int(pairs.sum()),
                           "median_abs_azimuth_deg": float(np.median(np.abs(delta[pairs]))),
                           "median_abs_elevation_deg": float(np.median(np.abs(vertical[pairs])))}
    azimuth_4 = np.abs((azimuth[:, 4:] - azimuth[:, :-4] + 180) % 360 - 180)
    elevation_4 = np.abs(elevation[:, 4:] - elevation[:, :-4])
    lag_4_pairs = valid[:, 4:] & valid[:, :-4]
    sector_ids = np.floor((azimuth[:, :-4] + 180) / 30).astype(int).clip(0, 11)
    lag_4_by_sector = {}
    for sector in range(12):
        subset = lag_4_pairs & (sector_ids == sector)
        if subset.any():
            lag_4_by_sector[sector * 30 - 180] = {"pairs": int(subset.sum()),
                                                  "median_abs_azimuth_deg": float(np.median(azimuth_4[subset]))}
    sentinel_lag_4 = {}
    for label, subset in {
        "sentinel_to_sentinel": sentinel[:, 4:] & sentinel[:, :-4],
        "mixed_return_and_sentinel": (sentinel[:, 4:] & valid[:, :-4]) | (valid[:, 4:] & sentinel[:, :-4]),
    }.items():
        if subset.any():
            sentinel_lag_4[label] = {"pairs": int(subset.sum()),
                                      "median_abs_azimuth_deg": float(np.median(azimuth_4[subset])),
                                      "median_abs_elevation_deg": float(np.median(elevation_4[subset]))}
    tag = points["tail"].copy().view(np.uint8).reshape(*points.shape, 2)[..., 1]
    stats = {
        **metadata, "packet_gap_us": gap / 1000, "slot_rate_from_packet_cadence": SECOND_NS / gap * SLOTS_PER_PACKET,
        "point_packets": len(points), "point_slots_in_window": int(cutoff.sum()),
        "zero_xyz_slots": int(((distance == 0) & cutoff).sum()),
        "near_200m_slots": int(sentinel.sum()),
        "valid_xyz_slots_0p2_to_30m": int(valid.sum()),
        "tag_low_nibble_counts_on_valid_xyz": dict(Counter(map(int, tag[valid] & 15))),
        "within_packet_valid_angle_delta_by_slot_lag": by_lag,
        "valid_slot_lag_4_by_30deg_azimuth_start": lag_4_by_sector,
        "near_200m_encoded_direction_slot_lag_4": sentinel_lag_4,
        "elevation_deg_p01_p99": np.percentile(elevation[valid], [1, 99]).tolist(),
        "azimuth_1deg_cells_with_returns": int(np.unique(np.floor(azimuth[valid])).size),
    }
    coords = times[valid], azimuth[valid], elevation[valid]
    cells = cell_ids(coords[1] % 360, coords[2], 1.0)
    for width_ms in (40, 100, 500):
        width_ns = width_ms * 1_000_000
        groups = (coords[0] // width_ns).astype(np.int64)
        cells_per_window = [int(np.unique(cells[groups == i]).size)
                            for i in range(int(seconds * SECOND_NS // width_ns))]
        stats[f"window_{width_ms}ms"] = {"median_observed_1deg_cells": float(np.median(cells_per_window)),
                                        "windows": len(cells_per_window)}
    return stats, coords


def draw(path, samples):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, len(samples), figsize=(3.8 * len(samples), 5.4), sharex=True, sharey=True,
                             squeeze=False, layout="constrained")
    for col, (label, (times, azimuth, elevation)) in enumerate(samples.items()):
        for row, width in enumerate((40, 500)):
            ax = axes[row, col]
            elapsed = times / 1e6 - 250
            selected = (elapsed >= 0) & (elapsed < width)
            ax.scatter(azimuth[selected], elevation[selected], s=0.8, c=elapsed[selected], vmin=0, vmax=width,
                       cmap="viridis", alpha=0.7, linewidths=0)
            ax.set(xlim=(-180, 180), ylim=(-12, 57), xticks=[-180, -90, 0, 90, 180])
            ax.grid(alpha=0.2)
            if row == 0:
                ax.set_title(label)
            else:
                ax.set_xlabel("Azimuth (deg)")
            if col == 0:
                ax.set_ylabel(f"{width} ms\nElevation (deg)")
    fig.suptitle("MID-360 and T100 observed return directions\nCommon angular axes, different scenes, color follows time within each window")
    fig.savefig(path, dpi=170)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retail", type=Path, required=True)
    parser.add_argument("--retail-index", type=int, default=0, help="zero-based LVX2 device index")
    parser.add_argument("--t100", nargs=2, metavar=("LABEL", "PCAP"), action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seconds", type=float, default=5.0)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 8:
        parser.error("--seconds must be between 1 and 8")
    recordings = {"MID-360 retail": (args.retail, read_lvx2(args.retail, args.seconds, args.retail_index))}
    for label, value in args.t100:
        if label in recordings:
            parser.error(f"Duplicate label: {label}")
        path = Path(value)
        recordings[label] = (path, read_t100(path))
    loaded = {label: prepare(path, recording) for label, (path, recording) in recordings.items()}
    seconds = min(args.seconds, *(int(values[0][-1] // 500_000_000) / 2 for values in loaded.values()))
    if seconds < 1:
        raise ValueError("The input files do not share at least one second of complete data")
    args.out.mkdir(parents=True, exist_ok=True)
    report, samples = {}, {}
    for label, prepared in loaded.items():
        stats, coords = describe(prepared, seconds)
        report[label] = {"source": str(recordings[label][0]), **stats}
        # Keep only the slices used in the figure after the metrics have been computed.
        mask = (coords[0] >= 250_000_000) & (coords[0] < 750_000_000)
        samples[label] = tuple(axis[mask] for axis in coords)
    result = {"comparison_seconds": seconds, "valid_range_m": [0.2, 30], "recordings": report}
    (args.out / "scan_comparison.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    draw(args.out / "scan_comparison.png", samples)
    print(args.out / "scan_comparison.json")


if __name__ == "__main__":
    main()
