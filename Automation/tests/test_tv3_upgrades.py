"""Kiểm thử ngoại tuyến cho các nâng cấp TV3 (kế hoạch 20/11): deploy qua SSH, thu evidence, bảo mật, QoS probe."""
import copy
import socket
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Tools"))
import auto_provision as app
import collect_evidence as ev
import deploy_config as dep
import render_security as security
import secret_scan
import traffic_probe as probe


class DeployTests(unittest.TestCase):
    def test_session_lines_and_placeholders_are_not_pushed(self):
        """Bỏ enable/conf t/end/write và tách dòng NHAP TAY ra danh sách gõ tay."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.txt"
            path.write_text("enable\nconfigure terminal\n! NHAP TAY: username <U> secret <P>\nhostname X\n"
                            "crypto isakmp key <PSK> address 1.1.1.1\nend\nwrite memory\n", encoding="utf-8")
            lines, manual = dep.load_lines([path])
        self.assertEqual(lines, ["hostname X"])
        self.assertEqual(len(manual), 2)

    def test_chunks_never_split_inside_a_section(self):
        """Khối mới chỉ bắt đầu ở dòng toàn cục để giữ ngữ cảnh interface."""
        lines = ["interface Gi0/1", " switchport mode trunk", " channel-group 1 mode active"] * 10
        for block in dep.chunks(lines, 5):
            self.assertFalse(block[0].startswith(" "))

    def test_chunks_never_start_with_exit(self):
        """Khối bắt đầu bằng `exit` làm rời config mode rồi đăng xuất SSH (EDGE 26/11: Socket is closed)."""
        lines = ["ip access-list extended A", " permit ip any any", "exit"] * 20
        for block in dep.chunks(lines, 4):
            self.assertNotIn(block[0], ("exit", "end"))

    def test_cli_errors_name_the_rejected_command(self):
        """Ghi đúng lệnh bị IOS từ chối thay vì chỉ tên ngoại lệ."""
        out = "R(config-pmap-c)#  police 64000 bad\n   ^\n% Invalid input detected at '^' marker.\nR(config-pmap-c)#"
        self.assertEqual(dep.cli_errors(out), ["police 64000 bad -> % Invalid input detected at '^' marker."])

    def test_dropped_channel_group_and_vlan_are_reported(self):
        """Phát hiện đúng lỗi rớt dòng đã gặp ở HANOI-RND-SW01 (FIX_NOTES #16)."""
        pushed = ["interface GigabitEthernet0/1", " channel-group 1 mode active",
                  " switchport trunk allowed vlan 10,20,41-45", "interface Gi0/3", " switchport access vlan 20",
                  "ip dhcp snooping vlan 10,20,30"]
        running = ("interface GigabitEthernet0/1\n switchport trunk allowed vlan 10,20,41,42\n"
                   " switchport trunk allowed vlan add 43-45\ninterface GigabitEthernet0/3\n switchport mode access\n"
                   "ip dhcp snooping vlan 10,20\nip dhcp snooping vlan 30\n")
        drift = dep.find_drift(running, dep.key_expectations(pushed))
        self.assertEqual(drift, ["interface gigabitethernet0/1 -> channel-group 1 mode active",
                                 "interface gigabitethernet0/3 -> switchport access vlan 20"])

    def test_interface_range_and_ipv6_case(self):
        """Mở rộng interface range và không phân biệt chữ hoa của địa chỉ IPv6."""
        pushed = ["interface range GigabitEthernet1/2 - 3", " switchport access vlan 999",
                  "interface Vlan10", " ipv6 address 2001:db8:1:10::2/64"]
        running = ("interface GigabitEthernet1/2\n switchport access vlan 999\ninterface GigabitEthernet1/3\n"
                   " switchport access vlan 999\ninterface Vlan10\n ipv6 address 2001:DB8:1:10::2/64\n")
        self.assertEqual(dep.find_drift(running, dep.key_expectations(pushed)), [])

    def test_layer_security_never_pushes_base_routing(self):
        """--layer security chỉ lấy lớp TV3 (Paste_Ready hoặc thư mục --security-dir), không đụng routing TV1/TV2."""
        with tempfile.TemporaryDirectory() as tmp:
            paste, lab = Path(tmp) / "p", Path(tmp) / "lab"
            paste.mkdir(), lab.mkdir()
            for name in ("R.txt", "R_1_base_routing.txt", "R_2_security.txt"):
                (paste / name).write_text("x\n", encoding="utf-8")
            (lab / "R.cfg").write_text("x\n", encoding="utf-8")
            self.assertEqual([p.name for p in dep.default_files("R", paste)], ["R.txt", "R_1_base_routing.txt", "R_2_security.txt"])
            self.assertEqual([p.name for p in dep.default_files("R", paste, "security")], ["R_2_security.txt"])
            self.assertEqual(dep.default_files("R", paste, "security", lab), [lab / "R.cfg"])
            self.assertEqual([p.name for p in dep.default_files("R", paste, "base")], ["R.txt", "R_1_base_routing.txt"])

    def test_render_off_writes_only_to_out_dir(self):
        """render_security --off ... --out sinh bản tạm cho lab cũ, không sửa overlay chuẩn trong repo."""
        script = Path(security.__file__)
        before = (security.OUTPUT_DIR / "HANOI-RND-RTR01.cfg").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            run = subprocess.run([sys.executable, str(script), "--off", "ipv6_fhs,t5", "--out", tmp],
                                 cwd=script.parent, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(run.returncode, 0, run.stderr)
            hanoi = (Path(tmp) / "HANOI-RND-RTR01.cfg").read_text(encoding="utf-8")
            acc = (Path(tmp) / "HCMC-ACC-SW01.cfg").read_text(encoding="utf-8")
        self.assertNotIn("Tunnel3", hanoi)
        self.assertIn("M3-COPP", hanoi)
        self.assertNotIn("raguard", acc)
        self.assertEqual(before, (security.OUTPUT_DIR / "HANOI-RND-RTR01.cfg").read_text(encoding="utf-8"))
        bad = subprocess.run([sys.executable, str(script), "--off", "t5"], cwd=script.parent, capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)

    def test_delta_inserts_acl_lines_before_final_deny(self):
        """Delta chèn dòng ACL mới bằng số thứ tự sau resequence (không xóa ACL đang gắn), không có exit thừa."""
        base = ("ip access-list extended A\n permit tcp any any eq 22\n deny ip any any log\nexit\n"
                "interface Vlan99\n ip address 10.0.0.1 255.255.255.0\nexit\n")
        target = ("ntp authenticate\nip access-list extended A\n permit tcp any any eq 22\n permit udp any any eq 1812\n"
                  " deny ip any any log\nexit\ninterface Vlan99\n ip address 10.0.0.1 255.255.255.0\nexit\n")
        self.assertEqual(security.delta(base, target).splitlines(),
                         ["ntp authenticate", "ip access-list resequence A 10 10", "ip access-list extended A",
                          " 11 permit udp any any eq 1812", "exit"])
        self.assertEqual(security.delta(base, base), "")
        six = security.acl_insert("ipv6 access-list B", [" permit ipv6 any any"], [" permit udp any any eq 1812", " permit ipv6 any any"])
        self.assertEqual(six[2], " sequence 1 permit udp any any eq 1812")

    def test_drift_blocks_save(self):
        """Không write memory khi còn dòng quan trọng bị thiếu."""
        conn = Mock()
        conn.send_command.return_value = "interface GigabitEthernet0/1\n"
        conn.send_config_set.return_value = ""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.txt"
            path.write_text("interface Gi0/1\n channel-group 1 mode active\n", encoding="utf-8")
            device = app.Device("HCMC-CORE-SW01", "10.1.255.11", role="core-switch")
            with unittest.mock.patch.object(dep, "connect", return_value=conn), \
                    unittest.mock.patch.object(dep, "capture_state", return_value=Path(tmp) / "b.cfg"):
                result = dep.deploy_device(device, Mock(), [path], False, False, True, 40, 5)
        self.assertEqual(result.status, app.Status.FAILED_OTHER)
        conn.save_config.assert_not_called()
        self.assertEqual(len(result.drift), 1)


class EvidenceTests(unittest.TestCase):
    def test_plan_is_valid_and_show_only(self):
        """Kế hoạch thu evidence chỉ chứa lệnh show/ping và thiết bị có trong inventory."""
        items = ev.load_plan()
        hosts = {d.hostname for d in app.load_inventory(app.DEFAULT_INVENTORY)}
        self.assertTrue(items)
        self.assertTrue(all(i.host in hosts for i in items))
        self.assertTrue(all(i.command.startswith(("show", "ping", "traceroute")) for i in items))

    def test_rejects_config_commands(self):
        """Từ chối kế hoạch có lệnh cấu hình."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "p.yaml"
            path.write_text("tests:\n  - {id: XX-01, folder: L2, hosts: [A], command: configure terminal}\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                ev.load_plan(path)

    def test_filename_and_redaction(self):
        """Tên tệp theo chuẩn checklist và che giá trị bí mật."""
        item = ev.EvidenceItem("OS-01", "OSPF", "HCMC-CORE-SW01", "show ip ospf neighbor | include FULL")
        self.assertEqual(item.filename, "OS-01_HCMC-CORE-SW01_show-ip-ospf-neighbor.txt")
        self.assertNotIn("Abc123", ev.redact("username admin secret 9 Abc123"))
        self.assertIn("key size : 2048", ev.redact("Minimum expected Diffie Hellman key size : 2048"))


class SecurityUpgradeTests(unittest.TestCase):
    def setUp(self):
        """Đọc mô hình bảo mật có các cờ nâng cấp."""
        self.model = app.read_mapping(security.MODEL_PATH)
        self.devices = {d.hostname: d for d in app.load_inventory(app.DEFAULT_INVENTORY)}

    def test_radius_keeps_console_local_and_no_secret(self):
        """RADIUS có local dự phòng, console luôn local, khóa chỉ là chỗ trống gõ tay."""
        text = security.render_device(self.devices["HCMC-EDGE-RTR01"], self.model)
        self.assertIn("aaa authentication login default group TVI-RADIUS local", text)
        self.assertIn("aaa authentication login CONSOLE local", text)
        self.assertIn(" login authentication CONSOLE", text)
        self.assertIn("<RADIUS_KEY>", text)
        self.assertIn("ip radius source-interface Vlan99", security.render_device(self.devices["HCMC-ACC-SW01"], self.model))

    def test_features_off_restores_previous_output(self):
        """Tắt hết cờ thì không sinh dòng nâng cấp nào."""
        model = copy.deepcopy(self.model)
        model["features"] = {}
        text = security.render_device(self.devices["HCMC-EDGE-RTR01"], model)
        for marker in ("TVI-RADIUS", "M3-COPP", "M3-WAN-ANTISPOOF", "ntp authenticate", "raguard"):
            self.assertNotIn(marker, text)
        self.assertIn("aaa authentication login default local", text)

    def test_copp_never_drops_routing_and_antispoof_keeps_testnets(self):
        """Lớp định tuyến/VPN chỉ đo; ACL chống giả mạo không chặn dải TEST-NET dùng làm Internet."""
        lines = security.control_plane(self.model)
        routing = lines.index(" class M3-COPP-ROUTING")
        self.assertIn("exceed-action transmit", lines[routing + 1])
        acl = security.wan_antispoof(self.model["routers"]["HCMC-EDGE-RTR01"], self.model)
        self.assertFalse(any(net in line for line in acl for net in ("192.0.2.", "198.51.100.", "203.0.113.")))
        self.assertEqual(acl[-3:], ["interface GigabitEthernet0/0", " ip access-group M3-WAN-ANTISPOOF in", "exit"])

    def test_ipv6_fhs_on_access_ports_only_host_role(self):
        """Cổng máy trạm dùng RA Guard vai trò host; uplink tin cậy dùng vai trò router."""
        lines = security.layer2(self.model["switches"]["HCMC-ACC-SW01"], self.model["sites"]["HCMC"], "HCMC-ACC-SW01", self.model)
        text = "\n".join(lines)
        self.assertIn("interface GigabitEthernet0/0\n ip dhcp snooping trust\n ip arp inspection trust\n ipv6 nd raguard attach-policy M3-RA-ROUTER", text)
        self.assertIn("ipv6 dhcp guard attach-policy M3-DHCP6-CLIENT", text)

    def test_radius_reply_path_in_server_acl(self):
        """ACL VLAN máy chủ cho phép phản hồi RADIUS về thiết bị các site."""
        rules = security.server_acl(self.model["sites"]["HCMC"], self.model)
        self.assertIn("permit udp host 10.1.160.10 eq 1812 10.2.0.0 0.0.255.255", rules)

    def test_zbf_allows_bfd_with_isp(self):
        """ZBF self mở BFD control từ ISP và echo do router tự phản xạ (TV2 task 7)."""
        rules = security.edge_security(self.model["routers"]["HANOI-RND-RTR01"], self.model)
        self.assertIn(" permit udp host 203.0.113.5 host 203.0.113.6 eq 3784", rules)
        self.assertIn(" permit udp host 198.51.100.6 host 198.51.100.6 eq 3785", rules)

    def test_t5_tunnel_is_zoned_and_ipsec_allowed(self):
        """Tunnel3 (T5) thuộc zone INSIDE và IKE/ESP giữa Hà Nội - Đà Nẵng được mở ở cả hai đầu."""
        hanoi = security.render_device(self.devices["HANOI-RND-RTR01"], self.model)
        danang = security.render_device(self.devices["DANANG-LOG-RTR01"], self.model)
        self.assertIn("interface Tunnel3\n zone-member security INSIDE", hanoi)
        self.assertIn("permit esp host 203.0.113.10 host 203.0.113.6", hanoi)
        self.assertIn("permit esp host 203.0.113.6 host 203.0.113.10", danang)
        self.assertNotIn("Tunnel3", security.render_device(self.devices["HCMC-EDGE-RTR01"], self.model))
        model = copy.deepcopy(self.model)
        model["features"]["t5"] = False
        self.assertNotIn("Tunnel3", security.render_device(self.devices["HANOI-RND-RTR01"], model))

    def test_overlay_keeps_tv1_dhcp_bfd_hsrp_track(self):
        """Overlay TV3 nạp sau TV1 nên không được gỡ DHCP fix, BFD, timer OSPF hay HSRP track (TV1 task 3, 7, 8)."""
        undo = ("no ip dhcp relay information", "no ip dhcp snooping information option allow-untrusted", "no bfd",
                "ospf hello-interval", "ospf dead-interval", "no track", "no standby")
        for host in self.model["switches"]:
            text = security.render_device(self.devices[host], self.model)
            self.assertFalse([line for line in text.splitlines() if line.strip().startswith(undo)], host)

    def test_switch_acls_only_on_user_svis(self):
        """ACL của TV3 chỉ gắn trên SVI người dùng; cổng routed và Vlan900 (đường BFD/OSPF) không bị lọc."""
        for host in self.model["switches"]:
            current = None
            for line in security.render_device(self.devices[host], self.model).splitlines():
                if line.startswith("interface "):
                    current = line.split()[1]
                elif line.startswith(" ip access-group") or line.startswith(" ipv6 traffic-filter"):
                    self.assertRegex(current, r"^Vlan\d{2}$", f"{host} {current}")

    def test_repo_has_no_real_secret(self):
        """Không có mật khẩu/khóa thật trong cấu hình và tài liệu."""
        self.assertEqual(secret_scan.scan(), [])


class ProbeUpgradeTests(unittest.TestCase):
    def test_report_loss_and_jitter(self):
        """Tính tỉ lệ mất gói từ số gửi và số nhận duy nhất."""
        report = probe.build_report("voice", {"packets": 200, "payload_mbps": 0.064}, {"unique_packets": 199, "arrival_jitter_ms": 1.2})
        self.assertEqual(report["loss_percent"], 0.5)
        self.assertEqual(report["jitter_ms"], 1.2)

    def test_dscp_ef_sets_tos_184(self):
        """EF (46) được ghi vào byte TOS là 184."""
        sock = Mock()
        probe.set_dscp(sock, socket.AF_INET, "ef")
        sock.setsockopt.assert_called_once_with(socket.IPPROTO_IP, socket.IP_TOS, 184)


class SimulatorTests(unittest.TestCase):
    def test_floating_static_with_track(self):
        """Route tĩnh dạng '<intf> <nh> <AD> track N' giữ đúng next-hop và AD, không lấy số track làm next-hop."""
        import offline_ping_sim as sim
        dev = sim.Dev("R")
        sim.parse(dev, "ip route 0.0.0.0 0.0.0.0 Gi0/0 203.0.113.1 250 track 101\n"
                       "ip route 203.0.113.10 255.255.255.255 Gi0/0 203.0.113.5\nip route 10.2.0.0 255.255.0.0 Null0\n")
        stub = types.SimpleNamespace(devs={"R": dev}, connected=lambda d: [], up=lambda d, n: True)
        routes = {str(r[0]): r for r in sim.Net.build_rib(stub)["R"]}
        self.assertEqual(routes["0.0.0.0/0"][1:5], (250, 0, "203.0.113.1", "GigabitEthernet0/0"))
        self.assertEqual(routes["203.0.113.10/32"][1:4], (1, 0, "203.0.113.5"))
        self.assertEqual(routes["10.2.0.0/16"][4], "Null0")


if __name__ == "__main__":
    unittest.main()
