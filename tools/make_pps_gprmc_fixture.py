"""Generate a local digital timing fixture for a PPS plus GPRMC source."""

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path


BAUD = 9600
SECOND_NS = 1_000_000_000
PPS_HIGH_NS = 100_000_000
UART_START_NS = 150_000_000


def sentence(utc):
    # The fixed position is synthetic. Only the date and time advance.
    body = f"GPRMC,{utc:%H%M%S}.00,A,2233.0000,N,11400.0000,E,0.0,0.0,{utc:%d%m%y},,,A"
    checksum = 0
    for byte in body.encode("ascii"):
        checksum ^= byte
    return f"${body}*{checksum:02X}\r\n"


def uart_edges(data, start_ns):
    level = 1
    bit_index = 0
    for byte in data:
        for bit in (0, *((byte >> i) & 1 for i in range(8)), 1):
            if bit != level:
                yield start_ns + round(bit_index * SECOND_NS / BAUD), f"{bit}\""
                level = bit
            bit_index += 1


def write_fixture(output, start, seconds):
    output.mkdir(parents=True, exist_ok=False)
    events = []
    frames = []
    for index in range(seconds):
        absolute = start + timedelta(seconds=index)
        origin = index * SECOND_NS
        text = sentence(absolute)
        duration_ns = round(len(text) * 10 * SECOND_NS / BAUD)
        if UART_START_NS + duration_ns >= SECOND_NS:
            raise ValueError("Serial frame runs past the next PPS edge")
        events.extend(((origin, "1!"), (origin + PPS_HIGH_NS, "0!")))
        events.extend(uart_edges(text.encode("ascii"), origin + UART_START_NS))
        frames.append({"utc_label_for_this_pps": absolute.isoformat(), "pps_rise_ns": origin,
                       "pps_fall_ns": origin + PPS_HIGH_NS, "uart_start_ns": origin + UART_START_NS,
                       "uart_end_ns": origin + UART_START_NS + duration_ns, "gprmc": text})
    with (output / "pps_gprmc.vcd").open("x", encoding="ascii") as vcd:
        vcd.write('$timescale 1 ns $end\n$scope module timing_fixture $end\n'
                  '$var wire 1 ! pps $end\n$var wire 1 " uart_tx $end\n'
                  '$upscope $end\n$enddefinitions $end\n#0\n$dumpvars\n0!\n1"\n$end\n')
        last = 0
        for when, value in sorted(events):
            if when != last:
                vcd.write(f"#{when}\n")
                last = when
            vcd.write(f"{value}\n")
        vcd.write(f"#{seconds * SECOND_NS}\n")
    with (output / "pps_gprmc.json").open("x", encoding="utf-8") as details:
        json.dump({"synthetic": True, "uart": "9600 8N1, idle high, LSB first",
                   "samples": frames}, details, indent=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--start", required=True, help="ISO 8601 time including UTC offset and an integer second")
    parser.add_argument("--seconds", type=int, choices=range(1, 61), default=3)
    args = parser.parse_args()
    try:
        start = datetime.fromisoformat(args.start)
    except ValueError:
        parser.error("--start must be an ISO 8601 date and time")
    if start.utcoffset() is None or start.microsecond:
        parser.error("--start requires a time zone and an integer second")
    utc = start.astimezone(timezone.utc)
    if not 2000 <= utc.year <= (utc + timedelta(seconds=args.seconds - 1)).year <= 2037:
        parser.error("Keep test dates within 2000–2037 UTC")
    write_fixture(args.output, utc, args.seconds)


if __name__ == "__main__":
    main()
