#!/usr/bin/env python3
"""check_wan_vs_schema.py - đối chiếu IP Loopback0 và Tunnel1-3 (T1-T5) của 4 router trong
Configurations/Member2_Overlays/*.cfg với Diagrams/IP_Schema.xlsx (Task 10, phối hợp TV1/TV2).

    python3 Tools/check_wan_vs_schema.py          # exit 1 nếu có lệch
Không chứa bí mật; chỉ đọc file.
"""
import ipaddress
import re
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
ROUTERS = ["HCMC-EDGE-RTR01", "HCMC-EDGE-RTR02", "HANOI-RND-RTR01", "DANANG-LOG-RTR01"]


def schema(path):
    wb = openpyxl.load_workbook(path, data_only=True)
    loops, tunnels = {}, {}
    for r in wb["Devices"].iter_rows(min_row=5, values_only=True):
        if r[0] in ROUTERS:
            loops[r[0]] = (r[5], r[6])
    for r in wb["P2P_WAN_Tunnels"].iter_rows(min_row=3, values_only=True):
        if r[0] and re.fullmatch(r"T\d", str(r[0])):
            lid, _t, a, ia, v4a, b, ib, v4b, _n, v6a, v6b = r[:11]
            tunnels[(a, ia)] = (lid, v4a, v6a)
            tunnels[(b, ib)] = (lid, v4b, v6b)
    return loops, tunnels


def parse(text):
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^interface (\S+)", line)
        if m:
            cur = m.group(1)
            out.setdefault(cur, {})
        elif cur and line.startswith(" ip address "):
            p = line.split()
            out[cur]["v4"] = f"{p[2]}/{ipaddress.IPv4Network('0.0.0.0/' + p[3]).prefixlen}" if len(p) > 3 else p[2]
        elif cur and line.startswith(" ipv6 address "):
            out[cur]["v6"] = line.split()[2]
        elif line and not line.startswith((" ", "!")):
            cur = None
    return out


def same_v6(a, b):
    return ipaddress.ip_interface(a) == ipaddress.ip_interface(b)


def main():
    loops, tunnels = schema(ROOT / "Diagrams" / "IP_Schema.xlsx")
    bad = []
    for host in ROUTERS:
        ifs = parse((ROOT / "Configurations" / "Member2_Overlays" / f"{host}.cfg").read_text(encoding="utf-8"))
        v4, v6 = loops[host]
        lo = ifs.get("Loopback0", {})
        if lo.get("v4", "").split("/")[0] != v4:
            bad.append(f"{host} Loopback0 IPv4 {lo.get('v4')} != schema {v4}")
        if "v6" not in lo or not same_v6(lo["v6"], v6):
            bad.append(f"{host} Loopback0 IPv6 {lo.get('v6')} != schema {v6}")
        for (h, ifn), (lid, sv4, sv6) in tunnels.items():
            if h != host:
                continue
            c = ifs.get(ifn)
            if c is None:
                bad.append(f"{host} {ifn} ({lid}) có trong schema nhưng không có trong cấu hình")
                continue
            if c.get("v4", "").split("/")[0] != sv4.split("/")[0]:
                bad.append(f"{host} {ifn} ({lid}) IPv4 {c.get('v4')} != schema {sv4}")
            if "v6" not in c or not same_v6(c["v6"], sv6):
                bad.append(f"{host} {ifn} ({lid}) IPv6 {c.get('v6')} != schema {sv6}")
    for b in bad:
        print("LỆCH ", b)
    print("ĐẠT: Loopback0 + tunnel T1-T5 khớp IP_Schema.xlsx." if not bad else f"{len(bad)} chỗ lệch.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
