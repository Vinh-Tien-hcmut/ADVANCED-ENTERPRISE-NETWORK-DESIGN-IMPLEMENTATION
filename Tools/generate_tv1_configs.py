#!/usr/bin/env python3
"""
generate_tv1_configs.py - Sinh cấu hình của THÀNH VIÊN 1 (Step 1-4) cho dự án TVI.

Phạm vi TV1:
  Step 3  Layer 2  : VLAN, 802.1Q trunk, LACP EtherChannel, Rapid-PVST+ (ép root), cổng không dùng.
  Step 4  FHRP/DHCP: SVI dual-stack, HSRPv2 (IPv4 + IPv6), DHCP relay, máy chủ DHCP/DNS tập trung.
  Nền L3  (giao diện) : Loopback0, cổng routed /30, SVI VLAN 900 - để TV2 gắn OSPF/BGP lên.

Nguồn dữ liệu DUY NHẤT: Diagrams/IP_Schema.xlsx (VLAN, subnet, VIP, SVI, dải DHCP, liên kết P2P).
Script không chứa mật khẩu/khóa nào.

Cách chạy (từ thư mục gốc gói TV1):
    pip install openpyxl
    python3 Tools/generate_tv1_configs.py            # ghi lại Configurations/ và Paste_Ready/
    python3 Tools/generate_tv1_configs.py --check    # chỉ so sánh với file hiện có (exit 1 nếu lệch)
"""
import argparse
import ipaddress
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
DHCP_SERVER_V4 = "10.1.160.10"          # HCMC-SRV01 (DHCP + DNS + NTP + syslog)
DHCP_SERVER_V6 = "2001:db8:1:90::10"
AUTO_HOST_V4 = "10.1.252.100"           # HCMC-AUTO01
AUTO_HOST_V6 = "2001:db8:1:99::100"
HSRP_V6_OFFSET = 1000                   # nhóm HSRP IPv6 = 1000 + VLAN (IPv4 và IPv6 không dùng chung số nhóm)
TRACK_DEFAULT_ROUTE = 20                # track của switch core: còn ít nhất 1 cổng routed lên router biên (list boolean or 21/22)
TRACK_DECREMENT = 20                    # mất default route => priority HSRP 110 -> 90 (< 100 của switch kia) => chuyển active
DHCP_SNOOP_RELAY_FIX = True             # tắt bằng --no-dhcp-fix nếu image báo lỗi cú pháp
STATIC_VLANS = {90, 99}                 # không cấp DHCP, không helper-address
SITE_KEYS = {"HCMC HQ": "HCMC", "Hanoi R&D Campus": "HANOI", "Da Nang Logistics Hub": "DANANG"}
# Bản sinh (thiết kế, CI so với IP_Schema) nằm ở Configurations/Generated/; <Site>_Startup_Configs/ giữ cấu hình xuất từ lab.
SITE_DIR = {"HCMC": "Generated/HQ_Startup_Configs", "HANOI": "Generated/Hanoi_Startup_Configs",
            "DANANG": "Generated/DaNang_Startup_Configs"}
SITE_NO = {"HCMC": 1, "HANOI": 2, "DANANG": 3}


def gi(short):
    """'Gi0/1' -> 'GigabitEthernet0/1'"""
    return short.replace("Gi", "GigabitEthernet", 1)


# --------------------------------------------------------------------------------------
# Bố trí cổng theo bảng "INTERFACE PLAN" trong các skeleton (docs/LAB_BRINGUP.md mục 4)
# kind: core (L3, HSRP) | l3sw_single (Da Nang, không HSRP) | access (L2 thuần)
# --------------------------------------------------------------------------------------
DEVICES = {
    "HCMC-CORE-SW01": dict(site="HCMC", kind="core", prio=110, root_prio=4096,
                           routed=["Gi0/0", "Gi0/1"], xroute=["Gi1/3"], po=["Gi0/2", "Gi0/3"], peer="HCMC-CORE-SW02",
                           trunks=[("Gi1/0", "HCMC-ACC-SW01 Gi0/0"), ("Gi1/1", "HCMC-ACC-SW02 Gi0/0")],
                           access=[], unused=["Gi1/2"], loop4="10.1.255.11"),
    "HCMC-CORE-SW02": dict(site="HCMC", kind="core", prio=100, root_prio=8192,
                           routed=["Gi0/0", "Gi0/1"], xroute=["Gi1/3"], po=["Gi0/2", "Gi0/3"], peer="HCMC-CORE-SW01",
                           trunks=[("Gi1/0", "HCMC-ACC-SW01 Gi0/1"), ("Gi1/1", "HCMC-ACC-SW02 Gi0/1")],
                           access=[], unused=["Gi1/2"], loop4="10.1.255.12"),
    "HCMC-ACC-SW01": dict(site="HCMC", kind="access",
                          trunks=[("Gi0/0", "HCMC-CORE-SW01 Gi1/0"), ("Gi0/1", "HCMC-CORE-SW02 Gi1/0")],
                          access=[("Gi0/2", 90, "HCMC-SRV01 eth0 (DHCP/DNS server)"),
                                  ("Gi0/3", 10, "PC-HQ-V10 eth0"), ("Gi1/0", 20, "PC-HQ-V20 eth0"),
                                  ("Gi1/1", 30, "PC-HQ-V30 eth0")],
                          unused=["Gi1/2", "Gi1/3"]),
    "HCMC-ACC-SW02": dict(site="HCMC", kind="access",
                          trunks=[("Gi0/0", "HCMC-CORE-SW01 Gi1/1"), ("Gi0/1", "HCMC-CORE-SW02 Gi1/1")],
                          access=[("Gi0/2", 99, "HCMC-AUTO01 eth0 (automation host)"),
                                  ("Gi0/3", 50, "PC-HQ-V50 eth0"), ("Gi1/0", 40, "PC-HQ-V40 eth0"),
                                  ("Gi1/1", 80, "PC-HQ-V80 eth0")],
                          unused=["Gi1/2", "Gi1/3"]),
    "HANOI-RND-SW01": dict(site="HANOI", kind="core", prio=110, root_prio=4096,
                           routed=["Gi0/0"], xroute=["Gi1/3"], po=["Gi0/1", "Gi0/2"], peer="HANOI-RND-SW02", trunks=[],
                           access=[("Gi0/3", 20, "PC-HAN-V20 eth0")],
                           unused=["Gi1/0", "Gi1/1", "Gi1/2"], loop4="10.2.255.11"),
    "HANOI-RND-SW02": dict(site="HANOI", kind="core", prio=100, root_prio=8192,
                           routed=["Gi0/0"], xroute=["Gi1/3"], po=["Gi0/1", "Gi0/2"], peer="HANOI-RND-SW01", trunks=[],
                           access=[("Gi0/3", 60, "PC-HAN-V60 eth0")],
                           unused=["Gi1/0", "Gi1/1", "Gi1/2"], loop4="10.2.255.12"),
    "DANANG-LOG-SW01": dict(site="DANANG", kind="l3sw_single", root_prio=4096,
                            routed=["Gi0/0"], po=[], trunks=[],
                            access=[("Gi0/1", 30, "PC-DAD-V30 eth0"), ("Gi0/2", 40, "PC-DAD-V40 eth0"),
                                    ("Gi0/3", 80, "PC-DAD-V80 eth0")],
                            unused=["Gi1/0", "Gi1/1", "Gi1/2", "Gi1/3"], loop4="10.3.255.11"),
}
# Thứ tự phân phối: SVI primary = .2, secondary = .3 (HCMC/HANOI); Da Nang = .1 (không HSRP)
# xroute: link routed core-core (Gi1/3 <-> Gi1/3, IP_Schema H6/N3). vIOS-L2 không chạy BFD trên SVI (Vlan900),
# nên thêm link routed có BFD, OSPF cost 50 để ưu tiên hơn Vlan900 (giữ Vlan900 làm dự phòng). Không track cổng này cho HSRP.


# --------------------------------------------------------------------------------------
# Đọc IP_Schema.xlsx
# --------------------------------------------------------------------------------------
def load_schema(path):
    wb = openpyxl.load_workbook(path, data_only=False)
    v4, v6, links, devices = {}, {}, {}, {}
    for r in wb["IPv4_VLSM"].iter_rows(min_row=5, values_only=True):
        if r[0] in SITE_KEYS and isinstance(r[1], int):
            site = SITE_KEYS[r[0]]
            v4[(site, r[1])] = dict(vlan=r[1], name=r[2], zone=r[3], prefix=int(r[6]), network=r[7], mask=r[8],
                                    gw=r[9], svi1=r[10], svi2=r[11], dhcp_start=r[12], dhcp_end=r[13])
    for r in wb["IPv6_Plan"].iter_rows(min_row=5, values_only=True):
        if r[0] in SITE_KEYS and isinstance(r[1], int):
            v6[(SITE_KEYS[r[0]], r[1])] = dict(prefix=r[3], gw=r[4], svi1=r[5], svi2=r[6])
    for r in wb["P2P_WAN_Tunnels"].iter_rows(min_row=5, values_only=True):
        if r[0] and ((str(r[0])[0] in "HND" and str(r[0])[1:].isdigit()) or r[0] in ("X-HCM", "X-HAN")):
            links[r[0]] = dict(a=r[2], ifa=r[3], ipa=r[4], b=r[5], ifb=r[6], ipb=r[7], v6a=r[9], v6b=r[10])
    for r in wb["Devices"].iter_rows(min_row=5, values_only=True):
        if r[0] and r[7] and r[7] != "-" and "ISP" not in str(r[0]) and not str(r[0]).startswith(("Total", "Reminder")):
            devices[r[0]] = dict(site=r[1], role=r[2], loop4=r[5], loop6=r[6], mgmt=r[7])
    return dict(v4=v4, v6=v6, links=links, devices=devices)


def link_side(sch, host, ifshort):
    """Trả về (ipv4/prefix, ipv6/prefix|None, mô tả đầu bên kia) của một cổng routed theo P2P sheet."""
    for lid, l in sch["links"].items():
        if l["a"] == host and l["ifa"] == ifshort:
            return l["ipa"], l["v6a"], f"{l['b']} {l['ifb']}", lid
        if l["b"] == host and l["ifb"] == ifshort:
            return l["ipb"], l["v6b"], f"{l['a']} {l['ifa']}", lid
    raise KeyError(f"không thấy liên kết {host} {ifshort} trong P2P_WAN_Tunnels")


def x_link(sch, host):
    for lid in ("X-HCM", "X-HAN"):
        l = sch["links"][lid]
        if l["a"] == host:
            return l["ipa"], l["b"]
        if l["b"] == host:
            return l["ipb"], l["a"]
    return None, None


def v4_addr(cidr):
    i = ipaddress.ip_interface(cidr)
    return str(i.ip), str(i.netmask)


def site_vlans(sch, site):
    return sorted(v for (s, v) in sch["v4"] if s == site)


# --------------------------------------------------------------------------------------
# Sinh cấu hình thiết bị
# --------------------------------------------------------------------------------------
def csv(nums):
    return ",".join(str(n) for n in nums)


def header(host, d, sch, ports_table):
    site = d["site"]
    lines = [
        "!=============================================================================",
        f"! {host}",
        f"! Vai trò: {d['kind']}   Nền tảng: vIOS-L2   Site: {site}",
        "! Phần của THÀNH VIÊN 1: Step 3 (Layer 2) + Step 4 (SVI/HSRP/DHCP relay) + giao diện L3 nền.",
        "!",
        "! TRẠNG THÁI: bản SINH TỪ GENERATOR (thiết kế) theo docs/DESIGN_REFERENCE.md + Diagrams/IP_Schema.xlsx,",
        "!   đã qua kiểm tra offline (Tools/check_tv1_configs.py). Cấu hình XUẤT TỪ LAB thật (đã che bí mật)",
        "!   nằm ở Configurations/" + SITE_DIR[site].split("/")[-1] + "/" + host + ".cfg.",
        "!",
        "! Cách nạp: console -> configure terminal -> dán nội dung Paste_Ready/" + host + ".txt",
        "!   (cùng nội dung nhưng đã bỏ chú thích). Xem README_TV1.md.",
        "! Dừng ngay nếu IOS báo '% Invalid input' / 'Incomplete command' và xử lý trước khi dán tiếp.",
        "!=============================================================================",
        "!",
        "! BẢNG CỔNG (khớp Diagrams/IP_Schema.xlsx và docs/LAB_BRINGUP.md)",
    ]
    lines += ["!  " + t for t in ports_table]
    lines.append("!")
    return lines


def bootstrap(host):
    return [
        "!-----------------------------------------------------------------------------",
        "! [NỀN] Khởi tạo thiết bị (TV3 bổ sung AAA/SSH/NTP/syslog/ACL quản trị bằng overlay)",
        "!-----------------------------------------------------------------------------",
        f"hostname {host}",
        "no ip domain-lookup",
        "ip domain name tvi.lab",
        "service password-encryption",
        "vtp mode transparent",
        "! --- NHẬP TAY trên console, KHÔNG lưu vào repo/Git ---",
        "! crypto key generate rsa modulus 2048",
        "! ip ssh version 2",
        "! username <TEN_ADMIN> privilege 15 secret <MAT_KHAU_TU_CHON>",
        "!   (đây chỉ là chỗ giữ chỗ; mật khẩu thật gõ tay, xem docs/MEMBER3_RUNBOOK.md bước 3)",
        "!",
    ]


def vlan_block(sch, site, names_extra=True):
    out = ["!-----------------------------------------------------------------------------",
           "! [STEP 3] VLAN (tên theo Diagrams/IP_Schema.xlsx)",
           "!-----------------------------------------------------------------------------"]
    for v in site_vlans(sch, site):
        out += [f"vlan {v}", f" name {sch['v4'][(site, v)]['name']}"]
    return out


def vlan_block_full(sch, host, d):
    site = d["site"]
    out = vlan_block(sch, site)
    if d["kind"] == "core":
        out += ["vlan 900", " name CORE_TRANSIT"]
    out += ["vlan 998", " name NATIVE_UNUSED", "vlan 999", " name BLACKHOLE"]
    return out


def user_vlan_list(sch, site, with_transit=False):
    v = site_vlans(sch, site)
    if with_transit:
        v = v + [900]
    return v


def stp_block(sch, host, d):
    site = d["site"]
    vl = user_vlan_list(sch, site, with_transit=(d["kind"] == "core"))
    out = ["!-----------------------------------------------------------------------------",
           "! [STEP 3] STP: Rapid-PVST+, ép root bằng priority (không để ngẫu nhiên)",
           "!-----------------------------------------------------------------------------",
           "spanning-tree mode rapid-pvst",
           "spanning-tree extend system-id"]
    if d["kind"] == "access":
        out += ["! Access switch KHÔNG BAO GIỜ làm root: priority cao nhất cho mọi VLAN.",
                f"spanning-tree vlan {csv(vl)} priority 61440"]
    else:
        role = "PRIMARY (4096)" if d["root_prio"] == 4096 else "SECONDARY (8192)"
        out += [f"! {host} = root {role}; HSRP active phải trùng root của cùng VLAN.",
                f"spanning-tree vlan {csv(vl)} priority {d['root_prio']}"]
    return out


def trunk_lines(allowed, desc, root_guard=False):
    out = [f" description {desc}",
           " switchport trunk encapsulation dot1q",
           " switchport mode trunk",
           " switchport trunk native vlan 998",
           f" switchport trunk allowed vlan {csv(allowed)}",
           " switchport nonegotiate"]
    if root_guard:
        out.append(" spanning-tree guard root")
    return out


def l2_ports(sch, host, d):
    site = d["site"]
    uv = user_vlan_list(sch, site)
    out = ["!-----------------------------------------------------------------------------",
           "! [STEP 3] Cổng L2: Port-channel LACP, trunk 802.1Q, access, cổng không dùng",
           "!-----------------------------------------------------------------------------"]
    if d.get("po"):
        allowed = uv + [900]
        out.append("! Po1 = LACP (channel-group mode active) tới " + d["peer"] + "; cho phép cả VLAN 900 (L3 transit)")
        out += ["interface Port-channel1", f" description LACP Po1 to {d['peer']}"] + \
               [l for l in trunk_lines(allowed, f"LACP Po1 to {d['peer']}")[1:]]
        for i, p in enumerate(d["po"]):
            peer_if = DEVICES[d["peer"]]["po"][i]
            out += [f"interface {gi(p)}", f" description Po1 member to {d['peer']} {peer_if}"] + \
                   trunk_lines(allowed, "")[1:] + [" channel-group 1 mode active", " no shutdown"]
    for p, peer in d.get("trunks", []):
        if d["kind"] == "access":
            allowed, rg = uv, False
        else:
            allowed, rg = uv, True
        out += [f"interface {gi(p)}"] + trunk_lines(allowed, f"Trunk to {peer}", root_guard=rg) + [" no shutdown"]
    for p, vlan, desc in d.get("access", []):
        out += [f"interface {gi(p)}", f" description {desc}", " switchport mode access",
                f" switchport access vlan {vlan}", " switchport nonegotiate",
                " spanning-tree portfast", " spanning-tree bpduguard enable", " no shutdown"]
    out.append("! Cổng không dùng: VLAN 999 (blackhole) + shutdown (yêu cầu đề, test L2-06)")
    for p in d["unused"]:
        out += [f"interface {gi(p)}", " description UNUSED - blackhole VLAN 999", " switchport mode access",
                " switchport access vlan 999", " shutdown"]
    return out


def l3_base(sch, host, d):
    """Loopback0, cổng routed /30, SVI VLAN 900 (nền cho TV2)."""
    site = d["site"]
    n = SITE_NO[site]
    out = ["!-----------------------------------------------------------------------------",
           "! [NỀN L3] Định tuyến, Loopback0, cổng routed /30, SVI VLAN 900 (TV2 gắn OSPF/BGP lên đây)",
           "!-----------------------------------------------------------------------------",
           "ip routing", "ipv6 unicast-routing"]
    dev = sch["devices"][host]
    out += ["interface Loopback0", f" description Router-ID / quan ly ({host})",
            f" ip address {dev['loop4']} 255.255.255.255", f" ipv6 address {dev['loop6']}"]
    for p in d["routed"]:
        v4, v6, other, lid = link_side(sch, host, p)
        ip, mask = v4_addr(v4)
        out += [f"interface {gi(p)}", f" description {lid} routed /30 to {other}", " no switchport",
                f" ip address {ip} {mask}"]
        if v6:
            out.append(f" ipv6 address {v6}")
        out.append(" no shutdown")
    for p in d.get("xroute", []):
        v4, v6, other, lid = link_side(sch, host, p)
        ip, mask = v4_addr(v4)
        out += [f"interface {gi(p)}", f" description {lid} ROUTED transit to {other} (BFD)", " no switchport",
                f" ip address {ip} {mask}"]
        if v6:
            out.append(f" ipv6 address {v6}")
        out.append(" no shutdown")
    if d["kind"] == "core":
        x4, xpeer = x_link(sch, host)
        ip, mask = v4_addr(x4)
        out += ["interface Vlan900", f" description CORE_TRANSIT L3 to {xpeer} over Po1",
                f" ip address {ip} {mask}", " no shutdown"]
    if d["kind"] == "core":
        # Không track route mặc định: switch còn học 0/0 qua OSPF trên Vlan900 từ switch kia,
        # nên track đó gần như không bao giờ Down. Track trực tiếp các cổng routed lên router biên.
        objs = [TRACK_DEFAULT_ROUTE + 1 + i for i in range(len(d["routed"]))]
        out += ["! HSRP tracking (Task 8, phối hợp TV2): mất HẾT cổng routed lên router biên thì hạ priority HSRP.",
                "! Không dùng 'track ip route 0.0.0.0': switch vẫn học default qua Vlan900 từ switch kia nên track không Down.",
                "! Track ID 20-22 dùng cho switch; track 101-302 của TV2 là IP SLA trên router biên, không trùng."]
        for o, p in zip(objs, d["routed"]):
            out += [f"track {o} interface {gi(p)} line-protocol"]
        out += [f"track {TRACK_DEFAULT_ROUTE} list boolean or"]
        out += [f" object {o}" for o in objs]
        out += [" delay down 3 up 30"]
        if DHCP_SNOOP_RELAY_FIX:
            out += ["! Task 3: snooping + relay trên cùng switch L3 (FIX_NOTES #17): cho phép option 82 do chính relay chèn.",
                    "ip dhcp relay information trust-all",
                    "ip dhcp snooping information option allow-untrusted"]
    out.append("! TV2: OSPF (area 0, p2p, passive user SVIs) và BGP cấu hình ở phần Step 5/6 bên dưới.")
    return out


def svi_blocks(sch, host, d):
    site = d["site"]
    n = SITE_NO[site]
    kind = d["kind"]
    out = ["!-----------------------------------------------------------------------------",
           "! [STEP 4] SVI dual-stack + HSRPv2 (IPv4 nhóm = VLAN; IPv6 nhóm = 1000 + VLAN) + DHCP relay",
           "!-----------------------------------------------------------------------------"]
    if kind == "core":
        out.append("! SVI: .2 = SW primary (HSRP 110), .3 = SW secondary (100); VIP = địa chỉ gateway (.1)." if d["prio"] == 110
                   else "! SVI: .3 = SW secondary (HSRP priority 100); VIP = gateway (.1); SW01 preempt lại sau khi hồi phục.")
    else:
        out.append("! Da Nang chỉ có 1 L3 switch: SVI = gateway (.1), không có HSRP (điểm lỗi đơn - nêu trong báo cáo).")
    for v in site_vlans(sch, site):
        e4, e6 = sch["v4"][(site, v)], sch["v6"][(site, v)]
        dhcp = v not in STATIC_VLANS
        if kind == "core":
            ip4 = e4["svi1"] if d["prio"] == 110 else e4["svi2"]
            ip6 = e6["svi1"] if d["prio"] == 110 else e6["svi2"]
        else:
            ip4, ip6 = e4["gw"], e6["gw"]
        out += [f"interface Vlan{v}", f" description SVI {e4['name']} ({e4['zone']})",
                f" ip address {ip4} {e4['mask']}"]
        if dhcp:
            out.append(f" ip helper-address {DHCP_SERVER_V4}")
        out.append(f" ipv6 address {ip6}/64")
        if dhcp:
            out += [" ipv6 nd other-config-flag", f" ipv6 dhcp relay destination {DHCP_SERVER_V6}"]
        if kind == "core":
            g6 = HSRP_V6_OFFSET + v
            prio = d["prio"]
            out += [" standby version 2",
                    f" standby {v} ip {e4['gw']}", f" standby {v} priority {prio}",
                    f" standby {v} preempt delay minimum 30", f" standby {v} timers 1 3",
                    f" standby {g6} ipv6 {e6['gw']}/64", f" standby {g6} priority {prio}",
                    f" standby {g6} preempt delay minimum 30", f" standby {g6} timers 1 3"]
            out += [f" standby {v} track {TRACK_DEFAULT_ROUTE} decrement {TRACK_DECREMENT}",
                    f" standby {g6} track {TRACK_DEFAULT_ROUTE} decrement {TRACK_DECREMENT}"]
        out.append(" no shutdown")
    return out


def access_mgmt(sch, host, d):
    site = d["site"]
    e4 = sch["v4"][(site, 99)]
    mgmt = sch["devices"][host]["mgmt"]
    out = ["!-----------------------------------------------------------------------------",
           "! [STEP 3/9] Quản lý access switch qua SVI VLAN 99 (automation target)",
           "!-----------------------------------------------------------------------------",
           "interface Vlan99", " description Management SVI (automation target)",
           f" ip address {mgmt} {e4['mask']}", " no shutdown",
           f"ip default-gateway {e4['gw']}"]
    return out


def step_markers(d):
    if d["kind"] == "access":
        return ["!-----------------------------------------------------------------------------",
                "! TV3: overlay Configurations/Member3_Overlays/<host>.cfg (snooping/DAI/port-security/SSH).",
                "!-----------------------------------------------------------------------------"]
    return ["!-----------------------------------------------------------------------------",
            "! [STEP 5-6 - TV2] OSPF/OSPFv3, BGP, GRE+IPsec: bổ sung tại đây (xem skeleton gốc).",
            "! [STEP 7-8 - TV3] ACL/QoS: nạp overlay Configurations/Member3_Overlays/<host>.cfg SAU KHI nền này chạy.",
            "!-----------------------------------------------------------------------------"]


def ports_table(sch, host, d):
    rows = [("Interface", "Kết nối tới", "Chế độ", "IPv4")]
    dev = sch["devices"][host]
    if d["kind"] != "access":
        rows.append(("Loopback0", "Router-ID / quản lý", "loopback", dev["loop4"] + "/32"))
    for p in d.get("routed", []):
        v4, v6, other, lid = link_side(sch, host, p)
        rows.append((p, other, f"routed /30 ({lid})", v4))
    for p in d.get("xroute", []):
        v4, v6, other, lid = link_side(sch, host, p)
        rows.append((p, other, f"routed /30 core-core ({lid}, BFD)", v4))
    for i, p in enumerate(d.get("po", [])):
        rows.append((p, f"{d['peer']} {DEVICES[d['peer']]['po'][i]}", "Po1 member (LACP active)", "-"))
    for p, peer in d.get("trunks", []):
        rows.append((p, peer, "802.1Q trunk (native 998)", "-"))
    for p, vlan, desc in d.get("access", []):
        rows.append((p, desc, f"access VLAN {vlan}", "-"))
    for p in d["unused"]:
        rows.append((p, "(không dùng)", "VLAN 999 + shutdown", "-"))
    if d["kind"] == "core":
        x4, xpeer = x_link(sch, host)
        rows.append(("Vlan900", f"{xpeer} (L3 transit qua Po1)", "SVI /30 CORE_TRANSIT", x4))
    if d["kind"] == "access":
        rows.append(("Vlan99", "Quản lý", "SVI", dev["mgmt"]))
    w = [max(len(r[i]) for r in rows) for i in range(4)]
    fmt = " | ".join("{:<%d}" % x for x in w)
    out = [fmt.format(*rows[0]), "-+-".join("-" * x for x in w)]
    out += [fmt.format(*r) for r in rows[1:]]
    return out


def render_device(sch, host):
    d = DEVICES[host]
    L = header(host, d, sch, ports_table(sch, host, d))
    L += bootstrap(host)
    L += vlan_block_full(sch, host, d)
    L += stp_block(sch, host, d)
    L += l2_ports(sch, host, d)
    if d["kind"] == "access":
        L += access_mgmt(sch, host, d)
    else:
        L += l3_base(sch, host, d)
        L += svi_blocks(sch, host, d)
    L += step_markers(d)
    L.append("! [STEP 10] Trước khi nộp: 'show running-config' -> ghi đè file này, bỏ mọi bí mật.")
    return L


def to_paste(lines):
    out = []
    for l in lines:
        if l.startswith("!") or not l.strip():
            continue
        out.append(l.encode("ascii", "ignore").decode())
    return out


# --------------------------------------------------------------------------------------
# Máy chủ HCMC-SRV01: dnsmasq (DHCPv4 + DHCPv6 stateless + DNS), chrony, rsyslog
# --------------------------------------------------------------------------------------
def render_dnsmasq(sch):
    L = [
        "# HCMC-SRV01 - DHCP + DNS tập trung cho cả 3 site (dnsmasq)   [Linux, 10.1.160.10/24, gw 10.1.160.1]",
        "# Cấu hình của THÀNH VIÊN 1 (Step 4). Sinh bởi Tools/generate_tv1_configs.py từ Diagrams/IP_Schema.xlsx.",
        "# Chưa kiểm chứng trên lab thật. Đặt file này tại /etc/dnsmasq.d/tvi.conf rồi: systemctl restart dnsmasq",
        "#",
        "# Cơ chế: SVI (relay) gắn giaddr = địa chỉ SVI của VLAN; dnsmasq chọn scope theo subnet của giaddr.",
        "# VLAN 90 (Servers) và 99 (Management) cấp địa chỉ tĩnh nên không có scope.",
        "",
        "# ---- Chung ----",
        "interface=eth0",
        "bind-interfaces",
        "domain=tvi.lab",
        "local=/tvi.lab/",
        "expand-hosts",
        "domain-needed",
        "dhcp-authoritative",
        "log-dhcp",
        "log-queries",
        "# DNS Internet mô phỏng (ISP-B 192.0.2.53, xem DESIGN_REFERENCE mục 3)",
        "no-resolv",
        "server=192.0.2.53",
        "# Tùy chọn DHCP chung cho mọi scope",
        f"dhcp-option=option:dns-server,{DHCP_SERVER_V4}",
        "dhcp-option=option:domain-name,tvi.lab",
        f"dhcp-option=option:ntp-server,{DHCP_SERVER_V4}",
        "",
        "# ---- Scope DHCPv4 (khớp cột 'DHCP start/end' của IPv4_VLSM) ----",
    ]
    names = {"HCMC": "hcmc", "HANOI": "han", "DANANG": "dad"}
    for (site, v), e in sorted(sch["v4"].items(), key=lambda kv: (SITE_NO[kv[0][0]], kv[0][1])):
        if v in STATIC_VLANS:
            continue
        tag = f"{names[site]}-v{v}"
        lease = "2h" if e["zone"] == "GUEST" else "12h"
        L += [f"# {site} VLAN {v} {e['name']} {e['network']}/{e['prefix']}",
              f"dhcp-range=set:{tag},{e['dhcp_start']},{e['dhcp_end']},{e['mask']},{lease}",
              f"dhcp-option=tag:{tag},option:router,{e['gw']}"]
        if v == 80:
            L += [f"dhcp-option=tag:{tag},option:tftp-server,{DHCP_SERVER_V4}   # option 66 cho điện thoại IP",
                  f"dhcp-option=tag:{tag},150,{DHCP_SERVER_V4}   # option 150 (Cisco TFTP)"]
        if v == 70:
            L.append(f"# {tag}: option 43 (CAPWAP/WLC) chỉ là thiết kế, lab không có WLC - không cấu hình.")
    L += ["",
          "# ---- DHCPv6 stateless (SLAAC do router gửi RA, cờ 'other-config'; server chỉ cấp DNS) ----",
          "# LƯU Ý: chức năng relay DHCPv6 của dnsmasq cho subnet không gắn trực tiếp phụ thuộc phiên bản;",
          "# nếu info-request không được trả lời, kiểm tra 'journalctl -u dnsmasq' và ghi giới hạn vào báo cáo.",
          "dhcp-option=option6:dns-server,[" + DHCP_SERVER_V6 + "]",
          "dhcp-option=option6:domain-search,tvi.lab"]
    for (site, v), e in sorted(sch["v6"].items(), key=lambda kv: (SITE_NO[kv[0][0]], kv[0][1])):
        if v in STATIC_VLANS:
            continue
        pfx = e["prefix"].split("/")[0]
        L.append(f"dhcp-range={pfx},ra-stateless,64")
    L += ["", "# ---- DNS: bản ghi A/AAAA + PTR cho mọi thiết bị (địa chỉ quản lý theo sheet Devices) ----"]
    hosts = dict(sch["devices"])
    hosts["HCMC-SRV01"]["loop6"] = DHCP_SERVER_V6 + "/64"
    hosts["HCMC-AUTO01"]["loop6"] = AUTO_HOST_V6 + "/64"
    for h, d in sorted(hosts.items()):
        name = h.lower() + ".tvi.lab"
        v6 = d["loop6"] if d["loop6"] and d["loop6"] != "-" else None
        if v6:
            L.append(f"host-record={name},{d['mgmt']},{v6.split('/')[0]}")
        else:
            L.append(f"host-record={name},{d['mgmt']}")
    return L


def render_srv_setup():
    return """#!/bin/sh
# HCMC-SRV01 - cài đặt DHCP/DNS/NTP/syslog (THÀNH VIÊN 1, Step 4). Chạy bằng root trên node Linux của EVE-NG.
# Chưa kiểm chứng trên lab thật. Cần có đường ra Internet tạm thời (hoặc gói .deb tải sẵn) để apt cài đặt.
# Dùng:  sh HCMC-SRV01_setup.sh   (đặt cạnh file HCMC-SRV01_dhcp-dns.conf)
set -eu

IF=eth0
HERE="$(cd "$(dirname "$0")" && pwd)"

# 1) Địa chỉ tĩnh (không bền qua reboot - ghi vào netplan/interfaces nếu image yêu cầu)
ip link set "$IF" up
ip addr replace 10.1.160.10/24 dev "$IF"
ip route replace default via 10.1.160.1
ip -6 addr replace 2001:db8:1:90::10/64 dev "$IF"
ip -6 route replace default via 2001:db8:1:90::1

# 2) Gói
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y dnsmasq chrony rsyslog

# 3) dnsmasq (DHCP + DNS)
install -m 0644 "$HERE/HCMC-SRV01_dhcp-dns.conf" /etc/dnsmasq.d/tvi.conf
dnsmasq --test

# 4) NTP: phục vụ toàn dải 10.0.0.0/8 (nguồn thời gian nội bộ vì lab không ra Internet)
cat > /etc/chrony/conf.d/tvi.conf <<'EOF'
allow 10.0.0.0/8
allow 2001:db8::/32
local stratum 10
EOF

# 5) syslog: nhận UDP/514 từ thiết bị, ghi mỗi thiết bị một file /var/log/tvi/<host>.log
mkdir -p /var/log/tvi
cat > /etc/rsyslog.d/10-tvi.conf <<'EOF'
module(load="imudp")
input(type="imudp" port="514")
template(name="TviFile" type="string" string="/var/log/tvi/%HOSTNAME%.log")
if $fromhost-ip startswith '10.' then ?TviFile
& stop
EOF

systemctl enable dnsmasq chrony rsyslog
systemctl restart dnsmasq chrony rsyslog
systemctl --no-pager --lines=0 status dnsmasq chrony rsyslog || true
echo "Xong. Kiểm tra: journalctl -u dnsmasq -f   |   nslookup hcmc-core-sw01.tvi.lab 10.1.160.10"
"""


# --------------------------------------------------------------------------------------
def write_all(sch, check=False):
    changed = []

    def emit(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        old = path.read_text(encoding="utf-8") if path.exists() else None
        if old != text:
            changed.append(path)
            if not check:
                path.write_text(text, encoding="utf-8", newline="\n")

    for host, d in DEVICES.items():
        lines = render_device(sch, host)
        emit(ROOT / "Configurations" / SITE_DIR[d["site"]] / f"{host}.cfg", "\n".join(lines) + "\n")
        emit(ROOT / "Paste_Ready" / f"{host}.txt", "\n".join(to_paste(lines)) + "\n")
    emit(ROOT / "Configurations/HQ_Startup_Configs/HCMC-SRV01_dhcp-dns.conf", "\n".join(render_dnsmasq(sch)) + "\n")
    emit(ROOT / "Configurations/HQ_Startup_Configs/HCMC-SRV01_setup.sh", render_srv_setup())
    return changed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--schema", default=str(ROOT / "Diagrams" / "IP_Schema.xlsx"))
    ap.add_argument("--check", action="store_true", help="không ghi, exit 1 nếu file khác với bản sinh ra")
    ap.add_argument("--no-dhcp-fix", action="store_true",
                    help="không thêm 'relay information trust-all' / 'snooping information option allow-untrusted' (nếu image báo lỗi)")
    a = ap.parse_args(argv)
    global DHCP_SNOOP_RELAY_FIX
    DHCP_SNOOP_RELAY_FIX = not a.no_dhcp_fix
    sch = load_schema(a.schema)
    changed = write_all(sch, check=a.check)
    for p in changed:
        print(("KHÁC  " if a.check else "ĐÃ GHI ") + str(p.relative_to(ROOT)))
    if a.check and changed:
        return 1
    print(f"Hoàn tất: {len(DEVICES)} thiết bị + cấu hình SRV01." if not a.check else "Tất cả file khớp.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
