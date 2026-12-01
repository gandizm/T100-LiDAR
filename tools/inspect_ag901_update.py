"""Verify the original AG901 release manifest and its 1305 LiDAR member."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import tarfile
import xml.etree.ElementTree as ET


HEADER_BYTES = 192
CHUNK_BYTES = 32
MANIFEST_FILE = re.compile(r"ag901(?:_0000_v[\d.]+_\d{8}\.pro)?\.cfg\.sig")
LIDAR_FILE = re.compile(r"ag901_1305_v[\d.]+_\d{8}_ag90\.pro\.fw\.sig")


def archive_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_member(archive, pattern, limit):
    matches = [member for member in archive.getmembers() if pattern.fullmatch(member.name)]
    if len(matches) != 1:
        raise ValueError(f"Expected one AG901 member matching {pattern.pattern}, found {len(matches)}")
    member = matches[0]
    if not member.isfile() or not 0 < member.size <= limit:
        raise ValueError(f"Unexpected member type or size: {member.name}")
    with archive.extractfile(member) as source:
        raw = source.read(member.size + 1)
    if len(raw) != member.size:
        raise ValueError(f"Truncated member: {member.name}")
    return member.name, raw


def read_separate_member(path, pattern, limit):
    if not pattern.fullmatch(path.name) or not path.is_file():
        raise ValueError(f"Unexpected AG901 member path: {path}")
    with path.open("rb") as source:
        raw = source.read(limit + 1)
    if not 0 < len(raw) <= limit:
        raise ValueError(f"Unexpected AG901 member size: {path}")
    return path.name, raw


def imah_v2(name, raw):
    if len(raw) < HEADER_BYTES or raw[:8] != b"IM*H\x02\x00\x00\x00":
        raise ValueError(f"Expected an IMaH v2 envelope: {name}")
    header_size, signature_size, payload_size = struct.unpack_from("<3I", raw, 16)
    chunk_count, = struct.unpack_from("<I", raw, 156)
    payload_start = header_size + signature_size
    if (chunk_count != 1 or header_size != HEADER_BYTES + CHUNK_BYTES
            or signature_size not in (256, 384) or payload_start + payload_size != len(raw)):
        raise ValueError(f"Invalid envelope layout: {name}")
    chunk, offset, size, attributes = struct.unpack_from("<4sIII", raw, HEADER_BYTES)
    if offset + size > payload_size:
        raise ValueError(f"Chunk extends past the payload: {name}")
    payload = raw[payload_start:]
    digest = hashlib.sha256(payload).digest()
    if digest != raw[160:192]:
        raise ValueError(f"Envelope payload SHA-256 does not match its header: {name}")
    return {
        "file": name,
        "size": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "target_id": raw[64:96].rstrip(b"\x00").decode("ascii"),
        "type": raw[96:100].rstrip(b"\x00").decode("ascii"),
        "declared_firmware_version": ".".join(f"{part:02d}" for part in reversed(raw[100:104])),
        "date_code": f"{struct.unpack_from('<I', raw, 104)[0]:08x}",
        "signature_key_id": raw[40:44].rstrip(b"\x00").decode("ascii"),
        "signature_bytes": signature_size,
        "encryption_key_id": raw[44:48].rstrip(b"\x00").decode("ascii"),
        "anti_version_field": raw[35],
        "payload_sha256": digest.hex(),
        "chunk_id": chunk.rstrip(b"\x00").decode("ascii"),
        "chunk_flags": attributes,
        "chunk_size": size,
    }, payload[offset:offset + size]


def inspect_members(config_name, config_raw, lidar_name, lidar_raw):
    config, xml = imah_v2(config_name, config_raw)
    if (config["target_id"] != "0000" or config["chunk_id"] != "0000"
            or config["type"] != "CNFG" or config["encryption_key_id"]):
        raise ValueError("Expected a plaintext AG901 configuration member")
    manifest = ET.fromstring(xml)
    release_matches = [
        (release, lidar_node)
        for release in manifest.findall("device[@id='ag901']/firmware/release")
        for lidar_node in release.findall("module[@id='1305']")
        if (lidar_node.text or "").strip() == lidar_name
    ]
    if len(release_matches) != 1:
        raise ValueError("Manifest does not uniquely identify the 1305 member in an AG901 release")
    release, lidar_node = release_matches[0]
    lidar, _ = imah_v2(lidar_name, lidar_raw)
    if (lidar["target_id"] != "1305" or lidar["chunk_id"] != "1305" or lidar["type"] != "LIDA"
            or lidar_node.get("type") != "ag90" or lidar_node.get("name") != "Lidar"
            or lidar_node.get("size") != str(len(lidar_raw))
            or lidar_node.get("md5") != hashlib.md5(lidar_raw).hexdigest()
            or lidar_node.get("version") != lidar["declared_firmware_version"]
            or "_v" + lidar_node.get("version", "") + "_" not in lidar_name):
        raise ValueError("The LiDAR member does not match the product and digests in the manifest")
    report = {
        "product": "ag901",
        "release": release.attrib,
        "manifest": config,
        "lidar": {**lidar, "version": lidar_node.get("version"), "hardware": lidar_node.get("type"),
                  "manifest_member_md5": lidar_node.get("md5"),
                  "manifest_unsigned_md5": lidar_node.get("md5_unsign")},
        "rsa_signature_verification": "not performed",
    }
    return report, xml, lidar_raw


def inspect(archive_path, expected_sha256):
    archive_digest = archive_sha256(archive_path)
    if expected_sha256 and archive_digest != expected_sha256:
        raise ValueError("Archive SHA-256 does not match the supplied value")
    with tarfile.open(archive_path, "r:") as archive:
        member_count = len(archive.getmembers())
        manifest = read_member(archive, MANIFEST_FILE, 1024 * 1024)
        lidar = read_member(archive, LIDAR_FILE, 16 * 1024 * 1024)
    report, xml, lidar_raw = inspect_members(*manifest, *lidar)
    return {"archive": str(archive_path), "archive_sha256": archive_digest,
            "member_count": member_count, **report}, xml, lidar_raw


def inspect_separate(manifest_path, lidar_path):
    manifest = read_separate_member(manifest_path, MANIFEST_FILE, 1024 * 1024)
    lidar = read_separate_member(lidar_path, LIDAR_FILE, 16 * 1024 * 1024)
    report, xml, lidar_raw = inspect_members(*manifest, *lidar)
    return {"member_paths": [str(manifest_path), str(lidar_path)], **report}, xml, lidar_raw


def compare_lidar_members(baseline, candidate):
    original = baseline["lidar"]
    current = candidate["lidar"]
    original_unsigned = original["manifest_unsigned_md5"] or ""
    current_unsigned = current["manifest_unsigned_md5"] or ""
    has_both_unsigned_digests = all(re.fullmatch(r"[0-9a-fA-F]{32}", digest)
                                    for digest in (original_unsigned, current_unsigned))
    unsigned_digest_matches = None
    if has_both_unsigned_digests:
        unsigned_digest_matches = (original_unsigned.lower() == current_unsigned.lower())
    return {
        "baseline_release": baseline["release"].get("version"),
        "baseline_module": original["version"],
        "baseline_signed_sha256": original["sha256"],
        "baseline_stored_payload_sha256": original["payload_sha256"],
        "baseline_declared_unsigned_md5": original_unsigned or None,
        "same_signed_member": original["sha256"] == current["sha256"],
        "same_stored_payload": original["payload_sha256"] == current["payload_sha256"],
        "same_manifest_declared_unsigned_md5": unsigned_digest_matches,
        "plaintext_compared": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, nargs="?")
    parser.add_argument("--members", type=Path, nargs=2, metavar=("MANIFEST", "LIDAR"),
                        help="two original signed members obtained separately")
    parser.add_argument("--baseline-members", type=Path, nargs=2, metavar=("MANIFEST", "LIDAR"),
                        help="compare the candidate against another independently acquired pair")
    parser.add_argument("--expected-sha256", type=str.lower)
    parser.add_argument("--export", type=Path, help="new directory for the manifest and original signed member")
    args = parser.parse_args()
    if bool(args.archive) == bool(args.members):
        parser.error("provide an archive or --members, using one input method")
    if args.expected_sha256 and not args.archive:
        parser.error("--expected-sha256 requires an archive")
    if args.expected_sha256 and not re.fullmatch(r"[0-9a-f]{64}", args.expected_sha256):
        parser.error("--expected-sha256 must be 64 hexadecimal characters")
    try:
        if args.members:
            report, xml, lidar_raw = inspect_separate(*args.members)
        else:
            report, xml, lidar_raw = inspect(args.archive, args.expected_sha256)
        if args.baseline_members:
            baseline, _, _ = inspect_separate(*args.baseline_members)
            report["comparison"] = compare_lidar_members(baseline, report)
        if args.export:
            args.export.mkdir(parents=True, exist_ok=False)
            (args.export / "manifest.xml").write_bytes(xml)
            (args.export / report["lidar"]["file"]).write_bytes(lidar_raw)
            (args.export / "inspection.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, tarfile.TarError, ET.ParseError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
