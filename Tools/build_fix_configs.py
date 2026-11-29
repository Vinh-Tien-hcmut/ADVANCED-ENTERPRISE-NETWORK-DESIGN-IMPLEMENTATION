#!/usr/bin/env python3
"""Sinh các phần cấu hình còn thiếu của lab TVI (không chứa bí mật).

Chạy từ thư mục gốc repo, SAU khi đã chạy tv2_routing_generator.py và render_security.py:
    python Tools/build_fix_configs.py

Việc làm:
  1. Router: hostname, IP các cổng nối xuống switch (đọc từ Diagrams/IP_Schema.xlsx),
     ghép với Member2_Overlays (đã bỏ PSK) -> Generated/<Site>_Startup_Configs + Paste_Ready.
  2. Switch L3: thêm OSPFv2/OSPFv3 (area 0, point-to-point, passive SVI).
  3. ISPA/ISPB: eBGP, default-originate, loopback 'Internet'.
  4. Paste_Ready/<router>_2_security.txt từ Member3_Overlays.
"""
from __future__ import annotations

import re
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "Configurations"
PASTE = ROOT / "Paste_Ready"
MARK = "! >>> OSPF-FIX (Step 5) <<<"

ROUTERS = {
    "HCMC-EDGE-RTR01": "Generated/HQ_Startup_Configs",
    "HCMC-EDGE-RTR02": "Generated/HQ_Startup_Configs",
    "HANOI-RND-RTR01": "Generated/Hanoi_Startup_Configs",
    "DANANG-LOG-RTR01": "Generated/DaNang_Startup_Configs",
}
SWITCHES = {
    "HCMC-CORE-SW01": "Generated/HQ_Startup_Configs",
    "HCMC-CORE-SW02": "Generated/HQ_Startup_Configs",
    "HANOI-RND-SW01": "Generated/Hanoi_Startup_Configs",
    "HANOI-RND-SW02": "Generated/Hanoi_Startup_Configs",
    "DANANG-LOG-SW01": "Generated/DaNang_Startup_Configs",
}
LF = "\n"
# Task 7 (phối hợp TV2): timer OSPF về mặc định (10/40), hội tụ nhanh bằng BFD giống router của TV2.
# Đặt False (hoặc chạy với --no-switch-bfd) nếu vIOS-L2 không hỗ trợ BFD: khi đó chỉ còn timer mặc định.
SWITCH_BFD = True
BFD_LINE = " bfd interval 300 min_rx 300 multiplier 3"   # trùng BFD_TX_MS/RX_MS/MULTIPLIER trong tv2_routing_generator.py
TRANSIT_COST = 50   # link routed core-core Gi1/3 (IP_Schema H6/N3); Vlan900 giữ cost mặc định 100 -> dự phòng


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- 1. ROUTERS
def lan_links() -> dict[str, list[tuple[str, str, str, str, str]]]:
    """host -> [(iface, ip, mask, ipv6, peer-description)] cho các link routed /30 (H*, N*, D*)."""
    wb = openpyxl.load_workbook(ROOT / "Diagrams" / "IP_Schema.xlsx", data_only=True)
    out: dict[str, list] = {}
    for r in wb["P2P_WAN_Tunnels"].iter_rows(min_row=3, values_only=True):
        if not r[0] or r[1] != "Routed /30":
            continue
        _id, _t, a, ia, v4a, b, ib, v4b, _net, v6a, v6b = r[:11]
        for dev, ifn, v4, v6, peer, pif in ((a, ia, v4a, v6a, b, ib), (b, ib, v4b, v6b, a, ia)):
            if dev in ROUTERS:
                ip, plen = v4.split("/")
                mask = {"30": "255.255.255.252"}[plen]
                out.setdefault(dev, []).append((ifn, ip, mask, v6, f"{_id} to {peer} {pif}"))
    return out


def sanitize_psk(text: str) -> str:
    """Thay dòng 'crypto isakmp key <PSK> address X' bằng chú thích: PSK gõ tay, không lưu repo."""
    return re.sub(
        r"^crypto isakmp key \S+ address (\S+)$",
        r"! NHAP TAY tren console: crypto isakmp key <PSK_CHUNG_CUA_LAB> address \1",
        text,
        flags=re.M,
    )


def router_base(host: str, links: list) -> str:
    lines = [
        f"! ===== {host}: nền (hostname + cổng LAN) - thiếu trong skeleton, bổ sung bởi Tools/build_fix_configs.py =====",
        f"hostname {host}",
        "no ip domain-lookup",
        "ip domain name tvi.lab",
        "service password-encryption",
        "ip routing",
        "ipv6 unicast-routing",
    ]
    for ifn, ip, mask, v6, desc in sorted(links):
        lines += [
            f"interface {ifn.replace('Gi', 'GigabitEthernet')}",
            f" description {desc}",
            f" ip address {ip} {mask}",
            f" ipv6 address {v6}",
        ]
        if SWITCH_BFD:
            lines.append(BFD_LINE)  # cần có thì phiên BFD với switch mới lên (router đã có 'bfd all-interfaces' dưới OSPF)
        lines.append(" no shutdown")
    return LF.join(lines) + LF


def build_routers() -> None:
    links = lan_links()
    for host, folder in ROUTERS.items():
        m2 = sanitize_psk(read(CFG / "Member2_Overlays" / f"{host}.cfg"))
        write(CFG / "Member2_Overlays" / f"{host}.cfg", m2)
        # Lưu ý: 'ipv6 unicast-routing' nằm trong m2; cổng LAN dùng IPv6 nên đặt m2 SAU base là ổn
        # vì IOS chấp nhận 'ipv6 address' trước khi bật unicast-routing (chỉ chưa chuyển tiếp).
        body = router_base(host, links[host]) + m2
        header = (
            f"! {host} - startup-config nền + định tuyến (Step 5-7), KHÔNG chứa mật khẩu/PSK.\n"
            "! Bản sinh từ generator (thiết kế); cấu hình xuất từ lab thật nằm ở Configurations/<Site>_Startup_Configs/.\n"
            "! Trình tự: (1) dán file này  (2) gõ tay user/RSA/PSK  (3) dán <host>_2_security.txt (xem docs/FIX_NOTES.md).\n"
        )
        write(CFG / folder / f"{host}.cfg", header + body)
        write(PASTE / f"{host}_1_base_routing.txt", body)
        sec = read(CFG / "Member3_Overlays" / f"{host}.cfg")
        write(PASTE / f"{host}_2_security.txt", sec)


# ---------------------------------------------------------------- 2. SWITCH OSPF
def switch_ospf(text: str) -> str:
    rid = re.search(r"^interface Loopback0\n(?: .*\n)*? ip address (\S+) ", text, re.M).group(1)
    ifaces: dict[str, dict] = {}
    cur = None
    for line in text.splitlines():
        m = re.match(r"^interface (\S+)", line)
        if m:
            cur = m.group(1)
            ifaces[cur] = {"routed": False, "v6": False, "v4": False, "transit": False}
        elif cur and line.startswith(" "):
            if line.strip() == "no switchport":
                ifaces[cur]["routed"] = True
            if line.startswith(" ipv6 address "):
                ifaces[cur]["v6"] = True
            if line.startswith(" ip address "):
                ifaces[cur]["v4"] = True
            if line.startswith(" description ") and "ROUTED transit" in line:
                ifaces[cur]["transit"] = True
        elif line and not line.startswith("!"):
            cur = None
    p2p = [n for n, d in ifaces.items() if d["routed"] and d["v4"]] + (["Vlan900"] if "Vlan900" in ifaces else [])
    svis = [n for n, d in ifaces.items() if n.startswith("Vlan") and n != "Vlan900" and d["v6"]]
    site = rid.split(".")[1]
    out = [MARK, "router ospf 1", f" router-id {rid}", " auto-cost reference-bandwidth 100000", " passive-interface default"]
    out += [f" no passive-interface {n}" for n in p2p]
    if SWITCH_BFD:
        out += [" bfd all-interfaces"]
    out += [f" network 10.{site}.0.0 0.0.255.255 area 0", "!", "ipv6 router ospf 1", f" router-id {rid}", " passive-interface default"]
    if SWITCH_BFD:
        out += [" bfd all-interfaces"]
    out += [f" no passive-interface {n}" for n in p2p]
    out += ["!", "interface Loopback0", " ipv6 ospf 1 area 0"]
    for n in p2p:
        # timer OSPF để mặc định (không còn hello 1 / dead 3): tránh flap trên EVE CE, BFD lo phát hiện lỗi nhanh
        out += [f"interface {n}", " ip ospf network point-to-point"]
        if ifaces[n]["transit"]:
            out += [f" ip ospf cost {TRANSIT_COST}"]  # ưu tiên link routed core-core (có BFD) hơn Vlan900
        # vIOS-L2 không có lệnh bfd trên SVI (lab 26/11, % Invalid input): BFD chỉ trên cổng routed.
        if SWITCH_BFD and not n.startswith("Vlan"):
            out += [BFD_LINE]
        if not ifaces[n]["v6"]:
            out += [" ipv6 enable"]
        out += [" ipv6 ospf 1 area 0", " ipv6 ospf network point-to-point"]
    for n in svis:
        out += [f"interface {n}", " ipv6 ospf 1 area 0"]
    out += ["!"]
    return LF.join(out) + LF


def build_switch_security() -> None:
    """Paste_Ready/<switch>_2_security.txt từ Member3_Overlays (ACL SVI, snooping, DAI, port-security)."""
    for path in sorted((CFG / "Member3_Overlays").glob("*.cfg")):
        if "-SW" in path.stem:
            write(PASTE / f"{path.stem}_2_security.txt", read(path))


def build_switches() -> None:
    for host, folder in SWITCHES.items():
        cfg_path = CFG / folder / f"{host}.cfg"
        text = read(cfg_path)
        if MARK in text:
            continue
        block = switch_ospf(text)
        write(cfg_path, text.rstrip(LF) + LF + block)
        paste = read(PASTE / f"{host}.txt")
        paste_block = LF.join(l for l in block.splitlines() if not l.startswith("!")) + LF  # Paste_Ready không có chú thích
        write(PASTE / f"{host}.txt", paste.rstrip(LF) + LF + paste_block)


# ---------------------------------------------------------------- 3. ISP
def isp_cfg(name: str, asn: int, rid: str, inet_lo: str, own_net: str, own_mask: str,
            ports: list[tuple[str, str, str]], customers: list[tuple[str, int]], peer: tuple[str, int]) -> str:
    L = [
        f"! {name} - mô phỏng ISP (AS{asn}); lab only, không NAT, không QoS.",
        f"hostname {name}",
        "no ip domain-lookup",
        "service password-encryption",
        "ip cef",
        "line con 0",
        " exec-timeout 0 0",
        " logging synchronous",
        "exit",
        f"interface Loopback0",
        f" ip address {rid} 255.255.255.255",
        "interface Loopback10",
        " description Simulated Internet server",
        f" ip address {inet_lo} 255.255.255.255",
    ]
    for ifn, ip, desc in ports:
        mask = "255.255.255.252"
        L += [f"interface {ifn}", f" description {desc}", f" ip address {ip} {mask}"]
        if "ISP" not in desc:  # chỉ cổng nối router khách hàng TVI, không bật BFD trên link ISP-ISP
            L.append(" bfd interval 300 min_rx 300 multiplier 3")
        L.append(" no shutdown")
    L += [
        f"ip route {own_net} {own_mask} Null0",
        "ip prefix-list CUSTOMER_OUT seq 5 permit 0.0.0.0/0",
        f"ip prefix-list PEER_OUT seq 5 permit {own_net}/{sum(bin(int(o)).count('1') for o in own_mask.split('.'))}",
        f"ip prefix-list PEER_OUT seq 10 permit {inet_lo}/32",
        f"ip prefix-list PEER_OUT seq 15 permit {rid}/32",
        "ip prefix-list PEER_IN seq 5 permit 192.0.2.0/24 le 32",
        "ip prefix-list PEER_IN seq 10 permit 198.51.100.0/24",
        "ip prefix-list PEER_IN seq 15 permit 203.0.113.0/24",
        "route-map TO_CUSTOMER permit 10",
        " match ip address prefix-list CUSTOMER_OUT",
        "route-map FROM_CUSTOMER deny 10",
        "route-map TO_PEER permit 10",
        " match ip address prefix-list PEER_OUT",
        "route-map FROM_PEER permit 10",
        " match ip address prefix-list PEER_IN",
        f"router bgp {asn}",
        f" bgp router-id {rid}",
        " bgp log-neighbor-changes",
        " timers bgp 3 9",
    ]
    for ip, cas in customers:
        L += [f" neighbor {ip} remote-as {cas}", f" neighbor {ip} description TVI customer AS{cas}",
              f" neighbor {ip} fall-over bfd"]
    L += [f" neighbor {peer[0]} remote-as {peer[1]}", f" neighbor {peer[0]} description peer ISP AS{peer[1]}", " address-family ipv4"]
    L += [f"  network {own_net} mask {own_mask}", f"  network {inet_lo} mask 255.255.255.255", f"  network {rid} mask 255.255.255.255"]
    for ip, _ in customers:
        L += [
            f"  neighbor {ip} activate",
            f"  neighbor {ip} default-originate",
            f"  neighbor {ip} route-map TO_CUSTOMER out",
            f"  neighbor {ip} route-map FROM_CUSTOMER in",
        ]
    L += [f"  neighbor {peer[0]} activate", f"  neighbor {peer[0]} route-map TO_PEER out", f"  neighbor {peer[0]} route-map FROM_PEER in", " exit-address-family", "end", ""]
    return LF.join(L)


def build_isps() -> None:
    a = isp_cfg("ISPA-RTR01", 64500, "192.0.2.1", "192.0.2.80", "203.0.113.0", "255.255.255.0",
                [("GigabitEthernet0/0", "203.0.113.1", "W1 to HCMC-EDGE-RTR01 Gi0/0"),
                 ("GigabitEthernet0/1", "203.0.113.5", "W2 to HANOI-RND-RTR01 Gi0/0"),
                 ("GigabitEthernet0/2", "203.0.113.9", "W3 to DANANG-LOG-RTR01 Gi0/0"),
                 ("GigabitEthernet0/3", "192.0.2.253", "W7 to ISPB-RTR01 Gi0/3")],
                [("203.0.113.2", 65001), ("203.0.113.6", 65002), ("203.0.113.10", 65003)], ("192.0.2.254", 64501))
    b = isp_cfg("ISPB-RTR01", 64501, "192.0.2.2", "192.0.2.53", "198.51.100.0", "255.255.255.0",
                [("GigabitEthernet0/0", "198.51.100.1", "W4 to HCMC-EDGE-RTR02 Gi0/0"),
                 ("GigabitEthernet0/1", "198.51.100.5", "W5 to HANOI-RND-RTR01 Gi0/1"),
                 ("GigabitEthernet0/2", "198.51.100.9", "W6 to DANANG-LOG-RTR01 Gi0/1"),
                 ("GigabitEthernet0/3", "192.0.2.254", "W7 to ISPA-RTR01 Gi0/3")],
                [("198.51.100.2", 65001), ("198.51.100.6", 65002), ("198.51.100.10", 65003)], ("192.0.2.253", 64500))
    write(CFG / "ISP_Sim_Configs" / "ISPA-RTR01.cfg", a)
    write(CFG / "ISP_Sim_Configs" / "ISPB-RTR01.cfg", b)
    write(PASTE / "ISPA-RTR01.txt", a)
    write(PASTE / "ISPB-RTR01.txt", b)


if __name__ == "__main__":
    import sys
    if "--no-switch-bfd" in sys.argv:
        SWITCH_BFD = False
    build_routers()
    build_switches()
    build_switch_security()
    build_isps()
    print("Xong: router, switch OSPF, ISP, Paste_Ready.")
