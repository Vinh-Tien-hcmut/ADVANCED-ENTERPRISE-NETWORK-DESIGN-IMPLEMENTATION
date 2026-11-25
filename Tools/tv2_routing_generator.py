#!/usr/bin/env python3
"""Bộ sinh cấu hình Routing/WAN/NAT cho Thành viên 2 (TVI - BTL2).

Cập nhật theo phản hồi TV1 (PR #8) và kế hoạch sửa lỗi BTL2:
- Giữ `network <site_v4> mask 255.255.0.0` (kèm route Null0) để mô phỏng liên site & DHCP relay.
- Đồng bộ IPv6 Loopback0 (`2001:db8:<site>:ff::<idx>/128`) và Tunnel (`2001:db8:0:1::/127`) theo schema.
- T5 chỉ nhận prefix của site đầu kia (route-map RM_T5_IN, LP 250), không làm transit tới HQ:
  Hà Nội <-> Đà Nẵng đi thẳng qua T5, và không còn routing loop khi HQ chỉ còn RTR02.
- Mặc định ghi placeholder `<PSK_CHUNG_CUA_LAB>` để an toàn khi chạy CI / secret_scan.
"""

from __future__ import annotations

import argparse
import getpass
import logging
import os
import re
import sys
import tempfile
from ipaddress import (
    IPv4Address,
    IPv4Interface,
    IPv4Network,
    IPv6Address,
    IPv6Interface,
    IPv6Network,
)
from pathlib import Path
from typing import Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

LOG = logging.getLogger("tv2_routing")

OUTPUT_SUBDIR = Path("Configurations") / "Member2_Overlays"
PSK_ENV_DEFAULT = "TVI_IPSEC_PSK"
BGP_MD5_ENV_DEFAULT = "TVI_BGP_MD5_KEY"
PSK_PLACEHOLDER = "<PSK_CHUNG_CUA_LAB>"

OSPF_REF_BW_MBPS = 100000
BFD_TX_MS = 300
BFD_RX_MS = 300
BFD_MULTIPLIER = 3

DPD_INTERVAL_S = 10
DPD_RETRY_S = 3

TUNNEL_IP_MTU = 1400
TUNNEL_TCP_MSS_V4 = 1360
TUNNEL_TCP_MSS_V6 = 1340
DEFAULT_REDIST_METRIC = 10
BGP_MAX_PREFIX_ISP = 16
BGP_MAX_PREFIX_PEER = 64

IP_SLA_FREQ_S = 2
IP_SLA_TIMEOUT_MS = 1000
IP_SLA_THRESHOLD_MS = 500

PSK_PATTERN = re.compile(r"^[!-~]{12,}$")


class _Frozen(BaseModel):
    """Base model bất biến, cấm field lạ."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class Site(_Frozen):
    """Thông tin một site của TVI."""

    id: int = Field(ge=1, le=9)
    name: str
    asn: int = Field(ge=64512, le=65534)

    @property
    def v4_aggregate(self) -> IPv4Network:
        """Dải tổng hợp IPv4 /16 của site."""
        return IPv4Network(f"10.{self.id}.0.0/16")

    @property
    def v6_aggregate(self) -> IPv6Network:
        """Dải tổng hợp IPv6 /48 của site."""
        return IPv6Network(f"2001:db8:{self.id}::/48")


class WanLink(_Frozen):
    """Kênh WAN nối router biên tới ISP."""

    iface: str = Field(pattern=r"^Gi\d+/\d+$")
    ip: IPv4Interface
    isp_ip: IPv4Address
    isp_asn: int
    local_pref: int = Field(ge=1, le=1000)
    sla_id: int = Field(ge=1, le=999)
    track_id: int = Field(ge=1, le=999)
    default_admin_distance: int = Field(default=250, ge=1, le=254)

    @field_validator("ip")
    @classmethod
    def _must_be_p2p(cls, v: IPv4Interface) -> IPv4Interface:
        if v.network.prefixlen != 30:
            raise ValueError(f"WAN {v} phải là /30")
        return v

    @model_validator(mode="after")
    def _same_subnet(self) -> "WanLink":
        if self.isp_ip not in self.ip.network or self.isp_ip == self.ip.ip:
            raise ValueError(f"isp_ip {self.isp_ip} không hợp lệ trong {self.ip.network}")
        return self


class Router(_Frozen):
    """Router biên thuộc phạm vi TV2."""

    hostname: str = Field(pattern=r"^[A-Z0-9-]+$")
    site_id: int = Field(ge=1, le=9)
    index: int = Field(ge=1, le=254)
    lan_interfaces: list[str] = Field(min_length=1)
    wans: list[WanLink] = Field(min_length=1)
    ospf_default_metric: Optional[int] = Field(default=None, ge=1, le=16777214)
    ibgp_peer: Optional[str] = None

    @field_validator("lan_interfaces")
    @classmethod
    def _valid_ifaces(cls, v: list[str]) -> list[str]:
        for name in v:
            if not re.fullmatch(r"Gi\d+/\d+", name):
                raise ValueError(f"Tên interface không hợp lệ: {name}")
        return v

    @property
    def router_id(self) -> IPv4Address:
        """Router-ID / Loopback0 IPv4."""
        return IPv4Address(f"10.{self.site_id}.255.{self.index}")

    @property
    def loopback_v6(self) -> IPv6Interface:
        """Loopback0 IPv6 /128 theo schema (:ff::)."""
        return IPv6Interface(f"2001:db8:{self.site_id}:ff::{self.index}/128")


class TunnelEnd(_Frozen):
    """Đầu kết thúc tunnel trên một router."""

    router: str
    src_iface: str


class TunnelLink(_Frozen):
    """Tunnel GRE/IPsec dual-stack giữa hai router."""

    name: str
    net_v4: IPv4Network
    net_v6: IPv6Network
    a: TunnelEnd
    b: TunnelEnd
    local_pref: int = Field(ge=1, le=1000)
    enabled: bool = True
    # Tunnel ngang giữa 2 chi nhánh (T5): chỉ nhận prefix của chính site đầu kia, không làm transit
    peer_site_only: bool = False

    @model_validator(mode="after")
    def _prefix_len(self) -> "TunnelLink":
        if self.net_v4.prefixlen != 30 or self.net_v6.prefixlen != 127:
            raise ValueError("Tunnel phải là IPv4 /30 và IPv6 /127")
        return self


class ResolvedTunnel(_Frozen):
    """Tunnel đã ánh xạ theo góc nhìn từng router."""

    tunnel_id: int
    name: str
    peer_hostname: str
    peer_asn: int
    local_v4: IPv4Address
    peer_v4: IPv4Address
    local_v6: IPv6Address
    peer_v6: IPv6Address
    v6_prefixlen: int
    src_iface: str
    dst_ip: IPv4Address
    isp_gateway: IPv4Address
    local_pref: int
    peer_site_id: int
    peer_site_only: bool


class Topology(_Frozen):
    """Toàn bộ topology routing/WAN của TV2."""

    sites: list[Site]
    routers: list[Router]
    tunnels: list[TunnelLink]

    @model_validator(mode="after")
    def _consistency(self) -> "Topology":
        site_ids = [s.id for s in self.sites]
        if len(set(site_ids)) != len(site_ids):
            raise ValueError("site_id bị trùng")
        names = [r.hostname for r in self.routers]
        if len(set(names)) != len(names):
            raise ValueError("hostname bị trùng")
        slots = [(r.site_id, r.index) for r in self.routers]
        if len(set(slots)) != len(slots):
            raise ValueError("Trùng (site_id, index)")

        track_ids = [w.track_id for r in self.routers for w in r.wans]
        sla_ids = [w.sla_id for r in self.routers for w in r.wans]
        if len(set(track_ids)) != len(track_ids) or len(set(sla_ids)) != len(sla_ids):
            raise ValueError("Trùng IP SLA ID hoặc Track ID")

        by_name = {r.hostname: r for r in self.routers}
        for r in self.routers:
            if r.site_id not in set(site_ids):
                raise ValueError(f"{r.hostname}: site_id {r.site_id} không tồn tại")
            if r.ibgp_peer is not None:
                peer = by_name.get(r.ibgp_peer)
                if peer is None or peer.site_id != r.site_id or peer.ibgp_peer != r.hostname:
                    raise ValueError(f"{r.hostname}: ibgp_peer không đối xứng/cùng site")

        active_tunnels = [t for t in self.tunnels if t.enabled]
        for i, a4 in enumerate(t.net_v4 for t in active_tunnels):
            for b4 in (t.net_v4 for t in active_tunnels[i + 1 :]):
                if a4.overlaps(b4):
                    raise ValueError(f"Chồng lấn IPv4 tunnel: {a4} / {b4}")
        for i, a6 in enumerate(t.net_v6 for t in active_tunnels):
            for b6 in (t.net_v6 for t in active_tunnels[i + 1 :]):
                if a6.overlaps(b6):
                    raise ValueError(f"Chồng lấn IPv6 tunnel: {a6} / {b6}")

        for t in active_tunnels:
            ra, rb = by_name.get(t.a.router), by_name.get(t.b.router)
            if ra is None or rb is None:
                raise ValueError(f"Tunnel {t.name}: thiếu router")
            _wan_of(ra, t.a.src_iface)
            _wan_of(rb, t.b.src_iface)
        return self

    def site(self, site_id: int) -> Site:
        return next(s for s in self.sites if s.id == site_id)

    def router(self, hostname: str) -> Router:
        return next(r for r in self.routers if r.hostname == hostname)


def _wan_of(router: Router, iface: str) -> WanLink:
    for w in router.wans:
        if w.iface == iface:
            return w
    raise ValueError(f"{router.hostname}: không có WAN {iface}")


def resolve_tunnels(topo: Topology, router: Router) -> list[ResolvedTunnel]:
    """Sinh danh sách tunnel đang kích hoạt cho một router."""
    out: list[ResolvedTunnel] = []
    for t in topo.tunnels:
        if not t.enabled:
            continue
        if router.hostname == t.a.router:
            mine, theirs, my_host, peer_host = t.a, t.b, 1, 2
        elif router.hostname == t.b.router:
            mine, theirs, my_host, peer_host = t.b, t.a, 2, 1
        else:
            continue
        peer = topo.router(theirs.router)
        out.append(
            ResolvedTunnel(
                tunnel_id=len(out) + 1,
                name=t.name,
                peer_hostname=peer.hostname,
                peer_asn=topo.site(peer.site_id).asn,
                local_v4=t.net_v4[my_host],
                peer_v4=t.net_v4[peer_host],
                local_v6=t.net_v6[my_host - 1],
                peer_v6=t.net_v6[peer_host - 1],
                v6_prefixlen=t.net_v6.prefixlen,
                src_iface=mine.src_iface,
                dst_ip=_wan_of(peer, theirs.src_iface).ip.ip,
                isp_gateway=_wan_of(router, mine.src_iface).isp_ip,
                local_pref=t.local_pref,
                peer_site_id=peer.site_id,
                peer_site_only=t.peer_site_only,
            )
        )
    return out


def render_base_and_ipsla(router: Router) -> list[str]:
    """Sinh cấu hình nền Loopback0, WAN, BFD interface và IP SLA + track."""
    cfg = [
        "!",
        "! --- [BASE + TASK 7/8] Loopback0, WAN, BFD & IP SLA ---",
        "ip cef",
        "ipv6 unicast-routing",
        "ipv6 cef",
        "interface Loopback0",
        " description Router-ID / BGP+OSPF source",
        f" ip address {router.router_id} 255.255.255.255",
        f" ipv6 address {router.loopback_v6}",
    ]
    for w in router.wans:
        cfg += [
            f"interface {w.iface}",
            f" description WAN to ISP AS{w.isp_asn}",
            f" ip address {w.ip.ip} {w.ip.netmask}",
            f" bfd interval {BFD_TX_MS} min_rx {BFD_RX_MS} multiplier {BFD_MULTIPLIER}",
            " no shutdown",
        ]

    for w in router.wans:
        cfg += [
            f"ip sla {w.sla_id}",
            f" icmp-echo {w.isp_ip} source-interface {w.iface}",
            f" threshold {IP_SLA_THRESHOLD_MS}",
            f" timeout {IP_SLA_TIMEOUT_MS}",
            f" frequency {IP_SLA_FREQ_S}",
            f"ip sla schedule {w.sla_id} life forever start-time now",
            f"track {w.track_id} ip sla {w.sla_id} reachability",
            " delay down 2 up 4",
            f"ip route 0.0.0.0 0.0.0.0 {w.iface} {w.isp_ip} {w.default_admin_distance} track {w.track_id}",
        ]
    return cfg


def render_policy(topo: Topology, router: Router, tunnels: list[ResolvedTunnel]) -> list[str]:
    """Sinh prefix-list và route-map."""
    own = topo.site(router.site_id)
    remote = [s for s in topo.sites if s.id != own.id]
    cfg = [
        "!",
        "! --- [TASK 9] Prefix-list (Bogon + Aggregate) & Route-map ---",
        "ip prefix-list DEFAULT_ONLY seq 5 permit 0.0.0.0/0",
        "ip prefix-list BOGON_V4 seq 5 deny 0.0.0.0/8 le 32",
        "ip prefix-list BOGON_V4 seq 10 deny 10.0.0.0/8 le 32",
        "ip prefix-list BOGON_V4 seq 15 deny 127.0.0.0/8 le 32",
        "ip prefix-list BOGON_V4 seq 20 deny 169.254.0.0/16 le 32",
        "ip prefix-list BOGON_V4 seq 25 deny 172.16.0.0/12 le 32",
        "ip prefix-list BOGON_V4 seq 30 deny 192.168.0.0/16 le 32",
        "ip prefix-list BOGON_V4 seq 35 deny 224.0.0.0/4 le 32",
        "ip prefix-list BOGON_V4 seq 40 deny 240.0.0.0/4 le 32",
        "ip prefix-list BOGON_V4 seq 100 permit 0.0.0.0/0 le 32",
    ]
    for i, s in enumerate(topo.sites, start=1):
        cfg.append(f"ip prefix-list TVI_AGGREGATES seq {i * 5} permit {s.v4_aggregate}")
    for i, s in enumerate(topo.sites, start=1):
        cfg.append(f"ipv6 prefix-list TVI_AGGREGATES_V6 seq {i * 5} permit {s.v6_aggregate}")
    for i, s in enumerate(remote, start=1):
        cfg.append(f"ipv6 prefix-list V6_REMOTE_SITES seq {i * 5} permit {s.v6_aggregate}")

    cfg.append("route-map RM_ISP_OUT deny 10")
    for pref in sorted({w.local_pref for w in router.wans}, reverse=True):
        cfg += [
            f"route-map RM_ISP_IN_{pref} permit 10",
            " match ip address prefix-list DEFAULT_ONLY",
            f" set local-preference {pref}",
        ]
    for t in tunnels:
        if not t.peer_site_only:
            continue
        ps = topo.site(t.peer_site_id)
        cfg += [
            f"ip prefix-list SITE{ps.id}_ONLY seq 5 permit {ps.v4_aggregate}",
            f"ipv6 prefix-list SITE{ps.id}_ONLY_V6 seq 5 permit {ps.v6_aggregate}",
            f"route-map RM_{t.name}_IN permit 10",
            f" match ip address prefix-list SITE{ps.id}_ONLY",
            f" set local-preference {t.local_pref}",
            f"route-map RM_{t.name}_IN_V6 permit 10",
            f" match ipv6 address prefix-list SITE{ps.id}_ONLY_V6",
            f" set local-preference {t.local_pref}",
        ]
    for pref in sorted({t.local_pref for t in tunnels if not t.peer_site_only}, reverse=True):
        cfg += [
            f"route-map RM_TUNNEL_IN_{pref} permit 10",
            " match ip address prefix-list TVI_AGGREGATES",
            f" set local-preference {pref}",
            f"route-map RM_TUNNEL6_IN_{pref} permit 10",
            " match ipv6 address prefix-list TVI_AGGREGATES_V6",
            f" set local-preference {pref}",
        ]
    cfg += [
        "route-map RM_BGP_V6_TO_OSPF permit 10",
        " match ipv6 address prefix-list V6_REMOTE_SITES",
    ]
    return cfg


def _rm_in(t: ResolvedTunnel, v6: bool = False) -> str:
    """Tên route-map inbound cho tunnel: T5 dùng route-map riêng chỉ nhận site đầu kia."""
    if t.peer_site_only:
        return f"RM_{t.name}_IN_V6" if v6 else f"RM_{t.name}_IN"
    return f"RM_TUNNEL6_IN_{t.local_pref}" if v6 else f"RM_TUNNEL_IN_{t.local_pref}"


def render_ipsec_tunnels(tunnels: list[ResolvedTunnel], psk_display: str) -> list[str]:
    """Sinh IPsec profile có DPD và các GRE Tunnel dual-stack."""
    cfg = [
        "!",
        "! --- [TASK 5, 6, 10] IPSEC (WITH DPD) + GRE TUNNEL ---",
        "crypto isakmp policy 10",
        " encr aes 256",
        " hash sha",
        " authentication pre-share",
        " group 14",
        f"crypto isakmp keepalive {DPD_INTERVAL_S} {DPD_RETRY_S} periodic",
    ]
    for t in tunnels:
        cfg.append(f"! NHAP TAY PSK KHI NAP LAB: crypto isakmp key {psk_display} address {t.dst_ip}")
    cfg += [
        "crypto ipsec transform-set TS_AES256 esp-aes 256 esp-sha-hmac",
        " mode transport",
        "crypto ipsec profile IPSEC_PROF",
        " set transform-set TS_AES256",
    ]
    for t in tunnels:
        cfg += [
            f"interface Tunnel{t.tunnel_id}",
            f" description {t.name} GRE/IPsec to {t.peer_hostname}",
            f" ip address {t.local_v4} 255.255.255.252",
            f" ipv6 address {t.local_v6}/{t.v6_prefixlen}",
            f" tunnel source {t.src_iface}",
            f" tunnel destination {t.dst_ip}",
            " tunnel protection ipsec profile IPSEC_PROF",
            f" ip mtu {TUNNEL_IP_MTU}",
            f" ip tcp adjust-mss {TUNNEL_TCP_MSS_V4}",
            f" ipv6 mtu {TUNNEL_IP_MTU}",
            f" ipv6 tcp adjust-mss {TUNNEL_TCP_MSS_V6}",
            f" bfd interval {BFD_TX_MS} min_rx {BFD_RX_MS} multiplier {BFD_MULTIPLIER}",
            f"ip route {t.dst_ip} 255.255.255.255 {t.src_iface} {t.isp_gateway}",
        ]
    return cfg


def render_ospf(topo: Topology, router: Router) -> list[str]:
    """Sinh OSPFv2/OSPFv3 với BFD."""
    site = topo.site(router.site_id)
    metric = router.ospf_default_metric
    default_line = (
        " default-information originate"
        if metric is None
        else f" default-information originate metric {metric}"
    )
    v6_metric = DEFAULT_REDIST_METRIC if metric is None else metric
    no_passive = [f" no passive-interface {i}" for i in router.lan_interfaces]
    cfg = [
        "!",
        "! --- [TASK 5 & 7] OSPFv2 & OSPFv3 + BFD ---",
        "router ospf 1",
        f" router-id {router.router_id}",
        f" auto-cost reference-bandwidth {OSPF_REF_BW_MBPS}",
        " bfd all-interfaces",
        " passive-interface default",
        *no_passive,
        f" network {site.v4_aggregate.network_address} {site.v4_aggregate.hostmask} area 0",
        default_line,
        "!",
        "ipv6 router ospf 1",
        f" router-id {router.router_id}",
        " passive-interface default",
        *no_passive,
        f" redistribute bgp {site.asn} metric {v6_metric} metric-type 2 route-map RM_BGP_V6_TO_OSPF",
        "!",
        "interface Loopback0",
        " ipv6 ospf 1 area 0",
    ]
    for iface in router.lan_interfaces:
        cfg += [
            f"interface {iface}",
            " ip ospf network point-to-point",
            " ipv6 ospf 1 area 0",
            " ipv6 ospf network point-to-point",
        ]
    return cfg


def render_bgp(
    topo: Topology,
    router: Router,
    tunnels: list[ResolvedTunnel],
    bgp_md5_key: Optional[str],
) -> list[str]:
    """Sinh BGP dual-stack với `network` statement cho site aggregate."""
    site = topo.site(router.site_id)
    cfg = [
        "!",
        "! --- [TASK 5, 7, 9] BGP DUAL-STACK + BFD + HARDENING ---",
        f"router bgp {site.asn}",
        f" bgp router-id {router.router_id}",
        " bgp log-neighbor-changes",
        " no bgp default ipv4-unicast",
    ]

    md5_line = f" neighbor {{ip}} password {bgp_md5_key}" if bgp_md5_key else None

    for w in router.wans:
        cfg += [
            f" neighbor {w.isp_ip} remote-as {w.isp_asn}",
            f" neighbor {w.isp_ip} description ISP AS{w.isp_asn}",
            f" neighbor {w.isp_ip} fall-over bfd",
        ]
        if md5_line:
            cfg.append(md5_line.format(ip=w.isp_ip))

    for t in tunnels:
        cfg += [
            f" neighbor {t.peer_v4} remote-as {t.peer_asn}",
            f" neighbor {t.peer_v4} description {t.peer_hostname} {t.name} v4",
            f" neighbor {t.peer_v4} fall-over bfd",
            f" neighbor {t.peer_v6} remote-as {t.peer_asn}",
            f" neighbor {t.peer_v6} description {t.peer_hostname} {t.name} v6",
        ]

    ibgp_v4: Optional[IPv4Address] = None
    ibgp_v6: Optional[IPv6Address] = None
    if router.ibgp_peer is not None:
        peer = topo.router(router.ibgp_peer)
        ibgp_v4, ibgp_v6 = peer.router_id, peer.loopback_v6.ip
        for addr in (ibgp_v4, ibgp_v6):
            cfg += [
                f" neighbor {addr} remote-as {site.asn}",
                f" neighbor {addr} description iBGP {peer.hostname}",
                f" neighbor {addr} update-source Loopback0",
            ]
            if addr == ibgp_v4:
                cfg.append(f" neighbor {addr} fall-over bfd")

    cfg += [
        " !",
        " address-family ipv4",
        f"  network {site.v4_aggregate.network_address} mask {site.v4_aggregate.netmask}",
    ]
    for w in router.wans:
        cfg += [
            f"  neighbor {w.isp_ip} activate",
            f"  neighbor {w.isp_ip} prefix-list BOGON_V4 in",
            f"  neighbor {w.isp_ip} route-map RM_ISP_IN_{w.local_pref} in",
            f"  neighbor {w.isp_ip} route-map RM_ISP_OUT out",
            f"  neighbor {w.isp_ip} maximum-prefix {BGP_MAX_PREFIX_ISP} 80",
        ]
    for t in tunnels:
        cfg += [
            f"  neighbor {t.peer_v4} activate",
            f"  neighbor {t.peer_v4} route-map {_rm_in(t)} in",
            f"  neighbor {t.peer_v4} maximum-prefix {BGP_MAX_PREFIX_PEER} 80",
        ]
    if ibgp_v4 is not None:
        cfg += [f"  neighbor {ibgp_v4} activate", f"  neighbor {ibgp_v4} next-hop-self"]

    cfg += [
        " exit-address-family",
        " !",
        " address-family ipv6",
        f"  network {site.v6_aggregate}",
    ]
    for t in tunnels:
        cfg += [
            f"  neighbor {t.peer_v6} activate",
            f"  neighbor {t.peer_v6} route-map {_rm_in(t, v6=True)} in",
            f"  neighbor {t.peer_v6} maximum-prefix {BGP_MAX_PREFIX_PEER} 80",
        ]
    if ibgp_v6 is not None:
        cfg += [f"  neighbor {ibgp_v6} activate", f"  neighbor {ibgp_v6} next-hop-self"]
    cfg += [
        " exit-address-family",
        "!",
        f"ip route {site.v4_aggregate.network_address} {site.v4_aggregate.netmask} Null0",
        f"ipv6 route {site.v6_aggregate} Null0",
    ]
    return cfg


def render_nat(topo: Topology, router: Router) -> list[str]:
    """Sinh NAT overload theo route-map cho từng WAN."""
    site = topo.site(router.site_id)
    cfg = ["!", "! --- [STEP 7] NAT OVERLOAD ---", "ip access-list extended ACL-NAT"]
    for s in topo.sites:
        cfg.append(
            f" deny ip {site.v4_aggregate.network_address} {site.v4_aggregate.hostmask}"
            f" {s.v4_aggregate.network_address} {s.v4_aggregate.hostmask}"
        )
    cfg.append(
        f" permit ip {site.v4_aggregate.network_address} {site.v4_aggregate.hostmask} any"
    )
    for idx, w in enumerate(router.wans, start=1):
        cfg += [
            f"route-map RM-NAT-{idx} permit 10",
            " match ip address ACL-NAT",
            f" match interface {w.iface}",
            f"ip nat inside source route-map RM-NAT-{idx} interface {w.iface} overload",
            f"interface {w.iface}",
            " ip nat outside",
        ]
    for iface in router.lan_interfaces:
        cfg += [f"interface {iface}", " ip nat inside"]
    return cfg


def render_router(
    topo: Topology,
    router: Router,
    psk_display: str,
    bgp_md5_key: Optional[str],
) -> str:
    """Ghép cấu hình hoàn chỉnh cho một router biên."""
    tunnels = resolve_tunnels(topo, router)
    lines = [
        f"! {router.hostname} - Member 2 (OSPF/BGP/WAN/IPsec/NAT) - SINH TỰ ĐỘNG, KHÔNG SỬA TAY",
        "! Lưu ý: EVPN-VXLAN là mục thiết kế/PoC riêng (Task 11), không giả vờ cấu hình trên vIOS.",
        *render_base_and_ipsla(router),
        *render_policy(topo, router, tunnels),
        *render_ipsec_tunnels(tunnels, psk_display),
        *render_ospf(topo, router),
        *render_bgp(topo, router, tunnels, bgp_md5_key),
        *render_nat(topo, router),
        "!",
    ]
    text = "\n".join(lines) + "\n"
    if "None" in text or "{" in text or "}" in text:
        raise ValueError(f"{router.hostname}: output chứa placeholder chưa thay")
    return text


def build_topology(include_t5: bool = True) -> Topology:
    """Khai báo topology TVI cho TV2."""
    isp_a, isp_b = 64500, 64501
    return Topology(
        sites=[
            Site(id=1, name="HCMC", asn=65001),
            Site(id=2, name="HANOI", asn=65002),
            Site(id=3, name="DANANG", asn=65003),
        ],
        routers=[
            Router(
                hostname="HCMC-EDGE-RTR01",
                site_id=1,
                index=1,
                lan_interfaces=["Gi0/1", "Gi0/2", "Gi0/3"],
                wans=[
                    WanLink(
                        iface="Gi0/0",
                        ip=IPv4Interface("203.0.113.2/30"),
                        isp_ip=IPv4Address("203.0.113.1"),
                        isp_asn=isp_a,
                        local_pref=200,
                        sla_id=101,
                        track_id=101,
                        default_admin_distance=250,
                    )
                ],
                ospf_default_metric=10,
                ibgp_peer="HCMC-EDGE-RTR02",
            ),
            Router(
                hostname="HCMC-EDGE-RTR02",
                site_id=1,
                index=2,
                lan_interfaces=["Gi0/1", "Gi0/2", "Gi0/3"],
                wans=[
                    WanLink(
                        iface="Gi0/0",
                        ip=IPv4Interface("198.51.100.2/30"),
                        isp_ip=IPv4Address("198.51.100.1"),
                        isp_asn=isp_b,
                        local_pref=100,
                        sla_id=102,
                        track_id=102,
                        default_admin_distance=252,
                    )
                ],
                ospf_default_metric=20,
                ibgp_peer="HCMC-EDGE-RTR01",
            ),
            Router(
                hostname="HANOI-RND-RTR01",
                site_id=2,
                index=1,
                lan_interfaces=["Gi0/2", "Gi0/3"],
                wans=[
                    WanLink(
                        iface="Gi0/0",
                        ip=IPv4Interface("203.0.113.6/30"),
                        isp_ip=IPv4Address("203.0.113.5"),
                        isp_asn=isp_a,
                        local_pref=200,
                        sla_id=201,
                        track_id=201,
                        default_admin_distance=250,
                    ),
                    WanLink(
                        iface="Gi0/1",
                        ip=IPv4Interface("198.51.100.6/30"),
                        isp_ip=IPv4Address("198.51.100.5"),
                        isp_asn=isp_b,
                        local_pref=100,
                        sla_id=202,
                        track_id=202,
                        default_admin_distance=252,
                    ),
                ],
            ),
            Router(
                hostname="DANANG-LOG-RTR01",
                site_id=3,
                index=1,
                lan_interfaces=["Gi0/2"],
                wans=[
                    WanLink(
                        iface="Gi0/0",
                        ip=IPv4Interface("203.0.113.10/30"),
                        isp_ip=IPv4Address("203.0.113.9"),
                        isp_asn=isp_a,
                        local_pref=200,
                        sla_id=301,
                        track_id=301,
                        default_admin_distance=250,
                    ),
                    WanLink(
                        iface="Gi0/1",
                        ip=IPv4Interface("198.51.100.10/30"),
                        isp_ip=IPv4Address("198.51.100.9"),
                        isp_asn=isp_b,
                        local_pref=100,
                        sla_id=302,
                        track_id=302,
                        default_admin_distance=252,
                    ),
                ],
            ),
        ],
        tunnels=[
            TunnelLink(
                name="T1",
                net_v4=IPv4Network("10.0.1.0/30"),
                net_v6=IPv6Network("2001:db8:0:1::/127"),
                a=TunnelEnd(router="HCMC-EDGE-RTR01", src_iface="Gi0/0"),
                b=TunnelEnd(router="HANOI-RND-RTR01", src_iface="Gi0/0"),
                local_pref=200,
            ),
            TunnelLink(
                name="T2",
                net_v4=IPv4Network("10.0.1.4/30"),
                net_v6=IPv6Network("2001:db8:0:1::2/127"),
                a=TunnelEnd(router="HCMC-EDGE-RTR01", src_iface="Gi0/0"),
                b=TunnelEnd(router="DANANG-LOG-RTR01", src_iface="Gi0/0"),
                local_pref=200,
            ),
            TunnelLink(
                name="T3",
                net_v4=IPv4Network("10.0.1.8/30"),
                net_v6=IPv6Network("2001:db8:0:1::4/127"),
                a=TunnelEnd(router="HCMC-EDGE-RTR02", src_iface="Gi0/0"),
                b=TunnelEnd(router="HANOI-RND-RTR01", src_iface="Gi0/1"),
                local_pref=100,
            ),
            TunnelLink(
                name="T4",
                net_v4=IPv4Network("10.0.1.12/30"),
                net_v6=IPv6Network("2001:db8:0:1::6/127"),
                a=TunnelEnd(router="HCMC-EDGE-RTR02", src_iface="Gi0/0"),
                b=TunnelEnd(router="DANANG-LOG-RTR01", src_iface="Gi0/1"),
                local_pref=100,
            ),
            TunnelLink(
                name="T5",
                net_v4=IPv4Network("10.0.1.16/30"),
                net_v6=IPv6Network("2001:db8:0:1::8/127"),
                a=TunnelEnd(router="HANOI-RND-RTR01", src_iface="Gi0/0"),
                b=TunnelEnd(router="DANANG-LOG-RTR01", src_iface="Gi0/0"),
                # T5 chỉ mang prefix Hà Nội <-> Đà Nẵng (peer_site_only), nên đặt LP cao hơn T1/T2 (200)
                # để traffic giữa 2 chi nhánh đi thẳng qua T5; prefix HCMC không bao giờ đi qua T5 nên không loop.
                local_pref=250,
                enabled=include_t5,
                peer_site_only=True,
            ),
        ],
    )


def find_repo_root(explicit: Optional[Path]) -> Path:
    """Tìm thư mục gốc repo chứa `Configurations/`."""
    if explicit is not None:
        root = explicit.resolve()
        if not (root / "Configurations").is_dir():
            raise FileNotFoundError(f"{root} không chứa thư mục Configurations/")
        return root
    for start in (Path(__file__).resolve().parent, Path.cwd().resolve()):
        for d in (start, *start.parents):
            if (d / "Configurations").is_dir():
                return d
    raise FileNotFoundError("Không tìm thấy Configurations/; dùng --repo-root để chỉ định")


def get_psk_display(env_name: str, allow_real_secret: bool) -> str:
    """Lấy chuỗi hiển thị PSK: mặc định trả về placeholder để an toàn với CI/secret_scan."""
    if not allow_real_secret:
        return PSK_PLACEHOLDER
    psk = os.environ.get(env_name)
    if not psk:
        if not sys.stdin.isatty():
            raise ValueError(f"Thiếu biến môi trường {env_name}")
        psk = getpass.getpass("Nhập IPsec PSK: ")
    if not PSK_PATTERN.fullmatch(psk) or "?" in psk:
        raise ValueError("PSK phải >= 12 ký tự in được, không khoảng trắng hoặc '?'")
    return psk


def get_optional_md5(env_name: str) -> Optional[str]:
    """Đọc BGP MD5 key từ biến môi trường nếu có (không hard-code vào repo)."""
    val = os.environ.get(env_name)
    if val:
        if " " in val or "?" in val:
            raise ValueError(f"{env_name} không được chứa khoảng trắng hoặc '?'")
        return val
    return None


def write_atomic(path: Path, text: str) -> None:
    """Ghi file nguyên tử."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp_name, path)
    except OSError:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def main(argv: Optional[list[str]] = None) -> int:
    """Điểm vào CLI."""
    parser = argparse.ArgumentParser(description="Sinh cấu hình routing/WAN/NAT cho TV2")
    parser.add_argument("--repo-root", type=Path, default=None, help="Gốc repo (chứa Configurations/)")
    parser.add_argument("--psk-env", default=PSK_ENV_DEFAULT, help="Tên biến môi trường chứa IPsec PSK")
    parser.add_argument("--md5-env", default=BGP_MD5_ENV_DEFAULT, help="Tên biến môi trường chứa BGP MD5 key")
    parser.add_argument("--no-t5", action="store_true", help="Tắt tunnel trực tiếp T5 Hà Nội <-> Đà Nẵng")
    parser.add_argument(
        "--embed-secret",
        action="store_true",
        help="Chỉ dùng khi nạp lab cục bộ; KHÔNG commit kết quả ra repo",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        root = find_repo_root(args.repo_root)
        psk_display = get_psk_display(args.psk_env, allow_real_secret=args.embed_secret)
        bgp_md5_key = get_optional_md5(args.md5_env)
        topo = build_topology(include_t5=not args.no_t5)
        rendered = {
            r.hostname: render_router(topo, r, psk_display, bgp_md5_key) for r in topo.routers
        }
    except (FileNotFoundError, ValueError, ValidationError) as exc:
        LOG.error("%s", exc)
        return 2

    out_dir = root / OUTPUT_SUBDIR
    try:
        for hostname, text in rendered.items():
            write_atomic(out_dir / f"{hostname}.cfg", text)
            LOG.info("Đã ghi %s", out_dir / f"{hostname}.cfg")
    except OSError as exc:
        LOG.error("Ghi file thất bại: %s", exc)
        return 1
    if args.embed_secret:
        LOG.warning("Đang nhúng secret thật: KHÔNG commit các file .cfg này lên Git.")
    return 0


if __name__ == "__main__":
    sys.exit(main())