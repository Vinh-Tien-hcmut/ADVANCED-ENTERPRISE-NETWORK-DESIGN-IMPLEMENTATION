#!/usr/bin/env python3
"""Render Member 3 configuration overlays from the reviewed TVI security model."""
from __future__ import annotations

import argparse
import ipaddress
from pathlib import Path

from auto_provision import BASE_DIR, Device, load_inventory, read_mapping

OUTPUT_DIR = BASE_DIR.parent / "Configurations" / "Member3_Overlays"
MODEL_PATH = BASE_DIR / "security_model.yaml"


def ipv4_match(cidr: str) -> str:
    """Convert a strict IPv4 prefix to IOS network and wildcard notation."""
    network = ipaddress.IPv4Network(cidr)
    return f"{network.network_address} {network.hostmask}"


def service_v6(address: str) -> str:
    """Map a central server's decimal host suffix into the documented IPv6 prefix."""
    return f"2001:db8:1:90::{address.rsplit('.', 1)[1]}"


def management(model: dict) -> list[str]:
    """Build SSH-only management with explicit IPv4 and IPv6 administrator allowlists."""
    return ["ip domain name tvi.lab", "ip ssh version 2", "ip ssh time-out 30", "ip ssh authentication-retries 2",
            "no ip http server", "no ip http secure-server", "no snmp-server", "no service pad",
            "service timestamps log datetime msec", "service timestamps debug datetime msec", "aaa new-model",
            "aaa authentication login default local", "ntp server 10.1.160.10", "logging host 10.1.160.10",
            "logging trap informational", "banner motd ^Unauthorized access to TVI Corporate Infrastructure is prohibited.^",
            "ip access-list standard ACL-MGMT-VTY", f" permit host {model['admin']}", " deny any log", "exit",
            "ipv6 access-list ACL-MGMT-VTY6", f" permit ipv6 host {model['admin_v6']} any", " deny ipv6 any any log", "exit",
            "line vty 0 4", " transport input ssh", " login authentication default", " access-class ACL-MGMT-VTY in",
            " ipv6 access-class ACL-MGMT-VTY6 in", " exec-timeout 5 0", "exit",
            "line vty 5 15", " transport input ssh", " login authentication default", " access-class ACL-MGMT-VTY in",
            " ipv6 access-class ACL-MGMT-VTY6 in", " exec-timeout 5 0", "exit",
            "line console 0", " exec-timeout 10 0", " logging synchronous", "exit"]


def client_acl(site: dict, vlan: int, model: dict, ipv6: bool = False) -> list[str]:
    """Build ordered source-validated client rules with explicit infrastructure exceptions."""
    source = f"2001:db8:{site['id']}:{vlan}::/64" if ipv6 else ipv4_match(site['subnets'][vlan])
    protocol = "ipv6" if ipv6 else "ip"
    svc = {key: service_v6(value) if ipv6 else value for key, value in model['services'].items()}
    admin = model['admin_v6'] if ipv6 else model['admin']
    rules = []
    if ipv6:
        # ND/RS stay link-local; no broad ICMPv6 exception that would bypass isolation.
        rules += ["permit icmp any any nd-ns", "permit icmp any any nd-na", "permit icmp any ff02::2 router-solicitation",
                  "permit udp fe80::/10 eq 546 ff02::1:2/128 eq 547",
                  "permit udp fe80::/10 eq 2029 ff02::66/128 eq 2029"]
    else:
        rules += ["permit udp host 0.0.0.0 eq bootpc host 255.255.255.255 eq bootps",
                  f"permit udp {source} eq bootpc any eq bootps",
                  f"permit udp {source} eq 1985 host 224.0.0.102 eq 1985"]
    if vlan == 99:
        rules += [f"permit {protocol} host {admin} any"]
    else:
        rules += [f"permit tcp {source} host {admin} established", f"permit icmp {source} host {admin} echo-reply"]
        for proto, port in (("udp", 53), ("tcp", 53), ("udp", 123)):
            rules.append(f"permit {proto} {source} host {svc['infrastructure']} eq {port}")
        if vlan in (10, 20, 30, 60):
            rules += [f"permit tcp {source} host {svc['application']} eq 443"]
            if vlan == 10:
                rules += [f"permit tcp {source} host {svc['finance']} eq 443"]
            # Same business VLAN across sites is allowed; other business VLANs remain isolated.
            for other in model['sites'].values():
                dest = f"2001:db8:{other['id']}:{vlan}::/64" if ipv6 else ipv4_match(other['subnets'][vlan])
                rules += [f"permit {protocol} {source} {dest}"]
        elif 40 <= vlan <= 47:
            rules += [f"permit tcp {source} host {svc['iot']} eq {port}" for port in (443, 8883)]
        elif vlan == 80:
            rules += [f"permit {proto} {source} host {svc['voice']} eq 5061" for proto in ("tcp", "udp")]
            rules += [f"permit udp {source} host {svc['voice']} range 16384 32767"]
        elif vlan == 70:
            rules += [f"permit udp {source} host {svc['wireless']} range 5246 5247"]
        if vlan in (10, 20, 30, 60, 50):
            # Guest has no same-VLAN routed permit; local L2 traffic requires private VLANs.
            denied = ("2001:db8:1::/48", "2001:db8:2::/48", "2001:db8:3::/48", "fc00::/7", "fe80::/10", "ff00::/8") if ipv6 else ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
            rules += [f"deny {protocol} {source} {dest if ipv6 else ipv4_match(dest)} log" for dest in denied]
            rules += [f"permit {protocol} {source} any"]
    return rules + [f"deny {protocol} any any log"]


def server_acl(site: dict, model: dict, ipv6: bool = False) -> list[str]:
    """Allow explicit server replies and DHCP relay while denying new client access."""
    proto = "ipv6" if ipv6 else "ip"
    rules = []
    if ipv6:
        rules += ["permit icmp any any nd-ns", "permit icmp any any nd-na",
                  "permit udp fe80::/10 eq 2029 ff02::66/128 eq 2029"]
    else:
        rules += [f"permit udp {ipv4_match(site['subnets'][90])} eq 1985 host 224.0.0.102 eq 1985"]
    for key, address in model['services'].items():
        host = service_v6(address) if ipv6 else address
        if site['id'] != 1:
            continue  # Services are centralized; branch server VLANs default deny.
        if key == 'infrastructure':
            if not ipv6:
                rules += [f"permit {transport} host {host} host {model['upstream_dns']} eq 53" for transport in ('udp', 'tcp')]
            for other in model['sites'].values():
                dest = f"2001:db8:{other['id']}::/48" if ipv6 else ipv4_match(f"10.{other['id']}.0.0/16")
                rules += [f"permit udp host {host} eq {port} {dest} range 1024 65535" for port in (53, 123)]
                rules += [f"permit udp host {host} eq 123 {dest} eq 123"]
                rules += [f"permit tcp host {host} eq 53 {dest} established"]
                if not ipv6:
                    rules += [f"permit udp host {host} eq bootps {dest} eq bootps", f"permit udp host {host} eq bootps {dest} eq bootpc"]
        else:
            vlans = {'iot': list(range(40, 46)), 'voice': [80], 'finance': [10], 'wireless': [70], 'application': [10, 20, 30, 60]}[key]
            for other in model['sites'].values():
                for vlan in vlans:
                    if vlan not in other['subnets']:
                        continue
                    dest = f"2001:db8:{other['id']}:{vlan}::/64" if ipv6 else ipv4_match(other['subnets'][vlan])
                    if key in ('iot', 'finance', 'application'):
                        ports = (443, 8883) if key == 'iot' else (443,)
                        rules += [f"permit tcp host {host} eq {port} {dest} established" for port in ports]
                    elif key == 'voice':
                        rules += [f"permit tcp host {host} eq 5061 {dest} established", f"permit udp host {host} eq 5061 {dest}", f"permit udp host {host} range 16384 32767 {dest} range 16384 32767"]
                    else:
                        rules += [f"permit udp host {host} range 5246 5247 {dest} range 5246 5247"]
    # Admin-originated SSH/HTTPS/ICMP diagnostics need a return path from server VLANs.
    source = f"2001:db8:{site['id']}:90::/64" if ipv6 else ipv4_match(site['subnets'][90])
    admin = model['admin_v6'] if ipv6 else model['admin']
    rules += [f"permit tcp {source} host {admin} established", f"permit {'icmp' if ipv6 else 'icmp'} {source} host {admin} echo-reply"]
    return rules + [f"deny {proto} any any log"]


def segmentation(site: dict, model: dict) -> list[str]:
    """Attach IPv4 and IPv6 ingress policies to every user and server SVI."""
    lines = []
    for vlan in site['subnets']:
        for v6 in (False, True):
            name = f"M3-V{vlan}-{'6' if v6 else '4'}"
            lines += [f"{'ipv6 access-list' if v6 else 'ip access-list extended'} {name}"]
            rules = server_acl(site, model, v6) if vlan == 90 else client_acl(site, vlan, model, v6)
            lines += [f" {rule}" for rule in rules] + ["exit", f"interface Vlan{vlan}", f" {'ipv6 traffic-filter' if v6 else 'ip access-group'} {name} in", "exit"]
    return lines


def layer2(profile: dict, site: dict, hostname: str) -> list[str]:
    """Protect DHCP client VLANs and host ports while preserving static service ports."""
    vlans = ','.join(str(v) for v in site['subnets'] if v not in (90, 99))
    lines = ["ip dhcp snooping", f"ip dhcp snooping vlan {vlans}", "no ip dhcp snooping information option",
             f"ip arp inspection vlan {vlans}", "vlan 999", " name BLACKHOLE", "exit"]
    for port in profile['trusted']:
        lines += [f"interface {port}", " ip dhcp snooping trust", " ip arp inspection trust", "exit"]
    for port, vlan in profile['access'].items():
        lines += [f"interface {port}", " switchport mode access", f" switchport access vlan {vlan}", " switchport nonegotiate",
                  " spanning-tree portfast", " spanning-tree bpduguard enable", " switchport port-security",
                  " switchport port-security maximum 2", " switchport port-security mac-address sticky",
                  " switchport port-security violation restrict", " ip dhcp snooping limit rate 15"]
        if hostname == 'HCMC-ACC-SW01' and vlan == 90:
            lines += [" ip dhcp snooping trust"]  # The only authorized DHCP server-facing port.
        lines += ["exit"]
    for port in profile['unused']:
        lines += [f"interface {port}", " switchport mode access", " switchport access vlan 999", " shutdown", "exit"]
    return lines


def qos(profile: dict, model: dict) -> list[str]:
    """Mark authorized voice/video sources and shape WAN egress with bounded LLQ."""
    lines = []
    for kind, vlan, port_range in (('VOICE', 80, '16384 32767'), ('VIDEO', 20, '5004 5005')):
        lines += [f"ip access-list extended M3-MARK-{kind}"]
        for site in model['sites'].values():
            lines += [f" permit udp {ipv4_match(site['subnets'][vlan])} any range {port_range}"]
        lines += ["exit", f"ipv6 access-list M3-MARK6-{kind}"]
        for site in model['sites'].values():
            lines += [f" permit udp 2001:db8:{site['id']}:{vlan}::/64 any range {port_range}"]
        lines += ["exit", f"class-map match-any M3-MARK-{kind}", f" match access-group name M3-MARK-{kind}", f" match access-group name M3-MARK6-{kind}", "exit"]
    lines += ["policy-map M3-MARK-IN", " class M3-MARK-VOICE", "  set dscp ef", " exit", " class M3-MARK-VIDEO", "  set dscp af31", " exit",
              " class class-default", "  set dscp default", " exit", "exit"]
    for name, dscp in (('VOICE', 'ef'), ('VIDEO', 'af31'), ('SIGNAL', 'cs3'), ('CRITICAL', 'af21'), ('CONTROL', 'cs6'), ('BULK', 'cs1')):
        lines += [f"class-map match-any M3-{name}", f" match dscp {dscp}", "exit"]
    lines += ["policy-map M3-WAN-CHILD", " class M3-VOICE", "  priority percent 30", " exit", " class M3-VIDEO", "  bandwidth percent 20", " exit",
              " class M3-SIGNAL", "  bandwidth percent 5", " exit", " class M3-CRITICAL", "  bandwidth percent 20", " exit",
              " class M3-CONTROL", "  bandwidth percent 5", " exit", " class M3-BULK", "  bandwidth percent 5", " exit",
              " class class-default", "  fair-queue", " exit", "exit", "policy-map M3-WAN-SHAPE", " class class-default",
              f"  shape average {model['wan_shape_bps']}", "  service-policy M3-WAN-CHILD", " exit", "exit"]
    for port in profile['lan']:
        lines += [f"interface {port}", " service-policy input M3-MARK-IN", "exit"]
    for port in profile['wan']:
        lines += [f"interface {port}", " service-policy output M3-WAN-SHAPE", "exit"]
    for port in profile['tunnels']:
        lines += [f"interface {port}", " qos pre-classify", "exit"]
    return lines


def edge_security(profile: dict, model: dict) -> list[str]:
    """Build IPv4 stateful Internet access, peer control exceptions and route-aware PAT."""
    lines = ["ip access-list extended M3-NAT"]
    for site in model['sites'].values():
        source = ipv4_match(f"10.{site['id']}.0.0/16")
        for other in model['sites'].values():
            destination = ipv4_match('10.{}.0.0/16'.format(other['id']))
            lines += [f" deny ip {source} {destination}"]
        lines += [f" permit ip {source} any"]
    lines += ["exit", "zone security INSIDE", "exit", "zone security OUTSIDE", "exit", "ip access-list extended M3-WAN-SELF"]
    for wan in profile['wan'].values():
        local, peer = wan['local'], wan['peer']
        lines += [f" permit tcp host {peer} host {local} eq bgp", f" permit tcp host {peer} eq bgp host {local} established"]
        for vpn_peer in wan['vpn_peers']:
            for port in (500, 4500):
                lines += [f" permit udp host {vpn_peer} eq {port} host {local} eq {port}"]
            lines += [f" permit esp host {vpn_peer} host {local}"]
        lines += [f" permit icmp any host {local} unreachable", f" permit icmp any host {local} time-exceeded"]
    lines += ["exit", "class-map type inspect match-any M3-SELF-CONTROL", " match access-group name M3-WAN-SELF", "exit",
              "policy-map type inspect M3-OUTSIDE-SELF", " class type inspect M3-SELF-CONTROL", "  pass",
              " exit", " class class-default", "  drop log", " exit", "exit", "class-map type inspect match-any M3-INTERNET",
              " match protocol tcp", " match protocol udp", " match protocol icmp", "exit",
              "policy-map type inspect M3-INSIDE-OUTSIDE", " class type inspect M3-INTERNET", "  inspect",
              " exit", " class class-default", "  drop log", " exit", "exit", "zone-pair security M3-IN-OUT source INSIDE destination OUTSIDE",
              " service-policy type inspect M3-INSIDE-OUTSIDE", "exit",
              "zone-pair security M3-OUT-SELF source OUTSIDE destination self", " service-policy type inspect M3-OUTSIDE-SELF", "exit",
              # The lab does not implement a validated IPv6 Internet firewall/ISP route yet.
              "ipv6 access-list M3-WAN6-CLOSED", " deny ipv6 any any log", "exit"]
    for number, port in enumerate(profile['wan'], 1):
        lines += [f"route-map M3-PAT-{number} permit 10", " match ip address M3-NAT", f" match interface {port}", "exit",
                  f"ip nat inside source route-map M3-PAT-{number} interface {port} overload",
                  f"interface {port}", " ip nat outside", " zone-member security OUTSIDE",
                  " ipv6 traffic-filter M3-WAN6-CLOSED in", " ipv6 traffic-filter M3-WAN6-CLOSED out", "exit"]
    for port in profile['lan'] + profile['tunnels']:
        lines += [f"interface {port}", " ip nat inside", " zone-member security INSIDE", "exit"]
    return lines


def render_device(device: Device, model: dict) -> str:
    """Compose one reviewed overlay without replacing another member's routing baseline."""
    site = model['sites'][device.site]
    lines = [f"! Member 3 overlay: {device.hostname}", "! Apply AFTER Member 1/2 topology, routing and local SSH bootstrap.",
             "! Generated by Automation/render_security.py; NOT an exported or lab-verified startup-config.",
             "! First apply to a clean lab; ACL updates require controlled replacement, not blind append."]
    lines += management(model)
    if device.hostname in model['switches']:
        lines += layer2(model['switches'][device.hostname], site, device.hostname)
        if device.role != 'access-switch':
            lines += segmentation(site, model)
    if device.hostname in model['routers']:
        profile = model['routers'][device.hostname]
        lines += qos(profile, model) + edge_security(profile, model)
    return '\n'.join(lines) + '\n'


def main() -> int:
    """Generate overlays or fail when checked-in files differ from the security model."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    model = read_mapping(MODEL_PATH)
    devices = load_inventory(BASE_DIR / 'inventory.yaml')
    stale = []
    if not args.check:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for device in devices:
        path = OUTPUT_DIR / f'{device.hostname}.cfg'
        content = render_device(device, model)
        if args.check:
            if not path.exists() or path.read_text(encoding='utf-8') != content:
                stale.append(path.name)
        else:
            path.write_text(content, encoding='utf-8', newline='\n')
    print('Stale overlays: ' + ', '.join(stale) if stale else f'{len(devices)} overlays consistent')
    return int(bool(stale))


if __name__ == '__main__':
    raise SystemExit(main())
