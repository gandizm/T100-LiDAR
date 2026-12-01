"""Inspect and optionally export the stored bodies of MID-360 and AG901 LiDAR updates."""

import argparse
import hashlib
import json
from pathlib import Path
import struct

from inspect_ag901_update import imah_v2


LIVOX_HEADER = struct.Struct("<IIIBBB2xBH128s128sQH")
LIVOX_TAIL_BYTES = 16


def livox_header_crc(data):
    # The SDK2 FastCRC software path starts at zero, as does this official image.
    crc = 0
    for value in data:
        crc ^= value
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc


def inspect_retail(path):
    raw = path.read_bytes()
    if len(raw) <= LIVOX_HEADER.size + LIVOX_TAIL_BYTES:
        raise ValueError("Truncated Livox firmware container")
    (format_id, version, length, firmware_type, device_type, encryption_type,
     checksum_type, checksum_size, checksum, _, _, stored_crc) = LIVOX_HEADER.unpack_from(raw)
    if format_id != 0x02000000 or device_type != 9:
        raise ValueError("Expected an SDK2 v2 container for ordinary MID-360 device type 9")
    if livox_header_crc(raw[:LIVOX_HEADER.size - 2]) != stored_crc:
        raise ValueError("Retail firmware header CRC mismatch")
    if len(raw) != LIVOX_HEADER.size + length + LIVOX_TAIL_BYTES or checksum_size > len(checksum):
        raise ValueError("Retail firmware length mismatch")
    body = raw[LIVOX_HEADER.size:-LIVOX_TAIL_BYTES]
    tail = raw[-LIVOX_TAIL_BYTES:]
    body_md5 = hashlib.md5(body).digest()
    return {
        "file": str(path), "archive_size": len(raw), "file_sha256": hashlib.sha256(raw).hexdigest(),
        "container": "Livox encrypted SDK2 v2", "version_bytes": list(version.to_bytes(4, "big")),
        "header_size": LIVOX_HEADER.size, "header_crc_reflected_init_zero": f"{stored_crc:04x}",
        "device_type": device_type, "firmware_type": firmware_type, "encryption_type": encryption_type,
        "checksum_type": checksum_type, "checksum_size": checksum_size,
        "header_field_matches_stored_body_md5": checksum_size == 16 and checksum[:16] == body_md5,
        "tail_matches_stored_body_md5": tail == body_md5,
        "tail_matches_md5_before_tail": tail == hashlib.md5(raw[:-LIVOX_TAIL_BYTES]).digest(),
    }, body


def inspect_t100(path):
    raw = path.read_bytes()
    report, _ = imah_v2(path.name, raw)
    if report["target_id"] != "1305" or report["type"] != "LIDA":
        raise ValueError("Expected the AG901 1305 LiDAR envelope")
    header_size, signature_size = struct.unpack_from("<2I", raw, 16)
    body = raw[header_size + signature_size:]
    return {**report, "file": str(path), "container": "IMaH v2", "header_size": header_size}, body


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("retail", type=Path)
    parser.add_argument("t100", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = {"plaintext_recovered": False, "manufacturer_signature_verified": False}
    for label, (metadata, body) in {"mid360_retail": inspect_retail(args.retail),
                                    "t100_agras": inspect_t100(args.t100)}.items():
        destination = args.out / f"{label}_payload.enc"
        destination.write_bytes(body)
        stored_hash = hashlib.sha256(body).hexdigest()
        if hashlib.sha256(destination.read_bytes()).hexdigest() != stored_hash:
            raise IOError(f"Exported payload did not match: {destination}")
        report[label] = {**metadata, "payload_size": len(body), "payload_sha256": stored_hash,
                         "exported_payload": str(destination)}
    path = args.out / "firmware_envelopes.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
