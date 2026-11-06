#!/usr/bin/env python3
"""Bộ sinh cấu hình Routing/WAN/NAT cho Thành viên 2 (TVI - BTL2).

Phạm vi (Step 5-7 của đề): OSPFv2/OSPFv3 underlay, eBGP/iBGP dual-stack,
GRE over IPsec giữa các site, NAT overload và failover (local-pref + OSPF metric).

Cách dùng:
    export TVI_IPSEC_PSK='<pre-shared-key>'
    python tv2_routing_generator.py [--repo-root PATH] [--psk-env TÊN_BIẾN]

Đầu ra: ``<repo>/Configurations/Member2_Overlays/<HOSTNAME>.cfg`` (cùng kiểu với
``Member3_Overlays``). Topology được khai báo MỘT lần trong ``build_topology()``;
hai đầu của mỗi tunnel được suy ra từ cùng một bản ghi nên không thể lệch IP.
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

# --- Hằng số thiết kế (đổi một chỗ, áp dụng cho cả 4 router) ---
OUTPUT_SUBDIR = Path("Configurations") / "Member2_Overlays"
PSK_ENV_DEFAULT = "TVI_IPSEC_PSK"
OSPF_HELLO_S = 1
OSPF_DEAD_S = 3
OSPF_REF_BW_MBPS = 100000
# Timer BGP ngắn để failover WAN nhanh trong demo; hold-time 9s thay vì 30s.
BGP_KEEPALIVE_S = 3
BGP_HOLD_S = 9
# GRE + ESP tốn ~80 byte overhead -> MTU 1400 để không phân mảnh.
TUNNEL_IP_MTU = 1400
TUNNEL_TCP_MSS_V4 = 1360
TUNNEL_TCP_MSS_V6 = 1340
DEFAULT_REDIST_METRIC = 10
PSK_PATTERN = re.compile(r"^[!-~]{12,}$")  # in được, không khoảng trắng, >= 12 ký tự


class _Frozen(BaseModel):
    """Base model bất biến, cấm field lạ để bắt lỗi gõ sai tên trường."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class Site(_Frozen):
    """Một site của TVI.

    Attributes:
        id: Số thứ tự site, dùng để suy ra 10.<id>.0.0/16 và 2001:db8:<id>::/48.
        name: Tên hiển thị.
        asn: AS riêng của site.
    """

    id: int = Field(ge=1, le=9)
    name: str
    asn: int = Field(ge=64512, le=65534)

    @property
    def v4_aggregate(self) -> IPv4Network:
        """Aggregate IPv4 /16 của site."""
        return IPv4Network(f"10.{self.id}.0.0/16")

    @property
    def v6_aggregate(self) -> IPv6Network:
        """Aggregate IPv6 /48 của site."""
        return IPv6Network(f"2001:db8:{self.id}::/48")


class WanLink(_Frozen):
    """Link từ router tới ISP.

    Attributes:
        iface: Interface phía ISP trên router.
        ip: IP/prefix của router (bắt buộc /30).
        isp_ip: IP đầu ISP, cũng là next-hop cho route tới đầu tunnel.
        isp_asn: AS của ISP.
        local_pref: Local-pref áp cho default route nhận từ ISP này.
    """

    iface: str = Field(pattern=r"^Gi\d+/\d+$")
    ip: IPv4Interface
    isp_ip: IPv4Address
    isp_asn: int
    local_pref: int = Field(ge=1, le=1000)

    @field_validator("ip")
    @classmethod
    def _must_be_p2p(cls, v: IPv4Interface) -> IPv4Interface:
        # /30 để ISP_IP và router_IP chắc chắn cùng subnet điểm-điểm.
        if v.network.prefixlen != 30:
            raise ValueError(f"WAN {v} phải là /30")
        return v

    @model_validator(mode="after")
    def _same_subnet(self) -> "WanLink":
        if self.isp_ip not in self.ip.network or self.isp_ip == self.ip.ip:
            raise ValueError(f"isp_ip {self.isp_ip} không hợp lệ trong {self.ip.network}")
        return self


class Router(_Frozen):
    """Router biên.

    Attributes:
        hostname: Hostname (khớp tên file đầu ra).
        site_id: Site chứa router.
        index: Số thứ tự trong site, suy ra Router-ID 10.<site>.255.<index>.
        lan_interfaces: Interface hướng LAN chạy OSPF (non-passive).
        wans: Danh sách link ra ISP.
        ospf_default_metric: Metric default-route (HCMC: 10 chính, 20 dự phòng).
        ibgp_peer: Hostname router iBGP cùng site, nếu có.
    """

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
                raise ValueError(f"tên interface không hợp lệ: {name}")
        return v

    @property
    def router_id(self) -> IPv4Address:
        """Router-ID, đồng thời là địa chỉ Loopback0 IPv4."""
        return IPv4Address(f"10.{self.site_id}.255.{self.index}")

    @property
    def loopback_v6(self) -> IPv6Interface:
        """Loopback0 IPv6 /128, dùng cho iBGP IPv6. PHẢI khớp IP_Schema.xlsx."""
        return IPv6Interface(f"2001:db8:{self.site_id}:ffff::{self.index}/128")


class TunnelEnd(_Frozen):
    """Một đầu của tunnel: router và interface WAN dùng làm tunnel source."""

    router: str
    src_iface: str


class TunnelLink(_Frozen):
    """Tunnel GRE/IPsec dual-stack giữa hai router.

    Đầu ``a`` nhận host .1 / ::0, đầu ``b`` nhận host .2 / ::1.

    Attributes:
        net_v4: Subnet /30 của tunnel.
        net_v6: Subnet /127 của tunnel (RFC 6164).
        a: Đầu thứ nhất (HQ).
        b: Đầu thứ hai (branch).
        local_pref: Local-pref cho route nhận qua tunnel này (cả hai đầu dùng chung).
    """

    net_v4: IPv4Network
    net_v6: IPv6Network
    a: TunnelEnd
    b: TunnelEnd
    local_pref: int = Field(ge=1, le=1000)

    @model_validator(mode="after")
    def _prefix_len(self) -> "TunnelLink":
        if self.net_v4.prefixlen != 30 or self.net_v6.prefixlen != 127:
            raise ValueError("tunnel phải là IPv4 /30 và IPv6 /127")
        return self


class ResolvedTunnel(_Frozen):
    """Tunnel nhìn từ phía một router (đã suy ra IP hai đầu)."""

    tunnel_id: int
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


class Topology(_Frozen):
    """Toàn bộ topology TV2, tự kiểm tra tính nhất quán khi khởi tạo."""

    sites: list[Site]
    routers: list[Router]
    tunnels: list[TunnelLink]

    @model_validator(mode="after")
    def _consistency(self) -> "Topology":
        site_ids = {s.id for s in self.sites}
        if len(site_ids) != len(self.sites):
            raise ValueError("site id trùng")
        names = [r.hostname for r in self.routers]
        if len(set(names)) != len(names):
            raise ValueError("hostname trùng")
        slots = [(r.site_id, r.index) for r in self.routers]
        if len(set(slots)) != len(slots):
            raise ValueError("trùng (site_id, index) -> trùng Router-ID/Loopback")
        wan_ips = [w.ip.ip for r in self.routers for w in r.wans]
        if len(set(wan_ips)) != len(wan_ips):
            raise ValueError("IP WAN trùng giữa các router")
        by_name = {r.hostname: r for r in self.routers}
        for r in self.routers:
            if r.site_id not in site_ids:
                raise ValueError(f"{r.hostname}: site_id {r.site_id} không tồn tại")
            if r.ibgp_peer is not None:
                peer = by_name.get(r.ibgp_peer)
                # iBGP phải hai chiều và cùng site, nếu không session không lên.
                if peer is None or peer.site_id != r.site_id or peer.ibgp_peer != r.hostname:
                    raise ValueError(f"{r.hostname}: ibgp_peer không đối xứng/cùng site")
        nets4 = [t.net_v4 for t in self.tunnels]
        nets6 = [t.net_v6 for t in self.tunnels]
        for i, a4 in enumerate(nets4):
            for b4 in nets4[i + 1 :]:
                if a4.overlaps(b4):
                    raise ValueError(f"tunnel subnet IPv4 chồng lấn: {a4} / {b4}")
        for j, a6 in enumerate(nets6):
            for b6 in nets6[j + 1 :]:
                if a6.overlaps(b6):
                    raise ValueError(f"tunnel subnet IPv6 chồng lấn: {a6} / {b6}")
        seen_dst: set[tuple[str, IPv4Address]] = set()
        for t in self.tunnels:
            ra, rb = by_name.get(t.a.router), by_name.get(t.b.router)
            if ra is None or rb is None:
                raise ValueError(f"tunnel {t.net_v4}: router không tồn tại")
            if ra.site_id == rb.site_id:
                raise ValueError(f"tunnel {t.net_v4}: hai đầu cùng site")
            wa = _wan_of(ra, t.a.src_iface)
            wb = _wan_of(rb, t.b.src_iface)
            # Hai đầu phải đi qua cùng ISP, vì ISP-A và ISP-B không thông nhau trong lab.
            if wa.isp_asn != wb.isp_asn:
                raise ValueError(f"tunnel {t.net_v4}: hai đầu khác ISP")
            for end, dst in ((t.a, wb.ip.ip), (t.b, wa.ip.ip)):
                key = (end.router, dst)
                if key in seen_dst:
                    raise ValueError(f"{end.router}: trùng tunnel destination {dst}")
                seen_dst.add(key)
        return self

    def site(self, site_id: int) -> Site:
        """Trả về Site theo id."""
        return next(s for s in self.sites if s.id == site_id)

    def router(self, hostname: str) -> Router:
        """Trả về Router theo hostname."""
        return next(r for r in self.routers if r.hostname == hostname)


def _wan_of(router: Router, iface: str) -> WanLink:
    """Tìm WanLink của router theo interface.

    Raises:
        ValueError: Nếu router không có WAN trên interface đó.
    """
    for w in router.wans:
        if w.iface == iface:
            return w
    raise ValueError(f"{router.hostname}: không có WAN trên {iface}")


def resolve_tunnels(topo: Topology, router: Router) -> list[ResolvedTunnel]:
    """Suy ra danh sách tunnel của một router, đánh số Tunnel1..N theo thứ tự khai báo.

    Args:
        topo: Topology đã validate.
        router: Router cần render.

    Returns:
        Danh sách tunnel với IP hai đầu và destination đã resolve.
    """
    out: list[ResolvedTunnel] = []
    for t in topo.tunnels:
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
            )
        )
    return out


def render_base(router: Router) -> list[str]:
    """Sinh phần BASE: Loopback0 và interface WAN (phạm vi TV2)."""
    cfg = [
        "!",
        "! --- [BASE] Loopback0 + WAN (TV2) ---",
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
            " no shutdown",
        ]
    return cfg


def render_policy(topo: Topology, router: Router, tunnels: list[ResolvedTunnel]) -> list[str]:
    """Sinh prefix-list và route-map; chỉ tạo route-map thực sự được dùng."""
    own = topo.site(router.site_id)
    remote = [s for s in topo.sites if s.id != own.id]
    cfg = ["!", "! --- [POLICY] Prefix-list & Route-map ---"]
    cfg.append("ip prefix-list DEFAULT_ONLY seq 5 permit 0.0.0.0/0")
    for i, s in enumerate(topo.sites, start=1):
        # Khớp CHÍNH XÁC aggregate từng site, không dùng 10.0.0.0/8 le 16 quá rộng.
        cfg.append(f"ip prefix-list TVI_AGGREGATES seq {i * 5} permit {s.v4_aggregate}")
    for i, s in enumerate(topo.sites, start=1):
        cfg.append(f"ipv6 prefix-list TVI_AGGREGATES_V6 seq {i * 5} permit {s.v6_aggregate}")
    for i, s in enumerate(remote, start=1):
        cfg.append(f"ipv6 prefix-list V6_REMOTE_SITES seq {i * 5} permit {s.v6_aggregate}")

    # Không quảng bá bất kỳ prefix nào cho ISP (10/8 là private, đã NAT khi ra Internet).
    cfg.append("route-map RM_ISP_OUT deny 10")
    for pref in sorted({w.local_pref for w in router.wans}, reverse=True):
        cfg += [
            f"route-map RM_ISP_IN_{pref} permit 10",
            " match ip address prefix-list DEFAULT_ONLY",
            f" set local-preference {pref}",
        ]
    for pref in sorted({t.local_pref for t in tunnels}, reverse=True):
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


def render_ipsec_tunnels(tunnels: list[ResolvedTunnel], psk: str) -> list[str]:
    """Sinh IPsec profile và các Tunnel GRE dual-stack."""
    cfg = [
        "!",
        "! --- [STEP 6] IPSEC + GRE TUNNEL ---",
        "crypto isakmp policy 10",
        " encr aes 256",
        " hash sha",
        " authentication pre-share",
        " group 14",
    ]
    for t in tunnels:
        cfg.append(f"crypto isakmp key {psk} address {t.dst_ip}")
    cfg += [
        "crypto ipsec transform-set TS_AES256 esp-aes 256 esp-sha-hmac",
        # GRE over IPsec: endpoint IPsec trùng endpoint GRE nên dùng transport, tiết kiệm 20 byte.
        " mode transport",
        "crypto ipsec profile IPSEC_PROF",
        " set transform-set TS_AES256",
    ]
    for t in tunnels:
        cfg += [
            f"interface Tunnel{t.tunnel_id}",
            f" description GRE/IPsec to {t.peer_hostname}",
            f" ip address {t.local_v4} 255.255.255.252",
            f" ipv6 address {t.local_v6}/{t.v6_prefixlen}",
            f" tunnel source {t.src_iface}",
            f" tunnel destination {t.dst_ip}",
            " tunnel protection ipsec profile IPSEC_PROF",
            f" ip mtu {TUNNEL_IP_MTU}",
            f" ip tcp adjust-mss {TUNNEL_TCP_MSS_V4}",
            f" ipv6 mtu {TUNNEL_IP_MTU}",
            f" ipv6 tcp adjust-mss {TUNNEL_TCP_MSS_V6}",
            # Next-hop tường minh: tránh phụ thuộc proxy-ARP của ISP và recursive routing qua tunnel.
            f"ip route {t.dst_ip} 255.255.255.255 {t.src_iface} {t.isp_gateway}",
        ]
    return cfg


def render_ospf(topo: Topology, router: Router) -> list[str]:
    """Sinh OSPFv2/OSPFv3 và redistribute BGP->OSPFv3 cho IPv6 liên site."""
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
        "! --- [STEP 5] OSPFv2 & OSPFv3 (UNDERLAY) ---",
        "router ospf 1",
        f" router-id {router.router_id}",
        f" auto-cost reference-bandwidth {OSPF_REF_BW_MBPS}",
        " passive-interface default",
        *no_passive,
        f" network {site.v4_aggregate.network_address} {site.v4_aggregate.hostmask} area 0",
        default_line,
        "!",
        "ipv6 router ospf 1",
        f" router-id {router.router_id}",
        " passive-interface default",
        *no_passive,
        # Không có IPv6 default từ ISP trong lab, nên nạp route /48 của site khác từ BGP vào OSPFv3
        # (chỉ eBGP; điều kiện hóa theo BGP nên tự rút khi tunnel chết, metric 10/20 giữ thứ tự HCMC).
        f" redistribute bgp {site.asn} metric {v6_metric} metric-type 2 route-map RM_BGP_V6_TO_OSPF",
        "!",
        # Loopback để passive (mặc định) nhưng vẫn được quảng bá qua gắn area.
        "interface Loopback0",
        " ipv6 ospf 1 area 0",
    ]
    for iface in router.lan_interfaces:
        cfg += [
            f"interface {iface}",
            " ip ospf network point-to-point",
            f" ip ospf hello-interval {OSPF_HELLO_S}",
            f" ip ospf dead-interval {OSPF_DEAD_S}",
            " ipv6 ospf 1 area 0",
            " ipv6 ospf network point-to-point",
            f" ipv6 ospf hello-interval {OSPF_HELLO_S}",
            f" ipv6 ospf dead-interval {OSPF_DEAD_S}",
        ]
    return cfg


def render_bgp(
    topo: Topology, router: Router, tunnels: list[ResolvedTunnel]
) -> list[str]:
    """Sinh BGP dual-stack: eBGP ISP (IPv4), eBGP tunnel (IPv4+IPv6), iBGP qua Loopback0."""
    site = topo.site(router.site_id)
    cfg = [
        "!",
        "! --- [STEP 6] BGP (OVERLAY) ---",
        f"router bgp {site.asn}",
        f" bgp router-id {router.router_id}",
        " bgp log-neighbor-changes",
        # Tắt auto-activate IPv4 để mỗi neighbor chỉ vào đúng address-family đã khai báo.
        " no bgp default ipv4-unicast",
        f" timers bgp {BGP_KEEPALIVE_S} {BGP_HOLD_S}",
    ]
    for w in router.wans:
        cfg += [
            f" neighbor {w.isp_ip} remote-as {w.isp_asn}",
            f" neighbor {w.isp_ip} description ISP AS{w.isp_asn}",
        ]
    for t in tunnels:
        cfg += [
            f" neighbor {t.peer_v4} remote-as {t.peer_asn}",
            f" neighbor {t.peer_v4} description {t.peer_hostname} Tunnel{t.tunnel_id} v4",
            f" neighbor {t.peer_v6} remote-as {t.peer_asn}",
            f" neighbor {t.peer_v6} description {t.peer_hostname} Tunnel{t.tunnel_id} v6",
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
    cfg += [
        " !",
        " address-family ipv4",
        f"  network {site.v4_aggregate.network_address} mask {site.v4_aggregate.netmask}",
    ]
    for w in router.wans:
        cfg += [
            f"  neighbor {w.isp_ip} activate",
            f"  neighbor {w.isp_ip} route-map RM_ISP_IN_{w.local_pref} in",
            f"  neighbor {w.isp_ip} route-map RM_ISP_OUT out",
        ]
    for t in tunnels:
        cfg += [
            f"  neighbor {t.peer_v4} activate",
            f"  neighbor {t.peer_v4} route-map RM_TUNNEL_IN_{t.local_pref} in",
        ]
    if ibgp_v4 is not None:
        # next-hop-self: router kia không với tới next-hop là IP đầu tunnel của router này.
        cfg += [f"  neighbor {ibgp_v4} activate", f"  neighbor {ibgp_v4} next-hop-self"]
    cfg += [" exit-address-family", " !", " address-family ipv6", f"  network {site.v6_aggregate}"]
    for t in tunnels:
        cfg += [
            f"  neighbor {t.peer_v6} activate",
            f"  neighbor {t.peer_v6} route-map RM_TUNNEL6_IN_{t.local_pref} in",
        ]
    if ibgp_v6 is not None:
        cfg += [f"  neighbor {ibgp_v6} activate", f"  neighbor {ibgp_v6} next-hop-self"]
    cfg += [
        " exit-address-family",
        "!",
        # Null0 để lệnh network có route khớp trong RIB mà vẫn quảng bá được aggregate.
        f"ip route {site.v4_aggregate.network_address} {site.v4_aggregate.netmask} Null0",
        f"ipv6 route {site.v6_aggregate} Null0",
    ]
    return cfg


def render_nat(topo: Topology, router: Router) -> list[str]:
    """Sinh NAT overload theo route-map cho từng WAN."""
    site = topo.site(router.site_id)
    cfg = ["!", "! --- [STEP 7] NAT OVERLOAD ---", "ip access-list extended ACL-NAT"]
    for s in topo.sites:
        # Loại traffic nội bộ giữa các site khỏi NAT (kể cả nội site).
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


def render_router(topo: Topology, router: Router, psk: str) -> str:
    """Ghép toàn bộ cấu hình của một router.

    Args:
        topo: Topology đã validate.
        router: Router cần sinh cấu hình.
        psk: Pre-shared key IPsec.

    Returns:
        Nội dung file .cfg (kết thúc bằng newline).

    Raises:
        ValueError: Nếu output còn placeholder chưa thay (``None``/``{``).
    """
    tunnels = resolve_tunnels(topo, router)
    lines = [
        f"! {router.hostname} - Member 2 (OSPF/BGP/IPsec/NAT) - SINH TỰ ĐỘNG, KHÔNG SỬA TAY",
        *render_base(router),
        *render_policy(topo, router, tunnels),
        *render_ipsec_tunnels(tunnels, psk),
        *render_ospf(topo, router),
        *render_bgp(topo, router, tunnels),
        *render_nat(topo, router),
        "!",
    ]
    text = "\n".join(lines) + "\n"
    # Bắt sớm lỗi f-string/Optional rò vào config, vì dán vào IOS mới phát hiện thì rất tốn thời gian.
    if "None" in text or "{" in text or "}" in text:
        raise ValueError(f"{router.hostname}: output chứa placeholder chưa thay")
    return text


def build_topology() -> Topology:
    """Khai báo topology TVI (nguồn sự thật duy nhất cho 4 router).

    Returns:
        Topology đã qua kiểm tra nhất quán.
    """
    isp_a, isp_b = 64500, 64501
    return Topology(
        sites=[
            Site(id=1, name="HCMC", asn=65001),
            Site(id=2, name="HANOI", asn=65002),
            Site(id=3, name="DANANG", asn=65003),
        ],
        routers=[
            Router(
                hostname="HCMC-EDGE-RTR01", site_id=1, index=1,
                lan_interfaces=["Gi0/1", "Gi0/2", "Gi0/3"],
                wans=[WanLink(iface="Gi0/0", ip=IPv4Interface("203.0.113.2/30"),
                              isp_ip=IPv4Address("203.0.113.1"), isp_asn=isp_a, local_pref=200)],
                ospf_default_metric=10, ibgp_peer="HCMC-EDGE-RTR02",
            ),
            Router(
                hostname="HCMC-EDGE-RTR02", site_id=1, index=2,
                lan_interfaces=["Gi0/1", "Gi0/2", "Gi0/3"],
                wans=[WanLink(iface="Gi0/0", ip=IPv4Interface("198.51.100.2/30"),
                              isp_ip=IPv4Address("198.51.100.1"), isp_asn=isp_b, local_pref=100)],
                ospf_default_metric=20, ibgp_peer="HCMC-EDGE-RTR01",
            ),
            Router(
                hostname="HANOI-RND-RTR01", site_id=2, index=1,
                lan_interfaces=["Gi0/2", "Gi0/3"],
                wans=[
                    WanLink(iface="Gi0/0", ip=IPv4Interface("203.0.113.6/30"),
                            isp_ip=IPv4Address("203.0.113.5"), isp_asn=isp_a, local_pref=200),
                    WanLink(iface="Gi0/1", ip=IPv4Interface("198.51.100.6/30"),
                            isp_ip=IPv4Address("198.51.100.5"), isp_asn=isp_b, local_pref=100),
                ],
            ),
            Router(
                hostname="DANANG-LOG-RTR01", site_id=3, index=1,
                lan_interfaces=["Gi0/2"],
                wans=[
                    WanLink(iface="Gi0/0", ip=IPv4Interface("203.0.113.10/30"),
                            isp_ip=IPv4Address("203.0.113.9"), isp_asn=isp_a, local_pref=200),
                    WanLink(iface="Gi0/1", ip=IPv4Interface("198.51.100.10/30"),
                            isp_ip=IPv4Address("198.51.100.9"), isp_asn=isp_b, local_pref=100),
                ],
            ),
        ],
        # Thứ tự khai báo quyết định số Tunnel1/Tunnel2 trên từng router.
        # IPv6 tunnel dùng 2001:db8:fe::/48 riêng, KHÔNG trùng /48 của các site; đối chiếu IP_Schema.xlsx.
        tunnels=[
            TunnelLink(net_v4=IPv4Network("10.0.1.0/30"), net_v6=IPv6Network("2001:db8:fe:1::/127"),
                       a=TunnelEnd(router="HCMC-EDGE-RTR01", src_iface="Gi0/0"),
                       b=TunnelEnd(router="HANOI-RND-RTR01", src_iface="Gi0/0"), local_pref=200),
            TunnelLink(net_v4=IPv4Network("10.0.1.4/30"), net_v6=IPv6Network("2001:db8:fe:2::/127"),
                       a=TunnelEnd(router="HCMC-EDGE-RTR01", src_iface="Gi0/0"),
                       b=TunnelEnd(router="DANANG-LOG-RTR01", src_iface="Gi0/0"), local_pref=200),
            TunnelLink(net_v4=IPv4Network("10.0.1.8/30"), net_v6=IPv6Network("2001:db8:fe:3::/127"),
                       a=TunnelEnd(router="HCMC-EDGE-RTR02", src_iface="Gi0/0"),
                       b=TunnelEnd(router="HANOI-RND-RTR01", src_iface="Gi0/1"), local_pref=100),
            TunnelLink(net_v4=IPv4Network("10.0.1.12/30"), net_v6=IPv6Network("2001:db8:fe:4::/127"),
                       a=TunnelEnd(router="HCMC-EDGE-RTR02", src_iface="Gi0/0"),
                       b=TunnelEnd(router="DANANG-LOG-RTR01", src_iface="Gi0/1"), local_pref=100),
        ],
    )


def find_repo_root(explicit: Optional[Path]) -> Path:
    """Tìm thư mục gốc repo (thư mục chứa ``Configurations/``).

    Args:
        explicit: Đường dẫn do người dùng chỉ định, nếu có.

    Returns:
        Thư mục gốc repo.

    Raises:
        FileNotFoundError: Nếu không tìm thấy thư mục ``Configurations``.
    """
    if explicit is not None:
        root = explicit.resolve()
        if not (root / "Configurations").is_dir():
            raise FileNotFoundError(f"{root} không chứa thư mục Configurations/")
        return root
    # Đi ngược từ vị trí script rồi từ cwd, để chạy được từ bất kỳ thư mục con nào của repo.
    for start in (Path(__file__).resolve().parent, Path.cwd().resolve()):
        for d in (start, *start.parents):
            if (d / "Configurations").is_dir():
                return d
    raise FileNotFoundError("Không tìm thấy Configurations/; dùng --repo-root để chỉ định")


def get_psk(env_name: str) -> str:
    """Lấy PSK từ biến môi trường, hoặc hỏi bằng getpass nếu chạy tương tác.

    Args:
        env_name: Tên biến môi trường chứa PSK.

    Returns:
        PSK đã kiểm tra định dạng.

    Raises:
        ValueError: Nếu không có PSK hoặc PSK không đạt yêu cầu.
    """
    psk = os.environ.get(env_name)
    if not psk:
        if not sys.stdin.isatty():
            raise ValueError(f"Thiếu biến môi trường {env_name} (không có TTY để hỏi)")
        psk = getpass.getpass("Nhập IPsec PSK: ")
    if not PSK_PATTERN.fullmatch(psk) or "?" in psk:
        # '?' bị IOS CLI hiểu là help khi gõ tay; khoảng trắng làm vỡ lệnh isakmp key.
        raise ValueError("PSK phải >= 12 ký tự in được, không chứa khoảng trắng hoặc '?'")
    return psk


def write_atomic(path: Path, text: str) -> None:
    """Ghi file nguyên tử (temp + replace) để không để lại file cfg dở dang.

    Args:
        path: Đường dẫn đích.
        text: Nội dung.

    Raises:
        OSError: Nếu ghi thất bại.
    """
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
    """Điểm vào CLI.

    Args:
        argv: Tham số dòng lệnh (mặc định lấy từ sys.argv).

    Returns:
        Exit code: 0 thành công, 1 lỗi I/O, 2 lỗi cấu hình/đầu vào.
    """
    parser = argparse.ArgumentParser(description="Sinh cấu hình routing/WAN/NAT cho TV2")
    parser.add_argument("--repo-root", type=Path, default=None, help="Gốc repo (chứa Configurations/)")
    parser.add_argument("--psk-env", default=PSK_ENV_DEFAULT, help="Tên biến môi trường chứa PSK")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        root = find_repo_root(args.repo_root)
        psk = get_psk(args.psk_env)
        topo = build_topology()
        rendered = {r.hostname: render_router(topo, r, psk) for r in topo.routers}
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
    LOG.warning("File cfg chứa PSK dạng plaintext: dùng PSK riêng cho lab, đừng dùng lại ở nơi khác.")
    return 0


if __name__ == "__main__":
    sys.exit(main())