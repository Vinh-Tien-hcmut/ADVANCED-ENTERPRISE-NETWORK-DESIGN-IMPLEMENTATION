#!/usr/bin/env python3
"""Mô phỏng ping OFFLINE từ chính các file Paste_Ready (chỉ thư viện chuẩn).

KHÔNG thay thế lab EVE-NG: đây là mô hình IPv4 tự viết, không chạy IOS. Mô hình có:
L2 (trunk/VLAN/HSRP), OSPF, BGP (local-pref, route-map, default-originate), static,
ACL trên SVI, NAT/PAT, ZBF, GRE/IPsec (coi là lên khi underlay + ZBF cho qua ESP).
Không mô hình: cú pháp IOS, IPv6 data plane, STP, DHCP snooping/DAI, QoS, thời gian hội tụ,
ECMP (chỉ đi đường đầu tiên sau khi sắp xếp).

Chạy từ gốc repo:  python Tools/offline_ping_sim.py [--root DIR] [--report FILE]
Exit code 0 khi mọi test đúng kỳ vọng.
"""
from __future__ import annotations

import argparse
import heapq
import ipaddress as ipa
import re
import sys
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path

ROUTERS = ["HCMC-EDGE-RTR01", "HCMC-EDGE-RTR02", "HANOI-RND-RTR01", "DANANG-LOG-RTR01"]
SWITCHES = ["HCMC-CORE-SW01", "HCMC-CORE-SW02", "HCMC-ACC-SW01", "HCMC-ACC-SW02",
            "HANOI-RND-SW01", "HANOI-RND-SW02", "DANANG-LOG-SW01"]
ISPS = ["ISPA-RTR01", "ISPB-RTR01"]
PORTS = {"bootpc": 68, "bootps": 67, "bgp": 179, "domain": 53, "ntp": 123, "isakmp": 500, "non500-isakmp": 4500}
ICMP = {"echo", "echo-reply", "unreachable", "time-exceeded"}
OSPF_COST = 100  # reference 100000 / Gi 1000 Mbps


def norm(name: str) -> str:
    return re.sub(r"^Gi(?=\d)", "GigabitEthernet", name)


def ip(text: str) -> int:
    return int(ipa.ip_address(text))


@dataclass
class Intf:
    name: str
    addr: ipa.IPv4Interface | None = None
    desc: str = ""
    shut: bool | None = None
    mode: str = ""
    access: int = 1
    allowed: set = field(default_factory=set)
    native: int = 1
    routed: bool = False
    acl_in: str = ""
    zone: str = ""
    nat: str = ""
    tun_src: str = ""
    tun_dst: str = ""
    vip: str = ""
    prio: int = 100
    hello: int = 10
    dead: int = 40
    net_type: str = "broadcast"


@dataclass
class Dev:
    name: str
    intfs: dict = field(default_factory=dict)
    acls: dict = field(default_factory=dict)
    statics: list = field(default_factory=list)
    plists: dict = field(default_factory=lambda: defaultdict(list))
    rmaps: dict = field(default_factory=lambda: defaultdict(list))
    ospf: dict = field(default_factory=lambda: {"nets": [], "passive_default": False, "active": set(), "default": None})
    asn: int = 0
    rid: str = ""
    nbrs: dict = field(default_factory=dict)
    networks: list = field(default_factory=list)
    default_ipv4_unicast: bool = True
    nat_rules: list = field(default_factory=list)
    pairs: dict = field(default_factory=dict)
    policies: dict = field(default_factory=lambda: defaultdict(list))
    classes: dict = field(default_factory=lambda: defaultdict(list))
    default_gw: str = ""
    routing: bool = False

    def intf(self, name: str) -> Intf:
        return self.intfs.setdefault(norm(name), Intf(norm(name)))


def parse_acl_line(line: str):
    """Trả về rule cấu trúc của một dòng ACL IPv4 extended."""
    tok = line.split()
    action, proto = tok[0], tok[1]
    i = 2

    def addr():
        nonlocal i
        if tok[i] == "any":
            i += 1
            return (0, 0xFFFFFFFF)
        if tok[i] == "host":
            i += 2
            return (ip(tok[i - 1]), 0)
        i += 2
        return (ip(tok[i - 2]), ip(tok[i - 1]))

    def port():
        nonlocal i
        if i < len(tok) and tok[i] == "eq":
            i += 2
            p = PORTS.get(tok[i - 1], None) or int(tok[i - 1])
            return (p, p)
        if i < len(tok) and tok[i] == "range":
            i += 3
            return (int(tok[i - 2]), int(tok[i - 1]))
        return None

    src = addr()
    sport = port()
    dst = addr()
    dport = port()
    rest = tok[i:]
    return {"action": action, "proto": proto, "src": src, "dst": dst, "sport": sport, "dport": dport,
            "est": "established" in rest, "icmp": next((t for t in rest if t in ICMP), None), "text": line}


def parse(dev: Dev, text: str) -> None:
    ctx = None
    cur = None
    af = None
    for raw in text.splitlines():
        line = raw.rstrip()
        s = line.strip()
        if not s or s.startswith("!"):
            continue
        indented = line.startswith(" ")
        if not indented:
            ctx, cur = None, None
            af = None
            if m := re.match(r"interface (\S+)", s):
                ctx, cur = "intf", dev.intf(m[1])
            elif m := re.match(r"ip access-list extended (\S+)", s):
                ctx, cur = "acl", dev.acls.setdefault(m[1], [])
            elif m := re.match(r"route-map (\S+) (permit|deny) (\d+)", s):
                entry = {"seq": int(m[3]), "action": m[2], "match": [], "lp": None}
                dev.rmaps[m[1]].append(entry)
                ctx, cur = "rmap", entry
            elif s == "router ospf 1":
                ctx = "ospf"
            elif m := re.match(r"router bgp (\d+)", s):
                dev.asn = int(m[1])
                ctx = "bgp"
            elif m := re.match(r"ip route (\S+) (\S+) (.+)", s):
                dev.statics.append((m[1], m[2], m[3].split()))
            elif m := re.match(r"ip prefix-list (\S+) seq (\d+) (permit|deny) (\S+)(?: le (\d+))?", s):
                dev.plists[m[1]].append((int(m[2]), m[3], ipa.ip_network(m[4]), int(m[5]) if m[5] else None))
            elif m := re.match(r"ip nat inside source route-map (\S+) interface (\S+) overload", s):
                dev.nat_rules.append((m[1], norm(m[2])))
            elif m := re.match(r"zone-pair security \S+ source (\S+) destination (\S+)", s):
                ctx, cur = "pair", (m[1], m[2])
            elif m := re.match(r"policy-map type inspect (\S+)", s):
                ctx, cur = "pol", m[1]
            elif m := re.match(r"class-map type inspect match-any (\S+)", s):
                ctx, cur = "cls", m[1]
            elif m := re.match(r"ip default-gateway (\S+)", s):
                dev.default_gw = m[1]
            elif s == "ip routing":
                dev.routing = True
            continue
        if ctx == "intf":
            parse_intf(cur, s)
        elif ctx == "acl" and s.split()[0] in ("permit", "deny"):
            cur.append(parse_acl_line(s))
        elif ctx == "rmap":
            if m := re.match(r"match ip address prefix-list (\S+)", s):
                cur["match"].append(("plist", m[1]))
            elif m := re.match(r"match ip address (\S+)", s):
                cur["match"].append(("acl", m[1]))
            elif m := re.match(r"match interface (\S+)", s):
                cur["match"].append(("oif", norm(m[1])))
            elif m := re.match(r"set local-preference (\d+)", s):
                cur["lp"] = int(m[1])
        elif ctx == "ospf":
            parse_ospf(dev, s)
        elif ctx == "bgp":
            if s.startswith("address-family"):
                af = s.split()[1]
            elif s == "exit-address-family":
                af = None
            else:
                parse_bgp(dev, s, af)
        elif ctx == "pair" and (m := re.match(r"service-policy type inspect (\S+)", s)):
            dev.pairs[cur] = m[1]
        elif ctx == "pol":
            if m := re.match(r"class (?:type inspect )?(\S+)", s):
                dev.policies[cur].append([m[1], None])
            elif s.split()[0] in ("inspect", "pass", "drop") and dev.policies[cur]:
                dev.policies[cur][-1][1] = s.split()[0]
        elif ctx == "cls":
            if m := re.match(r"match access-group name (\S+)", s):
                dev.classes[cur].append(("acl", m[1]))
            elif m := re.match(r"match protocol (\S+)", s):
                dev.classes[cur].append(("proto", m[1]))


def vlan_list(text: str) -> set:
    out = set()
    for part in text.split(","):
        a, _, b = part.partition("-")
        out |= set(range(int(a), int(b or a) + 1))
    return out


def parse_intf(i: Intf, s: str) -> None:
    if m := re.match(r"ip address (\S+) (\S+)$", s):
        i.addr = ipa.ip_interface(f"{m[1]}/{m[2]}")
    elif s == "shutdown":
        i.shut = True
    elif s == "no shutdown":
        i.shut = False
    elif s.startswith("description "):
        i.desc = s[12:]
    elif s == "no switchport":
        i.routed = True
    elif m := re.match(r"switchport mode (\S+)", s):
        i.mode = m[1]
    elif m := re.match(r"switchport access vlan (\d+)", s):
        i.access = int(m[1])
    elif m := re.match(r"switchport trunk allowed vlan (\S+)", s):
        i.allowed = vlan_list(m[1])
    elif m := re.match(r"switchport trunk native vlan (\d+)", s):
        i.native = int(m[1])
    elif m := re.match(r"ip access-group (\S+) in", s):
        i.acl_in = m[1]
    elif m := re.match(r"zone-member security (\S+)", s):
        i.zone = m[1]
    elif m := re.match(r"ip nat (inside|outside)", s):
        i.nat = m[1]
    elif m := re.match(r"tunnel source (\S+)", s):
        i.tun_src = norm(m[1])
    elif m := re.match(r"tunnel destination (\S+)", s):
        i.tun_dst = m[1]
    elif m := re.match(r"standby \d+ ip (\S+)", s):
        i.vip = m[1]
    elif (m := re.match(r"standby (\d+) priority (\d+)", s)) and int(m[1]) < 1000:
        i.prio = int(m[2])
    elif m := re.match(r"ip ospf hello-interval (\d+)", s):
        i.hello = int(m[1])
    elif m := re.match(r"ip ospf dead-interval (\d+)", s):
        i.dead = int(m[1])
    elif m := re.match(r"ip ospf network (\S+)", s):
        i.net_type = m[1]


def parse_ospf(dev: Dev, s: str) -> None:
    o = dev.ospf
    if m := re.match(r"network (\S+) (\S+) area", s):
        o["nets"].append((ip(m[1]), ip(m[2])))
    elif s == "passive-interface default":
        o["passive_default"] = True
    elif m := re.match(r"no passive-interface (\S+)", s):
        o["active"].add(norm(m[1]))
    elif m := re.match(r"default-information originate(?: metric (\d+))?", s):
        o["default"] = int(m[1]) if m[1] else 1
    elif m := re.match(r"router-id (\S+)", s):
        dev.rid = dev.rid or m[1]


def parse_bgp(dev: Dev, s: str, af: str | None) -> None:
    if s == "no bgp default ipv4-unicast":
        dev.default_ipv4_unicast = False
        return
    if m := re.match(r"bgp router-id (\S+)", s):
        dev.rid = m[1]
        return
    m = re.match(r"neighbor (\S+) (.+)", s)
    if m and ":" not in m[1] and af in (None, "ipv4"):
        n = dev.nbrs.setdefault(m[1], {"as": 0, "src": None, "active": dev.default_ipv4_unicast, "in": None, "out": None,
                                       "nhs": False, "orig": False})
        rest = m[2]
        if x := re.match(r"remote-as (\d+)", rest):
            n["as"] = int(x[1])
        elif x := re.match(r"update-source (\S+)", rest):
            n["src"] = norm(x[1])
        elif rest == "activate":
            n["active"] = True
        elif x := re.match(r"route-map (\S+) (in|out)", rest):
            n[x[2]] = x[1]
        elif rest == "next-hop-self":
            n["nhs"] = True
        elif rest == "default-originate":
            n["orig"] = True
    elif af in (None, "ipv4") and (m := re.match(r"network (\S+) mask (\S+)", s)):
        dev.networks.append(ipa.ip_network(f"{m[1]}/{m[2]}"))


def load(root: Path) -> dict:
    paste, over = root / "Paste_Ready", root / "Configurations" / "Member3_Overlays"
    devs = {}
    for name in ROUTERS + SWITCHES + ISPS:
        dev = Dev(name)
        if name in ROUTERS:
            files = [paste / f"{name}_1_base_routing.txt", paste / f"{name}_2_security.txt"]
        elif name in SWITCHES:
            sec = paste / f"{name}_2_security.txt"
            files = [paste / f"{name}.txt", sec if sec.exists() else over / f"{name}.cfg"]
        else:
            files = [paste / f"{name}.txt"]
        for f in files:
            parse(dev, f.read_text(encoding="utf-8"))
        dev.routing = dev.routing or name in ROUTERS + ISPS
        devs[name] = dev
    return devs


@dataclass
class Host:
    name: str
    ip: str
    sw: str
    vlan: int
    gw: str


@dataclass
class Pkt:
    proto: str
    src: str
    dst: str
    sport: int = 0
    dport: int = 0
    itype: str = ""
    ack: bool = False


class Net:
    """Trạng thái mạng sau hội tụ cho một tập lỗi cho trước."""

    def __init__(self, devs: dict, fail=()):
        self.devs = devs
        self.dead_dev = {f for f in fail if isinstance(f, str)}
        self.dead_if = {f for f in fail if isinstance(f, tuple)}
        self.tunnels = {}
        self.bgp = {d: {} for d in devs}
        self.defaults = {}
        self.links = self.l2_links()
        self.hosts = self.find_hosts()
        self.by_ip = {h.ip: h for h in self.hosts.values()}
        self.converge()

    # ------------------------------------------------------------ L2
    def up(self, d: str, name: str) -> bool:
        if d in self.dead_dev or (d, name) in self.dead_if:
            return False
        i = self.devs[d].intfs[name]
        if i.shut is True:
            return False
        if name.startswith("GigabitEthernet") and d in ROUTERS + ISPS:
            return i.shut is False
        return True

    def l2_links(self):
        out = []
        for d, dev in self.devs.items():
            for i in dev.intfs.values():
                if i.mode != "trunk" or not i.name.startswith("Gig"):
                    continue
                m = re.search(r"to (\S+) (Gi\d/\d)", i.desc)
                if m and m[1] > d and m[1] in self.devs:
                    o = self.devs[m[1]].intfs.get(norm(m[2]))
                    if o and o.mode == "trunk" and o.native == i.native:
                        out.append(((d, i.name), (m[1], o.name), i.allowed & o.allowed))
        return out

    def l2_conn(self, vlan: int, a: str, b: str) -> bool:
        if a in self.dead_dev or b in self.dead_dev:
            return False
        seen, q = {a}, deque([a])
        while q:
            u = q.popleft()
            if u == b:
                return True
            for (x, ix), (y, iy), vl in self.links:
                if vlan in vl and self.up(x, ix) and self.up(y, iy):
                    v = y if x == u else x if y == u else None
                    if v and v not in seen:
                        seen.add(v)
                        q.append(v)
        return False

    def svis(self, vlan: int, site: str):
        for d in SWITCHES:
            if d.split("-")[0] == site and f"Vlan{vlan}" in self.devs[d].intfs:
                yield d, self.devs[d].intfs[f"Vlan{vlan}"]

    def find_hosts(self):
        hosts = {}
        for d in SWITCHES:
            for i in self.devs[d].intfs.values():
                m = re.match(r"(\S+) eth0", i.desc)
                if not m or i.mode != "access":
                    continue
                site = d.split("-")[0]
                svi = next(s for sd, s in self.svis(i.access, site) if s.addr and self.devs[sd].routing)
                special = {"HCMC-SRV01": "10.1.160.10", "HCMC-AUTO01": "10.1.252.100"}
                addr = special.get(m[1]) or str(svi.addr.network.network_address + 11)  # đầu dải DHCP
                gw = svi.vip or str(svi.addr.ip)
                hosts[m[1]] = Host(m[1], addr, d, i.access, gw)
        return hosts

    def active(self, vlan: int, site: str, from_sw: str):
        """HSRP active: priority cao nhất trong số SVI còn sống và cùng miền L2."""
        c = [(s.prio, d, s) for d, s in self.svis(vlan, site) if s.vip and self.up(d, s.name) and self.l2_conn(vlan, from_sw, d)]
        return max(c, key=lambda x: x[0]) if c else None

    def owner(self, addr: str, vlan: int, site: str, sw: str):
        for d, s in self.svis(vlan, site):
            if s.addr and str(s.addr.ip) == addr and self.up(d, s.name):
                return (d, s) if self.l2_conn(vlan, sw, d) else None
        act = self.active(vlan, site, sw)
        return (act[1], act[2]) if act and act[2].vip == addr else None

    # ------------------------------------------------------------ RIB
    def connected(self, d):
        for i in self.devs[d].intfs.values():
            if i.addr and self.up(d, i.name) and (not i.name.startswith("Tunnel") or (d, i.name) in self.tunnels):
                yield i

    def build_rib(self):
        rib = {d: [] for d in self.devs}
        for d, dev in self.devs.items():
            for i in self.connected(d):
                rib[d].append((i.addr.network, 0, 0, None, i.name, "C"))
            for p, m, rest in dev.statics:
                net = ipa.ip_network(f"{p}/{m}")
                if rest[0] == "Null0":
                    rib[d].append((net, 1, 0, None, "Null0", "S"))
                else:
                    # ip route <net> <mask> [<intf>] [<next-hop>] [<AD>] [track N] [name X] [permanent]
                    oif = norm(rest[0]) if rest[0][0].isalpha() else None
                    args = rest[1:] if oif else rest
                    nh = args[0] if args and re.fullmatch(r"[\d.]+", args[0]) and "." in args[0] else None
                    args = args[1:] if nh else args
                    ad = int(args[0]) if args and args[0].isdigit() else 1
                    # IP SLA không mô phỏng được: coi track là up khi cổng ra còn up.
                    if not oif or self.up(d, oif):
                        rib[d].append((net, ad, 0, nh, oif, "S"))
            if dev.default_gw:
                rib[d].append((ipa.ip_network("0.0.0.0/0"), 1, 0, dev.default_gw, None, "S"))
        return rib

    def lookup(self, rib, d, addr, depth=0):
        a = ipa.ip_address(addr)
        cands = [r for r in rib[d] if a in r[0]]
        if not cands or depth > 8:
            return None
        best = min(cands, key=lambda r: (-r[0].prefixlen, r[1], r[2]))
        net, ad, metric, nh, oif, tag = best
        if oif == "Null0":
            return ("Null0", None, tag)
        if nh and not oif:
            inner = self.lookup(rib, d, nh, depth + 1)
            return (inner[0], inner[1] or nh, tag) if inner else None
        return (oif, nh, tag)

    def ospf_routes(self, rib):
        adj = defaultdict(list)
        names = list(self.devs)
        prefixes = defaultdict(list)
        def in_ospf(d, i):
            a = int(i.addr.ip)
            return any((a ^ n) & ~w & 0xFFFFFFFF == 0 for n, w in self.devs[d].ospf["nets"])
        for d in names:
            for i in self.devs[d].intfs.values():
                if i.addr and self.up(d, i.name) and in_ospf(d, i):
                    prefixes[d].append(i.addr.network)
        for a in names:
            da = self.devs[a]
            for ia in da.intfs.values():
                if not ia.addr or not self.up(a, ia.name) or not in_ospf(a, ia) or ia.addr.network.prefixlen == 32:
                    continue
                if da.ospf["passive_default"] and ia.name not in da.ospf["active"]:
                    continue
                for b in names:
                    if b == a:
                        continue
                    db = self.devs[b]
                    for ib in db.intfs.values():
                        if not ib.addr or ib.addr.network != ia.addr.network or not self.up(b, ib.name) or not in_ospf(b, ib):
                            continue
                        if db.ospf["passive_default"] and ib.name not in db.ospf["active"]:
                            continue
                        if (ia.hello, ia.dead, ia.net_type) != (ib.hello, ib.dead, ib.net_type):
                            continue
                        if ia.name.startswith("Vlan") and not self.l2_conn(int(ia.name[4:]), a, b):
                            continue
                        adj[a].append((b, ia.name, str(ib.addr.ip)))
        out = {d: [] for d in names}
        for src in names:
            if not self.devs[src].ospf["nets"]:
                continue
            dist, first = {src: 0}, {}
            pq = [(0, src, None)]
            while pq:
                c, u, f = heapq.heappop(pq)
                if c > dist.get(u, 1e9):
                    continue
                for v, oif, nh in sorted(adj[u]):
                    nf = f or (oif, nh)
                    if c + OSPF_COST < dist.get(v, 1e9):
                        dist[v] = c + OSPF_COST
                        first[v] = nf
                        heapq.heappush(pq, (c + OSPF_COST, v, nf))
            seen = {}
            for dst, cost in dist.items():
                if dst == src:
                    continue
                for net in prefixes[dst]:
                    c = cost + (1 if net.prefixlen == 32 else OSPF_COST)
                    if net not in seen or c < seen[net][0]:
                        seen[net] = (c, first[dst])
                metric = self.defaults.get(dst)
                if metric is not None:
                    net0 = ipa.ip_network("0.0.0.0/0")
                    if net0 not in seen or (metric, cost) < seen[net0][0]:
                        seen[net0] = ((metric, cost), first[dst])
            for net, (c, (oif, nh)) in seen.items():
                m = c if isinstance(c, int) else c[0] * 100000 + c[1]
                out[src].append((net, 110, m, nh, oif, "O"))
        return out

    def rm_eval(self, dev, name, prefix):
        """Trả về (permit?, local-pref set)."""
        if not name:
            return True, None
        for e in sorted(dev.rmaps.get(name, []), key=lambda e: e["seq"]):
            if all(plist_match(dev, m[1], prefix) for m in e["match"] if m[0] == "plist"):
                return e["action"] == "permit", e["lp"]
        return False, None

    def session_src(self, rib, d, nbr):
        n = self.devs[d].nbrs[nbr]
        if n["src"]:
            i = self.devs[d].intfs[n["src"]]
            return str(i.addr.ip) if i.addr else None
        r = self.lookup(rib, d, nbr)
        if r and r[0] and r[0] != "Null0":
            i = self.devs[d].intfs[r[0]]
            return str(i.addr.ip) if i.addr else None
        return None

    def bgp_sessions(self, rib):
        out = []
        for a, da in self.devs.items():
            for nip, n in da.nbrs.items():
                if not n["active"]:
                    continue
                for b, db in self.devs.items():
                    if b <= a or n["as"] != db.asn:
                        continue
                    src_a = self.session_src(rib, a, nip)
                    if not src_a or src_a not in db.nbrs or not db.nbrs[src_a]["active"] or db.nbrs[src_a]["as"] != da.asn:
                        continue
                    if self.session_src(rib, b, src_a) != nip:
                        continue
                    if self.tcp_ok(rib, a, src_a, b, nip):
                        out.append((a, nip, b, src_a))
        return out

    def tcp_ok(self, rib, a, sa, b, sb):
        for x, xs, y, ys in ((a, sa, b, sb), (b, sb, a, sa)):
            s = {}
            if self.walk(rib, x, Pkt("tcp", xs, ys, 40000, 179), s)[0] == "OK" and \
               self.walk(rib, y, Pkt("tcp", ys, xs, 179, 40000, ack=True), s)[0] == "OK":
                return True
        return False

    def run_bgp(self, rib, sessions):
        peers = defaultdict(list)
        for a, na, b, nb in sessions:  # na: IP của b nhìn từ a; nb: IP của a nhìn từ b
            peers[a].append((b, na, nb))
            peers[b].append((a, nb, na))
        tbl = {d: {} for d in self.devs}
        for d, dev in self.devs.items():
            for net in dev.networks:
                if any(r[0] == net and r[1] < 20 for r in rib[d]):
                    tbl[d][net] = [("local", (), 100, None, d, True)]
        for _ in range(40):
            new = {d: {n: [p for p in ps if p[5]] for n, ps in tbl[d].items()} for d in self.devs}
            for d, dev in self.devs.items():
                for peer, nip, myip in peers[d]:
                    ebgp = dev.asn != self.devs[peer].asn
                    nd = dev.nbrs[nip]
                    pdev = self.devs[peer]
                    pn = pdev.nbrs[myip]
                    emit = []
                    if ebgp and nd["orig"]:
                        emit.append((ipa.ip_network("0.0.0.0/0"), (), 100))
                    for net, paths in tbl[d].items():
                        best = self.best(paths)
                        if not best:
                            continue
                        if best[0] == "ibgp" and not ebgp:
                            continue
                        ok, _lp = self.rm_eval(dev, nd["out"], net)
                        if ok:
                            emit.append((net, best[1], best[2]))
                    for net, path, lp in emit:
                        path2 = (dev.asn,) + path if ebgp else path
                        if pdev.asn in path2:
                            continue
                        lp2 = 100 if ebgp else lp
                        ok, setlp = self.rm_eval(pdev, pn["in"], net)
                        if not ok:
                            continue
                        lp2 = setlp if setlp is not None else lp2
                        kind = "ebgp" if ebgp else "ibgp"
                        nh = myip
                        if not ebgp and not nd["nhs"]:
                            orig = next((b for b in tbl[d].get(net, []) if b[0] != "local"), None)
                            nh = orig[3] if orig else myip
                        new[peer].setdefault(net, []).append((kind, path2, lp2, nh, d, False))
            if new == tbl:
                break
            tbl = new
        return tbl

    @staticmethod
    def best(paths):
        """Chọn đường: tự sinh, local-pref cao, AS-path ngắn, eBGP trước iBGP, next-hop nhỏ."""
        return min(paths, key=lambda p: (0 if p[5] else 1, -p[2], len(p[1]), 0 if p[0] == "ebgp" else 1, str(p[3])), default=None)

    def tunnel_scan(self, rib):
        up = {}
        tuns = [(d, i) for d, dev in self.devs.items() for i in dev.intfs.values() if i.tun_dst and self.up(d, i.name)]
        for a, ia in tuns:
            sa = self.devs[a].intfs[ia.tun_src]
            if not sa.addr or not self.up(a, ia.tun_src) or not self.lookup(rib, a, ia.tun_dst):
                continue
            for b, ib in tuns:
                if b == a:
                    continue
                sb = self.devs[b].intfs[ib.tun_src]
                if not sb.addr or str(sb.addr.ip) != ia.tun_dst or ib.tun_dst != str(sa.addr.ip):
                    continue
                s = {}
                if self.walk(rib, a, Pkt("esp", str(sa.addr.ip), ia.tun_dst), s)[0] == "OK" and \
                   self.walk(rib, b, Pkt("esp", ia.tun_dst, str(sa.addr.ip)), s)[0] == "OK":
                    up[(a, ia.name)] = (b, ib.name)
        return up

    def converge(self):
        prev = None
        for _ in range(12):
            base = self.build_rib()
            ospf = self.ospf_routes(base)
            rib = {d: base[d] + ospf[d] + self.bgp_rib(d) for d in self.devs}
            self.rib = rib
            self.tunnels = self.tunnel_scan(rib)
            base = self.build_rib()
            rib = {d: base[d] + ospf[d] + self.bgp_rib(d) for d in self.devs}
            self.rib = rib
            sessions = self.bgp_sessions(rib)
            self.bgp = self.run_bgp(rib, sessions)
            new_def = {}
            rib2 = {d: base[d] + ospf[d] + self.bgp_rib(d) for d in self.devs}
            for d, dev in self.devs.items():
                m = dev.ospf["default"]
                if m is None:
                    continue
                routes = [r for r in rib2[d] if r[0].prefixlen == 0]
                if routes and min(routes, key=lambda r: r[1])[5] != "O":
                    new_def[d] = m
            self.defaults = new_def
            self.rib = rib2
            state = (repr(sorted(self.tunnels)), repr(sorted((d, str(n), v) for d, t in self.bgp.items() for n, v in t.items())), repr(sorted(new_def.items())))
            if state == prev:
                break
            prev = state
        base = self.build_rib()
        ospf = self.ospf_routes(base)
        self.rib = {d: base[d] + ospf[d] + self.bgp_rib(d) for d in self.devs}

    def bgp_rib(self, d):
        out = []
        for net, paths in self.bgp.get(d, {}).items():
            b = self.best(paths)
            if b and not b[5]:
                out.append((net, 20 if b[0] == "ebgp" else 200, 0, b[3], None, "B"))
        return out

    # ------------------------------------------------------------ DATA PLANE
    def local(self, d: str, addr: str) -> bool:
        dev = self.devs[d]
        site = d.split("-")[0]
        for i in dev.intfs.values():
            if not self.up(d, i.name):
                continue
            if i.addr and str(i.addr.ip) == addr:
                return True
            if i.vip == addr:
                a = self.active(int(i.name[4:]), site, d)
                if a and a[1] == d:
                    return True
        return False

    def acl_eval(self, dev: Dev, name: str, p: Pkt):
        for r in dev.acls.get(name, []):
            if r["proto"] != "ip" and r["proto"] != p.proto:
                continue
            if ((ip(p.src) ^ r["src"][0]) & ~r["src"][1] & 0xFFFFFFFF) or ((ip(p.dst) ^ r["dst"][0]) & ~r["dst"][1] & 0xFFFFFFFF):
                continue
            if r["sport"] and not r["sport"][0] <= p.sport <= r["sport"][1]:
                continue
            if r["dport"] and not r["dport"][0] <= p.dport <= r["dport"][1]:
                continue
            if r["est"] and not p.ack:
                continue
            if r["icmp"] and r["icmp"] != p.itype:
                continue
            return r["action"] == "permit", r["text"]
        return False, "implicit deny"

    def zbf(self, dev: Dev, zin: str, zout: str, p: Pkt, sess, d):
        """Trả về lý do chặn, hoặc None nếu cho qua; ghi phiên khi inspect."""
        if zin == zout or (not zin and not zout):
            return None
        if "self" in (zin, zout) and not (zout if zin == "self" else zin):
            return None  # giao diện không gắn zone <-> router: ZBF không can thiệp
        if not zin or not zout:
            return "interface không thuộc zone"
        key = (d, p.proto, p.dst, p.src)
        if key in sess:
            return None
        policy = dev.pairs.get((zin, zout))
        if not policy:
            return None if "self" in (zin, zout) else f"ZBF: không có zone-pair {zin}->{zout}"
        for cls, act in dev.policies[policy]:
            if cls == "class-default" or self.cls_match(dev, cls, p):
                if act == "drop":
                    return f"ZBF drop ({policy}/{cls})"
                if act == "inspect":
                    sess[(d, p.proto, p.src, p.dst)] = True
                return None
        return f"ZBF drop mặc định ({policy})"

    def cls_match(self, dev, cls, p):
        for kind, v in dev.classes[cls]:
            if kind == "proto" and v == p.proto:
                return True
            if kind == "acl" and self.acl_eval(dev, v, p)[0]:
                return True
        return False

    def nat_out(self, dev: Dev, d, in_i, out_i, p: Pkt, sess):
        if not in_i or in_i.nat != "inside" or out_i.nat != "outside":
            return
        for rm, iface in dev.nat_rules:
            for e in dev.rmaps.get(rm, []):
                oifs = [m[1] for m in e["match"] if m[0] == "oif"]
                acls = [m[1] for m in e["match"] if m[0] == "acl"]
                if e["action"] == "permit" and (not oifs or out_i.name in oifs) and all(self.acl_eval(dev, a, p)[0] for a in acls):
                    public = str(dev.intfs[iface].addr.ip)
                    sess[("nat", d, public, p.proto, p.dst)] = p.src
                    p.src = public
                    return

    def walk(self, rib, start: str, p: Pkt, sess, in_if: str = "", ttl: int = 48):
        """Chuyển tiếp từng hop. Trả về (kết quả, thiết bị đích, chuỗi hop, IP nguồn sau NAT)."""
        d = start
        trace = [d]
        for _ in range(ttl):
            dev = self.devs[d]
            i_in = dev.intfs.get(in_if) if in_if else None
            if i_in and i_in.acl_in:
                ok, why = self.acl_eval(dev, i_in.acl_in, p)
                if not ok:
                    return (f"BLOCK {d} {in_if} {i_in.acl_in}: {why}", d, trace, p.src)
            if i_in and i_in.nat == "outside":
                orig = sess.get(("nat", d, p.dst, p.proto, p.src))
                if orig:
                    p.dst = orig
            if self.local(d, p.dst):
                if i_in:
                    why = self.zbf(dev, i_in.zone, "self", p, sess, d)
                    if why:
                        return (f"BLOCK {d} {in_if}: {why}", d, trace, p.src)
                return ("OK", d, trace, p.src)
            if not dev.routing and in_if:
                return (f"DROP {d}: switch L2 không định tuyến", d, trace, p.src)
            route = self.lookup(rib, d, p.dst)
            if not route or route[0] is None:
                return (f"DROP {d}: không có route tới {p.dst}", d, trace, p.src)
            oif, nh, _tag = route
            if oif == "Null0":
                return (f"DROP {d}: Null0 cho {p.dst}", d, trace, p.src)
            i_out = dev.intfs[oif]
            why = self.zbf(dev, i_in.zone if i_in else "self", i_out.zone, p, sess, d)
            if why:
                return (f"BLOCK {d}->{oif}: {why}", d, trace, p.src)
            self.nat_out(dev, d, i_in, i_out, p, sess)
            target = nh or p.dst
            if oif.startswith("Tunnel"):
                peer = self.tunnels.get((d, oif))
                if not peer:
                    return (f"DROP {d}: {oif} không lên", d, trace, p.src)
                d, in_if = peer
                trace.append(d)
                continue
            nxt = self.next_hop(d, oif, target)
            if nxt is None:
                return (f"DROP {d}: không ARP được {target} qua {oif}", d, trace, p.src)
            if isinstance(nxt, Host):
                return ("OK", nxt.name, trace + [nxt.name], p.src) if nxt.ip == p.dst else (f"DROP {nxt.name}: host không định tuyến", nxt.name, trace, p.src)
            d, in_if = nxt
            trace.append(d)
        return (f"DROP: routing loop ({' > '.join(trace[-8:])})", d, trace, p.src)

    def next_hop(self, d: str, oif: str, target: str):
        i_out = self.devs[d].intfs[oif]
        if oif.startswith("Vlan"):
            vlan = int(oif[4:])
            site = d.split("-")[0]
            h = self.by_ip.get(target)
            if h and h.vlan == vlan and h.sw.split("-")[0] == site:
                return h if self.l2_conn(vlan, h.sw, d) else None
            own = self.owner(target, vlan, site, d)
            if own:
                return own[0], own[1].name
            for o, oi in self.svis(vlan, site):
                if o != d and oi.addr and str(oi.addr.ip) == target and self.up(o, oi.name) and self.l2_conn(vlan, d, o):
                    return o, oi.name
            for s in SWITCHES:  # SVI quản trị của switch L2
                si = self.devs[s].intfs.get(oif)
                if si and si.addr and str(si.addr.ip) == target and self.up(s, oif) and self.l2_conn(vlan, d, s):
                    return s, oif
            return None
        for o, odev in self.devs.items():
            if o == d:
                continue
            for oi in odev.intfs.values():
                if oi.addr and str(oi.addr.ip) == target and oi.addr.network == i_out.addr.network and self.up(o, oi.name):
                    return o, oi.name
        return None

    def from_host(self, h: Host, p: Pkt, sess):
        site = h.sw.split("-")[0]
        net = next(s.addr.network for _, s in self.svis(h.vlan, site) if s.addr and self.devs[_].routing)
        if ipa.ip_address(p.dst) in net:
            peer = self.by_ip.get(p.dst)
            if peer:
                return ("OK", peer.name, [h.name, peer.name], p.src) if self.l2_conn(h.vlan, h.sw, peer.sw) else ("DROP L2", "", [], p.src)
            own = self.owner(p.dst, h.vlan, site, h.sw)
            if not own:
                acc = next((s for s in SWITCHES if (si := self.devs[s].intfs.get(f"Vlan{h.vlan}")) and si.addr and str(si.addr.ip) == p.dst), None)
                if acc and self.l2_conn(h.vlan, h.sw, acc):
                    return self.walk(self.rib, acc, p, sess, f"Vlan{h.vlan}")
                return (f"DROP {h.name}: không ARP được {p.dst}", "", [h.name], p.src)
            return self.walk(self.rib, own[0], p, sess, own[1].name)
        own = self.owner(h.gw, h.vlan, site, h.sw)
        if not own:
            return (f"DROP {h.name}: gateway {h.gw} không tới được", "", [h.name], p.src)
        res = self.walk(self.rib, own[0], p, sess, own[1].name)
        return (res[0], res[1], [h.name] + res[2], res[3])

    def transact(self, src, dst: str, proto="icmp", sport=40000, dport=0, source=None):
        """Gửi một yêu cầu rồi trả lời; src là tên host hoặc thiết bị."""
        s = {}
        reply_type = "echo-reply"
        if src in self.hosts:
            h = self.hosts[src]
            p = Pkt(proto, h.ip, dst, sport, dport, "echo" if proto == "icmp" else "")
            res = self.from_host(h, p, s)
        else:
            sip = source or self.egress_ip(src, dst)
            if not sip:
                return f"DROP {src}: không có route tới {dst}", []
            p = Pkt(proto, sip, dst, sport, dport, "echo" if proto == "icmp" else "")
            res = self.walk(self.rib, src, p, s)
        if res[0] != "OK":
            return res[0], res[2]
        rp = Pkt(proto, dst, res[3], dport, sport, reply_type if proto == "icmp" else "", ack=proto == "tcp")
        if res[1] in self.hosts:
            back = self.from_host(self.hosts[res[1]], rp, s)
        else:
            back = self.walk(self.rib, res[1], rp, s)
        return back[0], res[2] + (back[2] if back[2] else [])

    def egress_ip(self, d, dst):
        r = self.lookup(self.rib, d, dst)
        if not r or not r[0] or r[0] == "Null0":
            return None
        a = self.devs[d].intfs[r[0]].addr
        return str(a.ip) if a else None


def plist_match(dev, name, prefix):
    for _seq, action, net, le in sorted(dev.plists.get(name, []), key=lambda x: x[0]):
        if prefix.prefixlen >= net.prefixlen and prefix.subnet_of(net) and prefix.prefixlen <= (le if le else net.prefixlen):
            return action == "permit"
    return False


def loop0(devs, d):
    return str(devs[d].intfs["Loopback0"].addr.ip)


def lint(root: Path) -> list:
    """Bắt lỗi cú pháp/nội dung nhìn được từ file, không cần IOS."""
    out = []
    for f in sorted((root / "Paste_Ready").glob("*.txt")):
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            m = re.match(r"\s*(?:permit|deny) (?:icmp|udp|tcp|ipv6) (.+)", line)
            if m and ":" in line:
                tok = m[1].split()
                bad = [t for t in tok if re.fullmatch(r"[0-9a-fA-F]*:[0-9a-fA-F:]*", t)]
                prev = {tok[i]: tok[i - 1] if i else "" for i in range(len(tok))}
                for t in bad:
                    if prev[t] != "host":
                        out.append(f"{f.name}:{n}: địa chỉ IPv6 thiếu /độ-dài hoặc 'host': {line.strip()}")
    for name in SWITCHES:
        if not (root / "Paste_Ready" / f"{name}_2_security.txt").exists():
            out.append(f"Paste_Ready thiếu overlay bảo mật của {name} (ACL/snooping/DAI sẽ không được nạp)")
    return out


def tests(net: Net):
    d = net.devs
    corp = [("PC-HQ-V10", 10), ("PC-HQ-V20", 20), ("PC-HQ-V30", 30), ("PC-HAN-V20", 20), ("PC-HAN-V60", 60), ("PC-DAD-V30", 30)]
    T = []
    add = lambda g, name, src, dst, want, **kw: T.append((g, name, src, dst, want, kw))
    h = lambda n: net.hosts[n].ip
    # Link trực tiếp + WAN
    seen = set()
    for a, da in d.items():
        for ia in da.intfs.values():
            if ia.addr and ia.addr.network.prefixlen == 30 and not ia.name.startswith("Tunnel"):
                for b, db in d.items():
                    if b != a:
                        for ib in db.intfs.values():
                            if ib.addr and ib.addr != ia.addr and ib.addr.network == ia.addr.network and (a, ia.name) not in seen:
                                seen.add((a, ia.name))
                                to_public_edge = a in ISPS and b in ROUTERS
                                add("Link /30", f"{a} {ia.name} -> {b} {ib.addr.ip}", a, str(ib.addr.ip), "BLOCK" if to_public_edge else "OK")
    # Loopback trong site
    for site, members in {"HCMC": ROUTERS[:2] + SWITCHES[:2], "HANOI": [ROUTERS[2]] + SWITCHES[4:6], "DANANG": [ROUTERS[3]] + SWITCHES[6:]}.items():
        for a in members:
            for b in members:
                if a != b:
                    add(f"OSPF {site}", f"{a} Lo0 -> {b} Lo0", a, loop0(d, b), "OK", source=loop0(d, a))
    # Tunnel + loopback liên site
    for a, b, t in [("HCMC-EDGE-RTR01", "HANOI-RND-RTR01", "Tunnel1"), ("HCMC-EDGE-RTR01", "DANANG-LOG-RTR01", "Tunnel1"),
                    ("HCMC-EDGE-RTR02", "HANOI-RND-RTR01", "Tunnel2"), ("HCMC-EDGE-RTR02", "DANANG-LOG-RTR01", "Tunnel2")]:
        add("Tunnel", f"{a} -> {b} {t}", a, str(d[b].intfs[t].addr.ip), "OK")
        add("Tunnel", f"{b} {t} -> {a}", b, next(str(i.addr.ip) for i in d[a].intfs.values() if i.tun_dst and i.tun_dst in {str(x.addr.ip) for x in d[b].intfs.values() if x.addr} and i.addr.network == d[b].intfs[t].addr.network), "OK")
    for a in ROUTERS:
        for b in ROUTERS:
            if a != b and a.split("-")[0] != b.split("-")[0]:
                add("Liên site", f"{a} Lo0 -> {b} Lo0", a, loop0(d, b), "OK", source=loop0(d, a))
    # Internet từ edge
    for a in ROUTERS:
        for dst, n in (("192.0.2.80", "Internet ISP-A"), ("192.0.2.53", "Internet ISP-B")):
            add("Edge Internet", f"{a} -> {n} {dst}", a, dst, "OK")
    # Host
    for pc, _vl in corp:
        add("PC gateway", f"{pc} -> gateway {net.hosts[pc].gw}", pc, net.hosts[pc].gw, "OK")
    for a, b in [("PC-HQ-V20", "PC-HAN-V20"), ("PC-HQ-V30", "PC-DAD-V30")]:
        add("Cùng VLAN liên site", f"{a} -> {b}", a, h(b), "OK")
        add("Cùng VLAN liên site", f"{b} -> {a}", b, h(a), "OK")
    for pc in ["PC-HQ-V10", "PC-HQ-V20", "PC-HQ-V30", "PC-HQ-V50", "PC-HAN-V20", "PC-HAN-V60", "PC-DAD-V30"]:
        add("PC Internet (PAT)", f"{pc} -> 192.0.2.80", pc, "192.0.2.80", "OK")
    for pc in ["PC-HQ-V40", "PC-HQ-V80", "PC-DAD-V40", "PC-DAD-V80"]:
        add("Chính sách chặn", f"{pc} -> Internet", pc, "192.0.2.80", "BLOCK")
    for a, b, n in [("PC-HQ-V50", "PC-HQ-V10", "Guest->Finance"), ("PC-HQ-V40", "PC-HQ-V10", "IoT->Finance"), ("PC-HQ-V10", "PC-HQ-V20", "Finance->RnD"),
                    ("PC-HQ-V10", "PC-HAN-V20", "BG-06 liên VLAN"), ("PC-HAN-V20", "PC-DAD-V30", "BG-06 liên VLAN")]:
        add("Chính sách chặn", f"{n}: {a} -> {b}", a, h(b), "BLOCK")
    add("Chính sách chặn", "Guest ping VIP VLAN10 (SE-01)", "PC-HQ-V50", "10.1.0.1", "BLOCK")
    add("Chính sách chặn", "Guest ping server (SE-01)", "PC-HQ-V50", "10.1.160.10", "BLOCK")
    add("Chính sách chặn", "Finance ping server (chỉ cho DNS/NTP)", "PC-HQ-V10", "10.1.160.10", "BLOCK")
    add("Chính sách chặn", "Server ping Internet", "HCMC-SRV01", "192.0.2.80", "BLOCK")
    for pc in ["PC-HQ-V10", "PC-HQ-V50", "PC-HQ-V40", "PC-HAN-V20", "PC-DAD-V30", "PC-DAD-V40"]:
        add("Dịch vụ DNS", f"{pc} -> DNS udp/53", pc, "10.1.160.10", "OK", proto="udp", dport=53)
    add("Dịch vụ DNS", "Server -> upstream 192.0.2.53 udp/53", "HCMC-SRV01", "192.0.2.53", "OK", proto="udp", dport=53)
    for sw, svi in [("HANOI-RND-SW01", "Vlan20"), ("HANOI-RND-SW02", "Vlan60"), ("DANANG-LOG-SW01", "Vlan30"), ("DANANG-LOG-SW01", "Vlan40"), ("HCMC-CORE-SW01", "Vlan10")]:
        add("DHCP relay", f"{sw} {svi} -> .10 udp/67", sw, "10.1.160.10", "OK", proto="udp", sport=67, dport=67, source=str(d[sw].intfs[svi].addr.ip))
    mgmt = {n: loop0(d, n) for n in ROUTERS + [s for s in SWITCHES if "ACC" not in s]}
    mgmt |= {s: str(d[s].intfs["Vlan99"].addr.ip) for s in SWITCHES if "ACC" in s}
    for n, a in mgmt.items():
        add("AUTO01 quản trị", f"AUTO01 ping {n} {a}", "HCMC-AUTO01", a, "OK")
        add("AUTO01 quản trị", f"AUTO01 ssh tcp/22 {n}", "HCMC-AUTO01", a, "OK", proto="tcp", dport=22)
    for pc in ["HCMC-SRV01", "PC-HQ-V10", "PC-HAN-V20", "PC-DAD-V30"]:
        add("AUTO01 quản trị", f"AUTO01 ping {pc}", "HCMC-AUTO01", h(pc), "OK")
    return T


FAILOVERS = [
    ("FO-01 CORE-SW01 mất link tới RTR01", [("HCMC-CORE-SW01", "GigabitEthernet0/0")]),
    ("FO-02 CORE-SW01 chết", ["HCMC-CORE-SW01"]),
    ("FO-03 RTR01 mất ISP-A", [("HCMC-EDGE-RTR01", "GigabitEthernet0/0")]),
    ("FO-04 Hà Nội mất ISP-A", [("HANOI-RND-RTR01", "GigabitEthernet0/0")]),
    ("Đà Nẵng mất ISP-A", [("DANANG-LOG-RTR01", "GigabitEthernet0/0")]),
    ("EDGE-RTR01 chết", ["HCMC-EDGE-RTR01"]),
    ("ACC-SW01 mất uplink chính", [("HCMC-ACC-SW01", "GigabitEthernet0/0")]),
    ("HANOI-SW01 chết", ["HANOI-RND-SW01"]),
]
FO_CHECKS = [("PC-HQ-V20", "PC-HAN-V20"), ("PC-HQ-V30", "PC-DAD-V30"), ("PC-HQ-V10", "192.0.2.80"), ("PC-HQ-V50", "192.0.2.80"),
             ("PC-HAN-V20", "192.0.2.80"), ("PC-HAN-V60", "192.0.2.80"), ("PC-DAD-V30", "192.0.2.80"),
             ("HCMC-AUTO01", "10.2.255.1"), ("HCMC-AUTO01", "10.3.255.1")]


def verdict(res: str) -> str:
    return "OK" if res == "OK" else "BLOCK" if res.startswith("BLOCK") else "DROP"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    ap.add_argument("--report", type=Path)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    devs = load(args.root)
    net = Net(devs)
    rows, bad = [], []
    counts = defaultdict(lambda: [0, 0])
    for g, name, src, dst, want, kw in tests(net):
        res, trace = net.transact(src, dst, **kw)
        got = verdict(res)
        ok = got == want or (want == "BLOCK" and got == "BLOCK")
        counts[g][0] += ok
        counts[g][1] += 1
        rows.append((g, name, want, got, ok, res))
        if not ok:
            bad.append((g, name, want, res, " > ".join(trace)))
    fo_rows = []
    for title, fail in FAILOVERS:
        n = Net(devs, fail)
        for src, dst in FO_CHECKS:
            if any(x in n.hosts and n.hosts[x].sw in n.dead_dev for x in (src, dst)):
                continue  # máy nối thẳng vào switch đã chết thì mất kết nối là đúng
            res, trace = n.transact(src, net.hosts[dst].ip if dst in net.hosts else dst)
            fo_rows.append((title, src, dst, verdict(res), res))
            if res != "OK":
                bad.append(("Failover", f"{title}: {src} -> {dst}", "OK", res, " > ".join(trace)))
    lints = lint(args.root)
    lines = ["# Kết quả mô phỏng ping OFFLINE", "",
             "> **Đây là mô phỏng, KHÔNG phải kết quả lab.** Sinh bởi `Tools/offline_ping_sim.py` từ các file `Paste_Ready`.",
             "> Không thay thế test EVE-NG: chỉ mô hình IPv4 (L2, OSPF, BGP, ACL, NAT, ZBF, GRE/IPsec); không chạy IOS, không đo hội tụ.",
             "> Kết quả lab thật nằm ở `Evidence/Verification_Matrix.xlsx` và `Evidence/EVIDENCE_CHECKLIST.md`.", "",
             "| Nhóm | Đúng kỳ vọng | Tổng |", "|---|---|---|"]
    for g, (o, t) in counts.items():
        lines.append(f"| {g} | {o} | {t} |")
    fo_ok = sum(r[3] == "OK" for r in fo_rows)
    lines += [f"| Failover ({len(FAILOVERS)} kịch bản) | {fo_ok} | {len(fo_rows)} |", "", "## Chi tiết", "", "| Nhóm | Kiểm tra | Kỳ vọng | Kết quả |", "|---|---|---|---|"]
    for g, name, want, got, ok, res in rows:
        lines.append(f"| {g} | {name} | {want} | {'✅' if ok else '❌'} {res if got != 'OK' else 'OK'} |")
    lines += ["", "## Failover", "", "| Kịch bản | Nguồn | Đích | Kết quả |", "|---|---|---|---|"]
    for t, s, dd, got, res in fo_rows:
        lines.append(f"| {t} | {s} | {dd} | {'✅' if got == 'OK' else '❌ ' + res} |")
    lines += ["", "## Lint file cấu hình", ""] + ([f"- {x}" for x in lints] or ["- Không có lỗi."])
    if bad:
        lines += ["", "## Sai kỳ vọng", ""] + [f"- {g}: {n}: {r} ({t})" for g, n, _w, r, t in bad]
    text = "\n".join(lines) + "\n"
    if args.report:
        args.report.write_text(text, encoding="utf-8", newline="\n")
    total = sum(t for _o, t in counts.values()) + len(fo_rows)
    print(f"MÔ PHỎNG OFFLINE: {total - len(bad)}/{total} đúng kỳ vọng; lint: {len(lints)} lỗi")
    for g, (o, t) in counts.items():
        print(f"  {g:22} {o}/{t}")
    print(f"  {'Failover':22} {fo_ok}/{len(fo_rows)}")
    for g, n, want, r, tr in bad[:40]:
        print(f"  [SAI] {g}: {n} (kỳ vọng {want}) -> {r}\n        {tr}")
    for x in lints[:12]:
        print("  [LINT]", x)
    return 1 if bad or lints else 0


if __name__ == "__main__":
    raise SystemExit(main())
