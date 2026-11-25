#!/usr/bin/env python3
"""Sinh cấu hình bổ sung của TV3 từ mô hình bảo mật TVI đã rà soát."""
from __future__ import annotations

import argparse
import copy
import ipaddress
from pathlib import Path

from auto_provision import BASE_DIR, Device, load_inventory, read_mapping

OUTPUT_DIR = BASE_DIR.parent / "Configurations" / "Member3_Overlays"
MODEL_PATH = BASE_DIR / "security_model.yaml"


def ipv4_match(cidr: str) -> str:
    """Đổi tiền tố IPv4 hợp lệ sang địa chỉ mạng và mặt nạ wildcard của IOS."""
    network = ipaddress.IPv4Network(cidr)
    return f"{network.network_address} {network.hostmask}"


def service_v6(address: str) -> str:
    """Ghép hậu tố máy chủ trung tâm vào tiền tố IPv6 theo quy ước tài liệu."""
    return f"2001:db8:1:90::{address.rsplit('.', 1)[1]}"


def feature(model: dict, name: str) -> bool:
    """Đọc cờ bật/tắt tính năng nâng cấp trong security_model.yaml (mặc định tắt)."""
    return bool(model.get('features', {}).get(name, False))


def aaa_lines(model: dict, device: Device) -> list[str]:
    """AAA đăng nhập: RADIUS trước, local dự phòng; console luôn dùng local để không bị khóa ngoài."""
    if not feature(model, 'radius'):
        # Không có enable secret: user privilege 15 phải vào thẳng '#' khi đăng nhập SSH/console.
        return ["aaa new-model", "aaa authentication login default local", "aaa authorization exec default local"]
    source = "Vlan99" if device.role == 'access-switch' else "Loopback0"
    return ["aaa new-model", "radius server TVI-RADIUS-1", f" address ipv4 {model['radius_server']} auth-port 1812 acct-port 1813",
            " ! NHAP TAY trong radius server TVI-RADIUS-1: key <RADIUS_KEY>  (giong clients.conf cua FreeRADIUS)",
            "exit", "aaa group server radius TVI-RADIUS", " server name TVI-RADIUS-1", f" ip radius source-interface {source}", "exit",
            # RADIUS trả Access-Reject thì KHÔNG rơi về local; user tự động hóa phải có trong users của FreeRADIUS.
            "aaa authentication login default group TVI-RADIUS local", "aaa authentication login CONSOLE local",
            "aaa authorization exec default group TVI-RADIUS local", "aaa accounting exec default start-stop group TVI-RADIUS"]


def ntp_lines(model: dict) -> list[str]:
    """NTP tới máy chủ trung tâm; có xác thực MD5 khi bật cờ ntp_auth (khóa gõ tay)."""
    if not feature(model, 'ntp_auth'):
        return ["ntp server 10.1.160.10"]
    return ["! NHAP TAY truoc: ntp authentication-key 1 md5 <NTP_KEY>  (giong /etc/chrony/tvi.keys tren SRV01)",
            "ntp authenticate", "ntp trusted-key 1", "ntp server 10.1.160.10 key 1"]


def management(model: dict, device: Device | None = None) -> list[str]:
    """Tạo cấu hình quản trị chỉ qua SSH với danh sách cho phép IPv4 và IPv6."""
    device = device or Device("generic", "192.0.2.1", role="core-switch")
    console_auth = [" login authentication CONSOLE"] if feature(model, 'radius') else []
    return ["ip domain name tvi.lab", "ip ssh version 2", "ip ssh time-out 30", "ip ssh authentication-retries 2",
            "no ip http server", "no ip http secure-server", "no snmp-server", "no service pad",
            "service timestamps log datetime msec", "service timestamps debug datetime msec",
            *(["login block-for 120 attempts 5 within 60", "login on-failure log"] if feature(model, 'copp') else []),
            *aaa_lines(model, device), *ntp_lines(model), "logging host 10.1.160.10",
            "logging trap informational", "banner motd ^Unauthorized access to TVI Corporate Infrastructure is prohibited.^",
            "ip access-list standard ACL-MGMT-VTY", f" permit host {model['admin']}", " deny any log", "exit",
            "ipv6 access-list ACL-MGMT-VTY6", f" permit ipv6 host {model['admin_v6']} any", " deny ipv6 any any log", "exit",
            "line vty 0 4", " transport input ssh", " login authentication default", " access-class ACL-MGMT-VTY in",
            " ipv6 access-class ACL-MGMT-VTY6 in", " exec-timeout 5 0", "exit",
            "line vty 5 15", " transport input ssh", " login authentication default", " access-class ACL-MGMT-VTY in",
            " ipv6 access-class ACL-MGMT-VTY6 in", " exec-timeout 5 0", "exit",
            "line console 0", " exec-timeout 10 0", " logging synchronous", *console_auth, "exit"]


def client_acl(site: dict, vlan: int, model: dict, ipv6: bool = False) -> list[str]:
    """Tạo luật máy trạm có thứ tự, kiểm tra nguồn và ngoại lệ dịch vụ hạ tầng."""
    source = f"2001:db8:{site['id']}:{vlan}::/64" if ipv6 else ipv4_match(site['subnets'][vlan])
    protocol = "ipv6" if ipv6 else "ip"
    svc = {key: service_v6(value) if ipv6 else value for key, value in model['services'].items()}
    admin = model['admin_v6'] if ipv6 else model['admin']
    rules = []
    if ipv6:
        # Chỉ mở ngoại lệ ND/RS cần thiết, không cho phép toàn bộ ICMPv6 vượt chính sách cách ly.
        rules += ["permit icmp any any nd-ns", "permit icmp any any nd-na", "permit icmp any ff02::2/128 router-solicitation",
                  "permit udp fe80::/10 eq 546 ff02::1:2/128 eq 547",
                  f"permit udp {source} eq 546 ff02::1:2/128 eq 547",
                  f"permit udp {source} eq 546 host {svc['infrastructure']} eq 547",
                  "permit udp fe80::/10 eq 2029 ff02::66/128 eq 2029"]
    else:
        rules += ["permit udp host 0.0.0.0 eq bootpc host 255.255.255.255 eq bootps",
                  f"permit udp {source} eq bootpc any eq bootps",
                  f"permit udp {source} eq 1985 host 224.0.0.102 eq 1985"]
    if vlan == 99:
        rules += [f"permit {protocol} host {admin} any"]
        # Thiết bị trong VLAN 99 (switch truy cập, AP...) cần NTP và syslog tới máy chủ hạ tầng.
        radius = (("udp", 1812), ("udp", 1813)) if feature(model, 'radius') else ()
        for proto, port in (("udp", 123), ("udp", 514)) + radius:
            rules.append(f"permit {proto} {source} host {svc['infrastructure']} eq {port}")
    else:
        rules += [f"permit tcp {source} host {admin} established", f"permit icmp {source} host {admin} echo-reply"]
        if not ipv6:
            # Trả lời DHCP tới giaddr của switch HSRP còn lại có thể đi vòng vào SVI này qua L2.
            rules += [f"permit udp host {svc['infrastructure']} eq bootps {source} eq bootps"]
        for proto, port in (("udp", 53), ("tcp", 53), ("udp", 123)):
            rules.append(f"permit {proto} {source} host {svc['infrastructure']} eq {port}")
        if vlan in (10, 20, 30, 60):
            rules += [f"permit tcp {source} host {svc['application']} eq 443"]
            if vlan == 10:
                rules += [f"permit tcp {source} host {svc['finance']} eq 443"]
            # Cho phép cùng VLAN nghiệp vụ giữa các site; cách ly các VLAN nghiệp vụ khác.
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
            # Guest không được cấp quyền định tuyến cùng VLAN; cách ly nội bộ L2 cần private VLAN.
            denied = ("2001:db8:1::/48", "2001:db8:2::/48", "2001:db8:3::/48", "fc00::/7", "fe80::/10", "ff00::/8") if ipv6 else ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
            rules += [f"deny {protocol} {source} {dest if ipv6 else ipv4_match(dest)} log" for dest in denied]
            rules += [f"permit {protocol} {source} any"]
    return rules + [f"deny {protocol} any any log"]


def server_acl(site: dict, model: dict, ipv6: bool = False) -> list[str]:
    """Cho phép phản hồi máy chủ và DHCP relay, chặn kết nối mới không được cấp quyền."""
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
            continue  # Dịch vụ đặt tập trung; VLAN máy chủ chi nhánh mặc định bị chặn.
        if key == 'infrastructure':
            if not ipv6:
                rules += [f"permit {transport} host {host} host {model['upstream_dns']} eq 53" for transport in ('udp', 'tcp')]
            for other in model['sites'].values():
                dest = f"2001:db8:{other['id']}::/48" if ipv6 else ipv4_match(f"10.{other['id']}.0.0/16")
                rules += [f"permit udp host {host} eq {port} {dest} range 1024 65535" for port in (53, 123)]
                rules += [f"permit udp host {host} eq 123 {dest} eq 123"]
                if feature(model, 'radius') and not ipv6:
                    rules += [f"permit udp host {host} eq {port} {dest}" for port in (1812, 1813)]
                rules += [f"permit tcp host {host} eq 53 {dest} established"]
                if not ipv6:
                    rules += [f"permit udp host {host} eq bootps {dest} eq bootps", f"permit udp host {host} eq bootps {dest} eq bootpc"]
                else:
                    rules += [f"permit udp host {host} eq 547 {dest} eq 547", f"permit udp host {host} eq 547 {dest} eq 546"]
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
    # Chẩn đoán SSH/HTTPS/ICMP từ máy quản trị cần đường phản hồi từ VLAN máy chủ.
    source = f"2001:db8:{site['id']}:90::/64" if ipv6 else ipv4_match(site['subnets'][90])
    admin = model['admin_v6'] if ipv6 else model['admin']
    rules += [f"permit tcp {source} host {admin} established", f"permit {'icmp' if ipv6 else 'icmp'} {source} host {admin} echo-reply"]
    return rules + [f"deny {proto} any any log"]


def segmentation(site: dict, model: dict) -> list[str]:
    """Gắn chính sách IPv4 và IPv6 chiều vào cho mọi SVI máy trạm và máy chủ."""
    lines = []
    for vlan in site['subnets']:
        for v6 in (False, True):
            name = f"M3-V{vlan}-{'6' if v6 else '4'}"
            lines += [f"{'ipv6 access-list' if v6 else 'ip access-list extended'} {name}"]
            rules = server_acl(site, model, v6) if vlan == 90 else client_acl(site, vlan, model, v6)
            lines += [f" {rule}" for rule in rules] + ["exit", f"interface Vlan{vlan}", f" {'ipv6 traffic-filter' if v6 else 'ip access-group'} {name} in", "exit"]
    return lines


def layer2(profile: dict, site: dict, hostname: str, model: dict | None = None) -> list[str]:
    """Bảo vệ VLAN DHCP và cổng máy trạm, giữ hoạt động của cổng dịch vụ IP tĩnh."""
    fhs = feature(model or {}, 'ipv6_fhs')
    vlans = ','.join(str(v) for v in site['subnets'] if v not in (90, 99))
    lines = ["ip dhcp snooping", f"ip dhcp snooping vlan {vlans}", "no ip dhcp snooping information option",
             f"ip arp inspection vlan {vlans}", "vlan 999", " name BLACKHOLE", "exit"]
    if fhs:
        # Cần image switch hỗ trợ IPv6 FHS (kế hoạch task 1); vIOS-L2 15.2(4.0.55)E từ chối các lệnh này.
        lines += ["ipv6 nd raguard policy M3-RA-HOST", " device-role host", "exit",
                  "ipv6 nd raguard policy M3-RA-ROUTER", " device-role router", "exit",
                  "ipv6 dhcp guard policy M3-DHCP6-CLIENT", " device-role client", "exit",
                  "ipv6 dhcp guard policy M3-DHCP6-SERVER", " device-role server", "exit"]
    # Trust cả cổng thành viên LACP để khớp với Port-channel (tránh lệch trust giữa member và Po).
    for port in profile['trusted'] + profile.get('trusted_members', []):
        lines += [f"interface {port}", " ip dhcp snooping trust", " ip arp inspection trust"]
        if fhs:
            lines += [" ipv6 nd raguard attach-policy M3-RA-ROUTER", " ipv6 dhcp guard attach-policy M3-DHCP6-SERVER"]
        lines += ["exit"]
    for port, vlan in profile['access'].items():
        lines += [f"interface {port}", " switchport mode access", f" switchport access vlan {vlan}", " switchport nonegotiate",
                  " spanning-tree portfast", " spanning-tree bpduguard enable", " switchport port-security",
                  " switchport port-security maximum 2", " switchport port-security mac-address sticky",
                  " switchport port-security violation restrict", " ip dhcp snooping limit rate 15"]
        if hostname == 'HCMC-ACC-SW01' and vlan == 90:
            lines += [" ip dhcp snooping trust"]  # Cổng duy nhất nối máy chủ DHCP được cấp quyền.
            if fhs:
                lines += [" ipv6 nd raguard attach-policy M3-RA-HOST", " ipv6 dhcp guard attach-policy M3-DHCP6-SERVER"]
        elif fhs:
            lines += [" ipv6 nd raguard attach-policy M3-RA-HOST", " ipv6 dhcp guard attach-policy M3-DHCP6-CLIENT"]
        lines += ["exit"]
    for port in profile['unused']:
        lines += [f"interface {port}", " switchport mode access", " switchport access vlan 999", " shutdown", "exit"]
    return lines


def qos(profile: dict, model: dict) -> list[str]:
    """Đánh dấu nguồn thoại/video hợp lệ và điều tiết WAN với hàng đợi LLQ giới hạn."""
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
    """Tạo firewall trạng thái IPv4 và ngoại lệ điều khiển; NAT do TV2 phụ trách."""
    lines = ["zone security INSIDE", "exit", "zone security OUTSIDE", "exit", "ip access-list extended M3-WAN-SELF"]
    for wan in profile['wan'].values():
        local, peer = wan['local'], wan['peer']
        lines += [f" permit tcp host {peer} host {local} eq bgp", f" permit tcp host {peer} eq bgp host {local} established"]
        for vpn_peer in wan['vpn_peers']:
            for port in (500, 4500):
                lines += [f" permit udp host {vpn_peer} eq {port} host {local} eq {port}"]
            lines += [f" permit esp host {vpn_peer} host {local}"]
        if feature(model, 'bfd_wan'):
            # BFD single-hop với ISP (TV2 task 7): control 3784 từ ISP; echo 3785 do chính router gửi, ISP phản xạ lại.
            lines += [f" permit udp host {peer} host {local} eq 3784", f" permit udp host {local} host {local} eq 3785"]
        # self->OUTSIDE không inspect nên echo-reply của ping do router phát phải được mở tường minh.
        lines += [f" permit icmp any host {local} unreachable", f" permit icmp any host {local} time-exceeded",
                  f" permit icmp any host {local} echo-reply"]
    lines += ["exit", "class-map type inspect match-any M3-SELF-CONTROL", " match access-group name M3-WAN-SELF", "exit",
              "policy-map type inspect M3-OUTSIDE-SELF", " class type inspect M3-SELF-CONTROL", "  pass",
              " exit", " class class-default", "  drop log", " exit", "exit", "class-map type inspect match-any M3-INTERNET",
              " match protocol tcp", " match protocol udp", " match protocol icmp", "exit",
              "policy-map type inspect M3-INSIDE-OUTSIDE", " class type inspect M3-INTERNET", "  inspect",
              " exit", " class class-default", "  drop log", " exit", "exit", "zone-pair security M3-IN-OUT source INSIDE destination OUTSIDE",
              " service-policy type inspect M3-INSIDE-OUTSIDE", "exit",
              "zone-pair security M3-OUT-SELF source OUTSIDE destination self", " service-policy type inspect M3-OUTSIDE-SELF", "exit",
              # Lab chưa có firewall và đường ISP IPv6 Internet đã được kiểm chứng.
              "ipv6 access-list M3-WAN6-CLOSED", " deny ipv6 any any log", "exit"]
    for port in profile['wan']:
        lines += [f"interface {port}", " zone-member security OUTSIDE",
                  " ipv6 traffic-filter M3-WAN6-CLOSED in", " ipv6 traffic-filter M3-WAN6-CLOSED out", "exit"]
    for port in profile['lan'] + profile['tunnels']:
        lines += [f"interface {port}", " zone-member security INSIDE", "exit"]
    return lines


def control_plane(model: dict) -> list[str]:
    """CoPP giới hạn lưu lượng lên CPU; giao thức định tuyến/VPN chỉ đo, không bao giờ bị drop."""
    if not feature(model, 'copp'):
        return []
    infra = model['services']['infrastructure']
    lines = ["ip access-list extended M3-COPP-ROUTING", " permit tcp any any eq bgp", " permit tcp any eq bgp any",
             " permit ospf any any", " permit udp any any eq 3784", " permit udp any any eq 3785",
             " permit udp any any eq isakmp", " permit udp any any eq non500-isakmp", " permit esp any any", "exit",
             "ip access-list extended M3-COPP-MGMT", f" permit tcp host {model['admin']} any eq 22",
             f" permit udp host {infra} eq ntp any", f" permit udp host {model.get('radius_server', infra)} eq 1812 any", "exit",
             "ip access-list extended M3-COPP-ICMP", " permit icmp any any", "exit"]
    for name in ("ROUTING", "MGMT", "ICMP"):
        lines += [f"class-map match-any M3-COPP-{name}", f" match access-group name M3-COPP-{name}", "exit"]
    lines += ["policy-map M3-COPP",
              " class M3-COPP-ROUTING", "  police 1000000 conform-action transmit exceed-action transmit", " exit",
              " class M3-COPP-MGMT", "  police 256000 conform-action transmit exceed-action drop", " exit",
              " class M3-COPP-ICMP", "  police 64000 conform-action transmit exceed-action drop", " exit",
              " class class-default", "  police 256000 conform-action transmit exceed-action drop", " exit", "exit",
              "control-plane", " service-policy input M3-COPP", "exit"]
    return lines


def wan_antispoof(profile: dict, model: dict) -> list[str]:
    """Lọc nguồn giả mạo vào cổng WAN (BCP 38): chặn RFC1918/bogon, giữ dải TEST-NET dùng làm Internet giả lập."""
    if not feature(model, 'wan_antispoof'):
        return []
    bogons = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "0.0.0.0/8", "169.254.0.0/16",
              "100.64.0.0/10", "224.0.0.0/4", "240.0.0.0/4")
    # uRPF strict không dùng: iBGP RTR01-RTR02 và chi nhánh 2 WAN tạo đường bất đối xứng (docs/SECURITY_POLICY.md).
    lines = ["ip access-list extended M3-WAN-ANTISPOOF"] + [f" deny ip {ipv4_match(c)} any log" for c in bogons]
    lines += [" permit ip any any", "exit"]
    for port in profile['wan']:
        lines += [f"interface {port}", " ip access-group M3-WAN-ANTISPOOF in", "exit"]
    return lines


def with_t5(profile: dict, model: dict) -> dict:
    """Thêm tunnel T5 Hà Nội - Đà Nẵng (TV2 task 10) vào hồ sơ router khi bật cờ t5."""
    t5 = profile.get('t5')
    if not (t5 and feature(model, 't5')):
        return profile
    merged = copy.deepcopy(profile)
    wan = merged['wan'][t5['wan']]
    wan['vpn_peers'] = wan['vpn_peers'] + [t5['peer']]
    merged['tunnels'] = merged['tunnels'] + [t5['tunnel']]
    return merged


def blocks(text: str) -> list[tuple[str, list[str]]]:
    """Tách cấu hình thành các khối (dòng toàn cục, các dòng con thụt lề); bỏ chú thích đầu tệp."""
    result: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        if not line.strip() or (line.startswith('!') and not result):
            continue
        if line.startswith((' ', '\t')) and result:
            result[-1][1].append(line)
        else:
            result.append((line, []))
    return result


def acl_insert(header: str, old: list[str], new: list[str]) -> list[str]:
    """Chèn dòng ACL mới vào đúng vị trí bằng số thứ tự sau khi resequence 10/10, không xóa ACL đang gắn."""
    name = header.split()[-1]
    ipv6 = header.startswith('ipv6 ')
    lines = [f"{'ipv6' if ipv6 else 'ip'} access-list resequence {name} 10 10", header]
    kept, offset = 0, 0
    remaining = list(old)
    for entry in new:
        if entry in remaining and entry != 'exit':
            remaining.remove(entry)
            kept, offset = kept + 1, 0
            continue
        offset += 1
        if offset > 9:
            raise ValueError(f'too many inserts in {name}')
        seq = kept * 10 + offset
        lines.append(f" sequence {seq} {entry.strip()}" if ipv6 else f" {seq} {entry.strip()}")
    return lines + ['exit']


def delta(base: str, target: str) -> str:
    """Chỉ sinh phần chênh lệch target - base để nạp lên lab đang chạy base mà không dán lại toàn bộ."""
    def keyed(text: str) -> list[tuple[tuple[str, int], list[str]]]:
        """Khóa mỗi khối bằng (dòng đầu, lần xuất hiện thứ mấy) vì một interface có thể mở nhiều lần."""
        seen: dict[str, int] = {}
        items = []
        for header, children in blocks(text):
            seen[header] = seen.get(header, 0) + 1
            items.append(((header, seen[header]), children))
        return items

    old = dict(keyed(base))
    out: list[str] = []
    for (header, nth), children in keyed(target):
        if header == 'exit':
            # exit đứng riêng ở mức global sẽ thoát config mode; mỗi khối tự thêm exit bên dưới.
            continue
        if (header, nth) not in old:
            out += [header, *children] + (['exit'] if children else [])
        elif children != old[(header, nth)]:
            prev = old[(header, nth)]
            if header.startswith(('ip access-list ', 'ipv6 access-list ')):
                out += acl_insert(header, prev, children)
            else:
                added = [c for c in children if c not in prev]
                if added:
                    out += [header, *added, 'exit']
    return '\n'.join(out) + ('\n' if out else '')


def render_device(device: Device, model: dict) -> str:
    """Ghép cấu hình bổ sung cho một thiết bị dựa trên cấu hình nền của các thành viên."""
    site = model['sites'][device.site]
    lines = [f"! Cấu hình bổ sung của TV3: {device.hostname}", "! Áp dụng SAU khi TV1/TV2 hoàn thành topology, định tuyến và thiết lập SSH ban đầu.",
             "! Sinh bởi Automation/render_security.py; chưa phải startup-config xuất từ lab đã kiểm chứng.",
             "! Áp dụng lần đầu trên lab sạch; cập nhật ACL bằng thay thế có kiểm soát, tránh nối luật tùy tiện."]
    lines += management(model, device)
    if device.hostname in model['switches']:
        lines += layer2(model['switches'][device.hostname], site, device.hostname, model)
        if device.role != 'access-switch':
            lines += segmentation(site, model)
    if device.hostname in model['routers']:
        profile = with_t5(model['routers'][device.hostname], model)
        lines += qos(profile, model) + edge_security(profile, model) + wan_antispoof(profile, model) + control_plane(model)
    return '\n'.join(lines) + '\n'


def main() -> int:
    """Sinh cấu hình hoặc báo lỗi khi tệp đã lưu khác mô hình bảo mật."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--off', default='', help='tắt tạm các cờ features (vd. ipv6_fhs,t5) cho lab chưa sẵn sàng; cần --out')
    parser.add_argument('--out', type=Path, default=None, help='ghi overlay vào thư mục này thay cho Member3_Overlays')
    parser.add_argument('--delta', action='store_true',
                        help='chỉ ghi phần mới so với bản 18/11 (tắt hết cờ) cho lab đang chạy bản đó; cần --out')
    args = parser.parse_args()
    if args.delta and (args.out is None or args.check):
        parser.error('--delta chỉ dùng với --out')
    model = read_mapping(MODEL_PATH)
    off = [name.strip() for name in args.off.split(',') if name.strip()]
    unknown = sorted(set(off) - set(model.get('features', {})))
    if unknown:
        parser.error(f"unknown feature(s): {', '.join(unknown)}")
    if off and (args.out is None or args.check):
        parser.error('--off chỉ dùng với --out (không ghi đè overlay chuẩn trong repo)')
    for name in off:
        model['features'][name] = False
    out_dir = args.out or OUTPUT_DIR
    devices = load_inventory(BASE_DIR / 'inventory.yaml')
    stale = []
    if not args.check:
        out_dir.mkdir(parents=True, exist_ok=True)
    for device in devices:
        path = out_dir / f'{device.hostname}.cfg'
        content = render_device(device, model)
        if args.delta:
            baseline = copy.deepcopy(model)
            baseline['features'] = {name: False for name in model.get('features', {})}
            content = f"! Delta TV3 cho {device.hostname}: phần mới so với overlay 18/11 đang chạy trên lab\n"
            content += delta(render_device(device, baseline), render_device(device, model))
        if args.check:
            if not path.exists() or path.read_text(encoding='utf-8') != content:
                stale.append(path.name)
        elif not path.exists() or path.read_text(encoding='utf-8') != content:
            path.write_text(content, encoding='utf-8', newline='\n')
    print('Stale overlays: ' + ', '.join(stale) if stale else f'{len(devices)} overlays consistent')
    return int(bool(stale))


if __name__ == '__main__':
    raise SystemExit(main())
