#!/usr/bin/env python3
"""Tạo tải UDP có điều tiết và đo thiếu số thứ tự cùng biến thiên thời gian đến trong lab."""
import argparse
import ipaddress
import json
import socket
import struct
import time

HEADER = struct.Struct('!QQ')
DSCP = {'ef': 46, 'af31': 26, 'af21': 18, 'cs1': 8, 'default': 0}


def parse_args() -> argparse.Namespace:
    """Đọc địa chỉ IP, thời lượng, kích thước gói và tốc độ UDP hợp lệ."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('send', 'receive', 'report'))
    parser.add_argument('--host', help='destination or local bind IP (send/receive)')
    parser.add_argument('--dscp', choices=sorted(DSCP), default='default',
                        help='mark sent packets (only matters where the network trusts host marking)')
    parser.add_argument('--label', default='flow', help='name of this flow in the report')
    parser.add_argument('--sender-json', help='report: JSON printed by the sender')
    parser.add_argument('--receiver-json', help='report: JSON printed by the receiver')
    parser.add_argument('--port', type=int, default=16384)
    parser.add_argument('--seconds', type=float, default=60)
    parser.add_argument('--mbps', type=float, default=1)
    parser.add_argument('--size', type=int, default=160, help='UDP payload bytes, including probe header')
    args = parser.parse_args()
    if args.mode == 'report':
        if not (args.sender_json and args.receiver_json):
            parser.error('report needs --sender-json and --receiver-json')
        return args
    try:
        ipaddress.ip_address(args.host or '')
    except ValueError:
        parser.error('host must be a numeric IPv4 or IPv6 address')
    if not 1 <= args.port <= 65535 or not 0 < args.seconds <= 3600 or not 0 < args.mbps <= 1000 or not HEADER.size <= args.size <= 1400:
        parser.error('invalid port, duration (0..3600), rate (0..1000 Mbps), or size (16..1400)')
    return args


def send_probe(sock: socket.socket, host: str, port: int, seconds: float, mbps: float, size: int) -> dict:
    """Gửi gói UDP có số thứ tự và thời gian theo tốc độ tải ứng dụng đã chọn."""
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
    """Đo gói duy nhất, khoảng trống số thứ tự và jitter kiểu RFC3550 của một nguồn."""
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


def set_dscp(sock: socket.socket, family: int, dscp: str) -> None:
    """Đặt DSCP cho gói gửi đi (IPv4: IP_TOS, IPv6: IPV6_TCLASS)."""
    tos = DSCP[dscp] << 2
    if family == socket.AF_INET6:
        sock.setsockopt(socket.IPPROTO_IPV6, getattr(socket, 'IPV6_TCLASS', 67), tos)
    else:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_TOS, tos)


def build_report(label: str, sent: dict, received: dict) -> dict:
    """Ghép kết quả bên gửi và bên nhận thành tỉ lệ mất gói và jitter cho một luồng."""
    packets = sent.get('packets', 0)
    got = received.get('unique_packets', 0)
    loss = (packets - got) / packets * 100 if packets else 0.0
    return {'flow': label, 'sent': packets, 'received': got, 'loss_percent': round(max(loss, 0.0), 3),
            'jitter_ms': received.get('arrival_jitter_ms'), 'offered_mbps': sent.get('payload_mbps')}


def main() -> int:
    """Chạy bộ gửi hoặc nhận UDP và in kết quả đo dạng máy có thể đọc."""
    args = parse_args()
    if args.mode == 'report':
        with open(args.sender_json, encoding='utf-8') as s_file, open(args.receiver_json, encoding='utf-8') as r_file:
            print(json.dumps(build_report(args.label, json.load(s_file), json.load(r_file)), indent=2))
        return 0
    family = socket.AF_INET6 if ipaddress.ip_address(args.host).version == 6 else socket.AF_INET
    with socket.socket(family, socket.SOCK_DGRAM) as sock:
        if args.mode == 'send':
            set_dscp(sock, family, args.dscp)
            result = send_probe(sock, args.host, args.port, args.seconds, args.mbps, args.size)
        else:
            result = receive_probe(sock, args.host, args.port, args.seconds)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
