#!/usr/bin/env python3
"""Generate paced UDP traffic and measure sequence gaps and arrival jitter in the lab."""
import argparse
import ipaddress
import json
import socket
import struct
import time

HEADER = struct.Struct('!QQ')


def parse_args() -> argparse.Namespace:
    """Parse a numeric endpoint, bounded duration, datagram size and offered UDP rate."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('send', 'receive'))
    parser.add_argument('--host', required=True, help='destination or local bind IP')
    parser.add_argument('--port', type=int, default=16384)
    parser.add_argument('--seconds', type=float, default=60)
    parser.add_argument('--mbps', type=float, default=1)
    parser.add_argument('--size', type=int, default=160, help='UDP payload bytes, including probe header')
    args = parser.parse_args()
    try:
        ipaddress.ip_address(args.host)
    except ValueError:
        parser.error('host must be a numeric IPv4 or IPv6 address')
    if not 1 <= args.port <= 65535 or not 0 < args.seconds <= 3600 or not 0 < args.mbps <= 1000 or not HEADER.size <= args.size <= 1400:
        parser.error('invalid port, duration (0..3600), rate (0..1000 Mbps), or size (16..1400)')
    return args


def send_probe(sock: socket.socket, host: str, port: int, seconds: float, mbps: float, size: int) -> dict:
    """Send numbered timestamped UDP datagrams at a paced application payload rate."""
    interval = size * 8 / (mbps * 1_000_000)
    start = time.monotonic()
    deadline = start + seconds
    sequence = 0
    while time.monotonic() < deadline:
        delay = start + sequence * interval - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        if time.monotonic() >= deadline:
            break
        payload = HEADER.pack(sequence, time.time_ns()) + bytes(size - HEADER.size)
        sock.sendto(payload, (host, port))
        sequence += 1
    elapsed = time.monotonic() - start
    return {'mode': 'send', 'packets': sequence, 'seconds': round(elapsed, 3), 'payload_mbps': round(sequence * size * 8 / elapsed / 1_000_000, 4)}


def receive_probe(sock: socket.socket, host: str, port: int, seconds: float) -> dict:
    """Measure one sender's unique packets, internal sequence gaps and RFC3550-style jitter."""
    sock.bind((host, port))
    sock.settimeout(0.25)
    start = time.monotonic()
    seen = set()
    jitter, previous_transit = 0.0, None
    total_bytes, duplicates, foreign = 0, 0, 0
    sender = None
    while time.monotonic() - start < seconds:
        try:
            payload, peer = sock.recvfrom(65535)
        except socket.timeout:
            continue
        if len(payload) < HEADER.size:
            continue
        if sender is None:
            sender = peer
        if peer != sender:
            foreign += 1
            continue
        sequence, sent_ns = HEADER.unpack_from(payload)
        if sequence in seen:
            duplicates += 1
            continue
        seen.add(sequence)
        total_bytes += len(payload)
        transit = (time.time_ns() - sent_ns) / 1_000_000
        if previous_transit is not None:
            jitter += (abs(transit - previous_transit) - jitter) / 16
        previous_transit = transit
    elapsed = time.monotonic() - start
    span = max(seen) - min(seen) + 1 if seen else 0
    return {'mode': 'receive', 'unique_packets': len(seen), 'duplicates': duplicates, 'foreign_packets': foreign,
            'sequence_span': span, 'internal_missing': span - len(seen), 'arrival_jitter_ms': round(jitter, 4),
            'payload_mbps_over_listen_window': round(total_bytes * 8 / elapsed / 1_000_000, 4),
            'note': 'Internal gaps exclude loss before first and after last received packet; compare sender count.'}


def main() -> int:
    """Run one UDP sender or receiver and print a machine-readable measurement summary."""
    args = parse_args()
    family = socket.AF_INET6 if ipaddress.ip_address(args.host).version == 6 else socket.AF_INET
    with socket.socket(family, socket.SOCK_DGRAM) as sock:
        if args.mode == 'send':
            result = send_probe(sock, args.host, args.port, args.seconds, args.mbps, args.size)
        else:
            result = receive_probe(sock, args.host, args.port, args.seconds)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
