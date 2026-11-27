#!/usr/bin/env python3
"""
check_tv1_configs.py - Kiểm tra OFFLINE cấu hình TV1 so với IP_Schema.xlsx (không cần lab).

Đây là kiểm tra nhất quán (consistency), KHÔNG thay cho kiểm chứng trên thiết bị thật.
Các nhóm kiểm tra:
  1. VLAN: đủ VLAN, đúng tên theo từng site; VLAN 900 chỉ ở switch cặp; 998/999 có mặt.
  2. SVI: IPv4/IPv6 đúng subnet + đúng .2/.3/.1; VIP HSRP = gateway; nhóm HSRP = VLAN (v6 = 1000+VLAN);
     priority 110/100 + preempt; helper-address đúng VLAN cấp DHCP, không có ở VLAN 90/99.
  3. L2: trunk native 998, allowed list đủ VLAN của SVI; Po1 hai đầu khớp; root priority 4096 < 8192 < 61440.
  4. Địa chỉ: không trùng IP giữa các thiết bị; hai đầu liên kết /30 cùng subnet theo P2P_WAN_Tunnels.
  5. dnsmasq: dải DHCP khớp schema, nằm trong subnet, router = VIP; có bản ghi DNS cho mọi thiết bị.
  6. Đối chiếu overlay TV3 (nếu có đường dẫn): VLAN access của từng cổng khớp.
  7. Không có bí mật; Paste_Ready thuần ASCII, không có dòng chú thích.
Exit code: 0 = đạt, 1 = có lỗi.
"""
import argparse
import ipaddress
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_tv1_configs as G  # noqa: E402

ROOT = G.ROOT
errors = []


def err(host, msg):
    errors.append(f"[{host}] {msg}")


def parse_cfg(text):
    """Trả về dict block -> list dòng con (bỏ chú thích). Dòng top-level không thụt lề."""
    blocks, cur = {}, None
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("!"):
            continue
        if raw[0] != " ":
            cur = raw.strip()
            blocks.setdefault(cur, [])
        elif cur is not None:
            blocks[cur].append(raw.strip())
    return blocks


def find(children, prefix):
    return [c for c in children if c.startswith(prefix)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--schema", default=str(ROOT / "Diagrams" / "IP_Schema.xlsx"))
    ap.add_argument("--overlays", default=None, help="thư mục Member3_Overlays của repo (tùy chọn)")
    a = ap.parse_args()
    sch = G.load_schema(a.schema)

    for (st, v), e in sch["v4"].items():
        if st == "DANANG" and e["svi1"] != e["gw"]:
            err("IP_Schema", f"Da Nang VLAN {v}: SVI IPv4 {e['svi1']} khác gateway {e['gw']} (1 switch, SVI phải = gateway)")
    for (st, v), e in sch["v6"].items():
        if st == "DANANG" and e["svi1"] != e["gw"]:
            err("IP_Schema", f"Da Nang VLAN {v}: SVI IPv6 {e['svi1']} khác gateway {e['gw']}")

    cfgs, texts = {}, {}
    for host, d in G.DEVICES.items():
        p = ROOT / "Configurations" / G.SITE_DIR[d["site"]] / f"{host}.cfg"
        texts[host] = p.read_text(encoding="utf-8")
        cfgs[host] = parse_cfg(texts[host])
    all_ips = {}

    for host, d in G.DEVICES.items():
        B, site = cfgs[host], d["site"]
        # ---------- 1. VLAN ----------
        vlans = {}
        for k, ch in B.items():
            m = re.fullmatch(r"vlan (\d+)", k)
            if m:
                nm = [c.split(" ", 1)[1] for c in ch if c.startswith("name ")]
                vlans[int(m.group(1))] = nm[0] if nm else None
        want = {v: sch["v4"][(site, v)]["name"] for v in G.site_vlans(sch, site)}
        want.update({998: "NATIVE_UNUSED", 999: "BLACKHOLE"})
        if d["kind"] == "core":
            want[900] = "CORE_TRANSIT"
        if vlans != want:
            err(host, f"VLAN lệch: thiếu {sorted(set(want) - set(vlans))}, thừa {sorted(set(vlans) - set(want))}, "
                      f"tên sai {[v for v in want if v in vlans and vlans[v] != want[v]]}")
        # ---------- 3. STP ----------
        stp = [k for k in B if k.startswith("spanning-tree vlan")]
        want_prio = 61440 if d["kind"] == "access" else d["root_prio"]
        if len(stp) != 1 or not stp[0].endswith(f"priority {want_prio}"):
            err(host, f"STP priority sai: {stp} (cần {want_prio})")
        else:
            lst = {int(x) for x in stp[0].split()[2].split(",")}
            need = set(G.site_vlans(sch, site)) | ({900} if d["kind"] == "core" else set())
            if lst != need:
                err(host, f"danh sách VLAN trong STP lệch: {sorted(lst ^ need)}")
        if "spanning-tree mode rapid-pvst" not in B:
            err(host, "thiếu rapid-pvst")
        # ---------- trunk / Po1 ----------
        uv = set(G.site_vlans(sch, site))
        for k, ch in B.items():
            if not k.startswith("interface "):
                continue
            if "switchport mode trunk" in ch:
                if "switchport trunk native vlan 998" not in ch:
                    err(host, f"{k}: native VLAN không phải 998")
                al = [c for c in ch if c.startswith("switchport trunk allowed vlan")]
                al = {int(x) for x in al[0].rsplit(" ", 1)[1].split(",")} if al else set()
                po = k in ("interface Port-channel1",) or any("channel-group 1" in c for c in ch)
                exp = uv | ({900} if po else set())
                if al != exp:
                    err(host, f"{k}: allowed vlan lệch {sorted(al ^ exp)}")
                if 900 in al and not po:
                    err(host, f"{k}: VLAN 900 không được lọt ra trunk ngoài Po1")
                if "switchport nonegotiate" not in ch:
                    err(host, f"{k}: thiếu nonegotiate")
            if any(c == "channel-group 1 mode active" for c in ch):
                pass
        if d.get("po"):
            mem = [k for k, ch in B.items() if k.startswith("interface Gig") and "channel-group 1 mode active" in ch]
            if sorted(mem) != sorted("interface " + G.gi(p) for p in d["po"]):
                err(host, f"thành viên Po1 sai: {mem}")
            if "interface Port-channel1" not in B:
                err(host, "thiếu interface Port-channel1")
        for p in d["unused"]:
            ch = B.get("interface " + G.gi(p), [])
            if "switchport access vlan 999" not in ch or "shutdown" not in ch:
                err(host, f"cổng không dùng {p} chưa vào VLAN 999 + shutdown")
        for p, vlan, desc in d["access"]:
            ch = B.get("interface " + G.gi(p), [])
            if f"switchport access vlan {vlan}" not in ch or "spanning-tree portfast" not in ch \
                    or "spanning-tree bpduguard enable" not in ch:
                err(host, f"cổng access {p} thiếu vlan {vlan}/portfast/bpduguard")
            if vlan not in want:
                err(host, f"cổng access {p}: VLAN {vlan} chưa được tạo")
        if d["kind"] == "core":
            for p, peer in d["trunks"]:
                if "spanning-tree guard root" not in B["interface " + G.gi(p)]:
                    err(host, f"{p}: thiếu root guard")
        # ---------- 2. SVI ----------
        if d["kind"] != "access":
            for v in G.site_vlans(sch, site):
                ch = B.get(f"interface Vlan{v}")
                if ch is None:
                    err(host, f"thiếu SVI Vlan{v}")
                    continue
                e4, e6 = sch["v4"][(site, v)], sch["v6"][(site, v)]
                net = ipaddress.ip_network(f"{e4['network']}/{e4['prefix']}")
                ip4 = [c.split()[2] for c in ch if c.startswith("ip address ")]
                if d["kind"] == "core":
                    exp4 = e4["svi1"] if d["prio"] == 110 else e4["svi2"]
                    exp6 = e6["svi1"] if d["prio"] == 110 else e6["svi2"]
                else:
                    exp4, exp6 = e4["gw"], e6["gw"]
                if ip4 != [exp4] or ipaddress.ip_address(exp4) not in net:
                    err(host, f"Vlan{v}: IPv4 {ip4} != {exp4} hoặc ngoài {net}")
                ip6 = [c.split()[2] for c in ch if c.startswith("ipv6 address ")]
                if ip6 != [exp6 + "/64"] or ipaddress.ip_address(exp6) not in ipaddress.ip_network(e6["prefix"]):
                    err(host, f"Vlan{v}: IPv6 {ip6} != {exp6}/64")
                helper = [c for c in ch if c.startswith("ip helper-address")]
                dhcp = v not in G.STATIC_VLANS
                if dhcp and helper != [f"ip helper-address {G.DHCP_SERVER_V4}"]:
                    err(host, f"Vlan{v}: helper-address sai/thiếu {helper}")
                if not dhcp and helper:
                    err(host, f"Vlan{v}: VLAN tĩnh không được có helper-address")
                if dhcp and f"ipv6 dhcp relay destination {G.DHCP_SERVER_V6}" not in ch:
                    err(host, f"Vlan{v}: thiếu IPv6 DHCP relay")
                if d["kind"] == "core":
                    g4, g6 = v, G.HSRP_V6_OFFSET + v
                    pr = d["prio"]
                    for need in ("standby version 2", f"standby {g4} ip {e4['gw']}", f"standby {g4} priority {pr}",
                                 f"standby {g4} preempt delay minimum 30", f"standby {g4} timers 1 3",
                                 f"standby {g6} ipv6 {e6['gw']}/64", f"standby {g6} priority {pr}",
                                 f"standby {g6} preempt delay minimum 30", f"standby {g6} timers 1 3"):
                        if need not in ch:
                            err(host, f"Vlan{v}: thiếu '{need}'")
                    if any(c.startswith("standby") for c in ch) is False:
                        err(host, f"Vlan{v}: không có HSRP")
                else:
                    if any(c.startswith("standby") for c in ch):
                        err(host, f"Vlan{v}: Da Nang không được cấu hình HSRP (1 switch)")
                for c in ch:
                    if c.startswith(("ip address", "ipv6 address")):
                        all_ips.setdefault(c.split()[2].split("/")[0], []).append(f"{host}:Vlan{v}")
        else:
            ch = B.get("interface Vlan99", [])
            mg = sch["devices"][host]["mgmt"]
            if f"ip address {mg} {sch['v4'][(site, 99)]['mask']}" not in ch:
                err(host, f"SVI 99 không có địa chỉ quản lý {mg}")
            if f"ip default-gateway {sch['v4'][(site, 99)]['gw']}" not in B:
                err(host, "thiếu ip default-gateway = VIP VLAN 99")
            all_ips.setdefault(mg, []).append(f"{host}:Vlan99")
        # ---------- 4. giao diện L3 nền ----------
        if d["kind"] != "access":
            lo = B.get("interface Loopback0", [])
            if f"ip address {sch['devices'][host]['loop4']} 255.255.255.255" not in lo:
                err(host, "Loopback0 IPv4 sai")
            if f"ipv6 address {sch['devices'][host]['loop6']}" not in lo:
                err(host, "Loopback0 IPv6 sai")
            all_ips.setdefault(sch["devices"][host]["loop4"], []).append(f"{host}:Lo0")
            for p in d["routed"] + d.get("xroute", []):
                v4, v6, other, lid = G.link_side(sch, host, p)
                ch = B.get("interface " + G.gi(p), [])
                ip, mask = G.v4_addr(v4)
                if "no switchport" not in ch or f"ip address {ip} {mask}" not in ch:
                    err(host, f"{p}: cổng routed sai ({v4})")
                if v6 and f"ipv6 address {v6}" not in ch:
                    err(host, f"{p}: IPv6 routed sai ({v6})")
                all_ips.setdefault(ip, []).append(f"{host}:{p}")
            if d["kind"] == "core":
                x4, _ = G.x_link(sch, host)
                ip, mask = G.v4_addr(x4)
                if f"ip address {ip} {mask}" not in B.get("interface Vlan900", []):
                    err(host, "Vlan900 sai địa chỉ")
                all_ips.setdefault(ip, []).append(f"{host}:Vlan900")
            for need in ("ip routing", "ipv6 unicast-routing"):
                if need not in B:
                    err(host, f"thiếu '{need}'")
        if f"hostname {host}" not in B:
            err(host, "hostname sai")

    # ---------- IP trùng ----------
    for ip, who in all_ips.items():
        if len(who) > 1:
            err("TOÀN CỤC", f"IP {ip} trùng: {who}")
    # Po1 hai đầu & root priority
    for a_, b_ in (("HCMC-CORE-SW01", "HCMC-CORE-SW02"), ("HANOI-RND-SW01", "HANOI-RND-SW02")):
        pa = [k for k in cfgs[a_] if k.startswith("spanning-tree vlan")][0].split()[-1]
        pb = [k for k in cfgs[b_] if k.startswith("spanning-tree vlan")][0].split()[-1]
        if not int(pa) < int(pb):
            err(a_, "SW01 phải có STP priority thấp hơn SW02")
    # hai đầu /30 cùng subnet
    for lid, l in sch["links"].items():
        if lid[0] in "HND" and l["a"] in G.DEVICES or l["b"] in G.DEVICES:
            na = ipaddress.ip_interface(l["ipa"]).network
            nb = ipaddress.ip_interface(l["ipb"]).network
            if na != nb:
                err(lid, f"hai đầu khác subnet {l['ipa']} vs {l['ipb']}")

    # ---------- 5. dnsmasq ----------
    dns = (ROOT / "Configurations/HQ_Startup_Configs/HCMC-SRV01_dhcp-dns.conf").read_text(encoding="utf-8")
    names = {"HCMC": "hcmc", "HANOI": "han", "DANANG": "dad"}
    seen = 0
    for (site, v), e in sch["v4"].items():
        tag = f"{names[site]}-v{v}"
        rng = re.findall(rf"^dhcp-range=set:{tag},(\S+),(\S+),(\S+),(\S+)$", dns, re.M)
        if v in G.STATIC_VLANS:
            if rng:
                err("dnsmasq", f"VLAN tĩnh {tag} không được có scope")
            continue
        if len(rng) != 1:
            err("dnsmasq", f"scope {tag} thiếu/trùng")
            continue
        s, en, mask, lease = rng[0]
        net = ipaddress.ip_network(f"{e['network']}/{e['prefix']}")
        if (s, en, mask) != (e["dhcp_start"], e["dhcp_end"], e["mask"]):
            err("dnsmasq", f"scope {tag} lệch schema")
        if not (ipaddress.ip_address(s) in net and ipaddress.ip_address(en) in net and ipaddress.ip_address(s) < ipaddress.ip_address(en)):
            err("dnsmasq", f"scope {tag} nằm ngoài {net}")
        gwip = ipaddress.ip_address(e["gw"])
        if ipaddress.ip_address(s) <= gwip <= ipaddress.ip_address(en):
            err("dnsmasq", f"scope {tag} chứa gateway {gwip}")
        if f"dhcp-option=tag:{tag},option:router,{e['gw']}" not in dns:
            err("dnsmasq", f"scope {tag} thiếu option router = VIP")
        if (lease == "2h") != (e["zone"] == "GUEST"):
            err("dnsmasq", f"scope {tag} lease sai ({lease})")
        seen += 1
    if seen != 29:
        err("dnsmasq", f"số scope IPv4 = {seen}, kỳ vọng 29 (HCMC 8 + Hanoi 8 + Da Nang 13)")
    for h in sch["devices"]:
        if f"host-record={h.lower()}.tvi.lab," not in dns:
            err("dnsmasq", f"thiếu bản ghi DNS cho {h}")
    for h in ("hcmc-srv01", "hcmc-auto01"):
        if f"host-record={h}.tvi.lab," not in dns:
            err("dnsmasq", f"thiếu bản ghi DNS cho {h}")
    nv6 = len(re.findall(r"^dhcp-range=2001:db8:.*ra-stateless,64$", dns, re.M))
    if nv6 != seen:
        err("dnsmasq", f"số range DHCPv6 {nv6} != số scope v4 {seen}")

    # ---------- 6. đối chiếu overlay TV3 ----------
    if a.overlays and Path(a.overlays).is_dir():
        for host, d in G.DEVICES.items():
            f = Path(a.overlays) / f"{host}.cfg"
            if not f.exists():
                err(host, f"không có overlay {f}")
                continue
            ov = parse_cfg(f.read_text(encoding="utf-8"))
            for k, ch in ov.items():
                m = re.fullmatch(r"interface (GigabitEthernet\d+/\d+)", k)
                if not m:
                    continue
                mine = cfgs[host].get(k)
                if mine is None:
                    err(host, f"overlay TV3 dùng {k} nhưng TV1 chưa cấu hình cổng này")
                    continue
                va = [c for c in ch if c.startswith("switchport access vlan")]
                vb = [c for c in mine if c.startswith("switchport access vlan")]
                if va and va != vb:
                    err(host, f"{k}: VLAN access TV3 {va} != TV1 {vb}")
                if "shutdown" in ch and "shutdown" not in mine:
                    err(host, f"{k}: TV3 shutdown nhưng TV1 không")
            # vlan snooping/dai list của TV3 phải ⊆ VLAN của TV1
            for k in ov:
                m = re.fullmatch(r"ip dhcp snooping vlan (\S+)", k)
                if m:
                    vs = {int(x) for x in m.group(1).split(",")}
                    miss = vs - set(int(x[5:]) for x in cfgs[host] if re.fullmatch(r"vlan \d+", x))
                    if miss:
                        err(host, f"snooping TV3 dùng VLAN chưa tạo: {sorted(miss)}")

    # ---------- 7. bí mật + paste ----------
    for host in G.DEVICES:
        for ln in texts[host].splitlines():
            if not ln.lstrip().startswith("!") and ln.strip() != "service password-encryption" \
                    and re.search(r"password|secret|key-string|community", ln, re.I):
                err(host, f"nghi có bí mật: {ln.strip()}")
        paste = (ROOT / "Paste_Ready" / f"{host}.txt").read_text(encoding="utf-8")
        if not paste.isascii():
            err(host, "Paste_Ready có ký tự không ASCII")
        if any(l.startswith("!") or l.startswith("configure") or l.strip() in ("end", "exit") for l in paste.splitlines()):
            err(host, "Paste_Ready còn dòng chú thích/configure/end")
        if max(len(l) for l in paste.splitlines()) > 200:
            err(host, "Paste_Ready có dòng quá dài")

    if errors:
        print(f"PHÁT HIỆN {len(errors)} LỖI:")
        for e in errors:
            print(" -", e)
        return 1
    print("ĐẠT: cấu hình TV1 nhất quán với IP_Schema.xlsx"
          + (" và overlay TV3." if a.overlays else "."))
    print(f"  Thiết bị: {len(G.DEVICES)} | scope DHCPv4: {seen} | địa chỉ kiểm tra trùng: {len(all_ips)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
