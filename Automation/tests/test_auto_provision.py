"""Kiểm thử hành vi ngoại tuyến; phiên SSH giả lập không chứng minh kết quả lab."""
import ast
import contextlib
import io
import ipaddress
import logging
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import auto_provision as app
import render_security as security
import traffic_probe as probe


class ProvisionTests(unittest.TestCase):
    def setUp(self):
        """Chuẩn bị dữ liệu cấu hình và thư mục đầu ra riêng cho kiểm thử."""
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.devices = app.load_inventory(app.DEFAULT_INVENTORY)
        self.payload = app.load_payload(app.DEFAULT_PAYLOAD)
        self.device = next(d for d in self.devices if d.role == 'core-switch')
        self.creds = app.Credentials('test-user', 'TEST_SENTINEL_VALUE', 'TEST_ENABLE_SENTINEL')
        handler = logging.NullHandler()
        app.LOGGER.addHandler(handler)
        self.addCleanup(app.LOGGER.removeHandler, handler)

    def connection(self, compliant=False):
        """Tạo phiên IOS giả lập có trạng thái đọc lại và theo dõi thao tác lưu độc lập."""
        conn = Mock()
        conn.running = ''
        conn.vlans = {}
        if compliant:
            conn.running = '\n'.join(app.build_baseline_lines(self.device, self.payload))
            conn.vlans = {v.id: v.name for v in self.payload.vlans}

        def show(command):
            """Trả trạng thái vận hành giả lập cho các lệnh show trong kiểm thử."""
            if command == 'show running-config':
                return conn.running
            if command == 'show vlan brief':
                return '\n'.join(f'{vid} {name} active Gi0/1' for vid, name in conn.vlans.items())
            return 'GigabitEthernet0/0 10.1.254.1 YES manual up up'

        def configure(commands, **kwargs):
            """Áp dụng lệnh toàn cục và VLAN giả lập độc lập với bộ lập kế hoạch."""
            vlan = None
            for line in commands:
                if line.startswith('vlan '):
                    vlan = int(line.split()[1])
                elif line.startswith('name '):
                    conn.vlans[vlan] = line.split()[1]
                elif line != 'exit':
                    conn.running += '\n' + line
            return 'configuration accepted'

        conn.send_command.side_effect = show
        conn.send_config_set.side_effect = configure
        conn.save_config.return_value = '[OK]'
        return conn

    def process(self, conn, **options):
        """Chạy một thiết bị với sao lưu thật và kết nối SSH giả lập."""
        defaults = dict(mode='all', dry_run=False, timeout=1)
        defaults.update(options)
        with patch.object(app, 'connect', return_value=conn), patch.object(app, 'BACKUP_DIR', self.root):
            # Thư mục mặc định của build_backup_path được gắn khi import nên cần ghi đè rõ ràng.
            original = app.build_backup_path
            with patch.object(app, 'build_backup_path', side_effect=lambda name: original(name, self.root)):
                return app.process_device(self.device, self.creds, self.payload, **defaults)

    def test_input_files_and_scope(self):
        """Đọc đủ mười một thiết bị, từ chối tên không tồn tại và giao phạm vi rỗng."""
        self.assertEqual(len(self.devices), 11)
        with self.assertRaises(ValueError):
            app.select_devices(self.devices, ['typo'], [])
        with self.assertRaises(ValueError):
            app.select_devices(self.devices, [self.device.hostname], ['edge-router'])

    def test_inventory_rejects_unsafe_values(self):
        """Từ chối đường dẫn vượt thư mục, IP trùng và cổng SSH kiểu boolean."""
        for devices in ([app.Device('../escape', '10.0.0.1')], [app.Device('a', '10.0.0.1', port=True)],
                        [app.Device('a', 1234)], [app.Device('a', True)],
                        [app.Device('a', '10.0.0.1'), app.Device('b', '10.0.0.1')]):
            with self.subTest(devices=devices), self.assertRaises(ValueError):
                app.validate_inventory(devices)

    def test_payload_rejects_injection_and_duplicates(self):
        """Từ chối chèn lệnh, mã VLAN trùng và VLAN dành riêng trong dữ liệu đầu vào."""
        for value in ('baseline: {domain_name: "tvi.lab\\nreload"}',
                      'vlans: [{id: 1002, name: X}]',
                      'vlans: [{id: 10, name: X}]\nvlans_extended: [{id: 10, name: Y}]',
                      'baseline: {aaa: {new_model: "true"}}',
                      'baseline: {ntp_servers: [123]}',
                      'vlans: [{id: 10, name: "bad name"}]'):
            path = self.root / 'invalid.yaml'
            path.write_text(value, encoding='utf-8')
            with self.subTest(value=value), self.assertRaises(ValueError):
                app.load_payload(path)

    def test_ios_normalization_and_exact_banner(self):
        """Chấp nhận cách viết tương đương của IOS nhưng không khớp một phần MOTD."""
        running = 'ip domain-name tvi.lab\nlogging 10.1.160.10\nbanner motd ^C\nHello TVI\n^C\n'
        desired = ['ip domain name tvi.lab', 'logging host 10.1.160.10', 'logging trap informational', 'banner motd ^Hello TVI^']
        self.assertEqual(app.find_missing_lines(running, desired), [])
        self.assertEqual(app.find_missing_lines(running, ['banner motd ^TVI^']), ['banner motd ^TVI^'])
        self.assertEqual(app.find_missing_lines(' description ntp server 10.1.160.10', ['ntp server 10.1.160.10']), ['ntp server 10.1.160.10'])

    def test_hardened_aaa_and_ntp_are_not_drift(self):
        """RADIUS có local dự phòng và NTP có khóa không bị ghi đè thành bản nền yếu hơn."""
        running = 'aaa new-model\naaa authentication login default group TVI-RADIUS local\nntp server 10.1.160.10 key 1\n'
        desired = ['aaa new-model', 'aaa authentication login default local', 'ntp server 10.1.160.10']
        self.assertEqual(app.find_missing_lines(running, desired), [])
        self.assertEqual(app.find_missing_lines('aaa authentication login default group TVI-RADIUS\n', desired[1:2]), desired[1:2])

    def test_vlan_rename_is_required(self):
        """Xem VLAN khác tên hoặc khác chữ hoa thường là chưa đáp ứng cấu hình."""
        self.assertEqual(app.find_missing_vlans({10: 'wrong'}, [app.Vlan(10, 'EXEC_FINANCE')]), [app.Vlan(10, 'EXEC_FINANCE')])

    def test_backup_names_survive_repeated_clock_value(self):
        """Bảo đảm tên sao lưu trước và sau khác nhau ngay cả khi đồng hồ lặp giá trị."""
        with patch.object(app, 'datetime') as clock:
            clock.now.return_value.strftime.return_value = '20261028_120000'
            first = app.build_backup_path('HCMC-CORE-SW01', self.root)
            second = app.build_backup_path('HCMC-CORE-SW01', self.root)
        self.assertNotEqual(first, second)
        # Đề Step 9: <hostname>_<timestamp>_backup.cfg; lần trùng giây thứ hai thêm _2.
        self.assertEqual(first.name, 'HCMC-CORE-SW01_20261028_120000_backup.cfg')
        self.assertEqual(second.name, 'HCMC-CORE-SW01_20261028_120000_2_backup.cfg')

    def test_success_second_run_and_backups(self):
        """Kiểm tra một lần áp dụng, hai bản sao mỗi lượt và không sửa ở lượt thứ hai."""
        conn = self.connection()
        first = self.process(conn)
        self.assertEqual(first.status, app.Status.OK)
        self.assertEqual(len(first.backups), 2)
        for path in first.backups:
            text = path.read_text(encoding='utf-8')
            self.assertIn('show running-config', text)
            self.assertIn('show ip interface brief', text)
        self.assertNotEqual(*first.backups)
        second = self.process(conn)
        self.assertEqual(second.status, app.Status.SKIPPED)
        conn.send_config_set.assert_called_once()
        conn.save_config.assert_called_once()
        self.assertEqual(conn.disconnect.call_count, 2)

    def test_dry_run_never_changes_or_saves(self):
        """Sao lưu hai trạng thái khi chạy thử mà không gửi lệnh cấu hình."""
        conn = self.connection()
        result = self.process(conn, dry_run=True)
        self.assertEqual(result.status, app.Status.DRY_RUN, result.detail)
        self.assertEqual(len(result.backups), 2)
        conn.send_config_set.assert_not_called()
        conn.save_config.assert_not_called()

    def test_backup_mode_is_read_only(self):
        """Chỉ sao lưu một lần, không truy vấn VLAN hoặc ghi cấu hình."""
        conn = self.connection()
        result = self.process(conn, mode='backup')
        self.assertEqual(result.status, app.Status.OK)
        self.assertEqual(len(result.backups), 1)
        conn.send_config_set.assert_not_called()
        self.assertNotIn(unittest.mock.call('show vlan brief'), conn.send_command.call_args_list)

    def test_failed_verification_does_not_save(self):
        """Giữ bằng chứng thay đổi thất bại và không lưu trạng thái chưa đạt yêu cầu."""
        conn = self.connection()
        conn.send_config_set.side_effect = None
        conn.send_config_set.return_value = 'accepted but unchanged'
        result = self.process(conn)
        self.assertEqual(result.status, app.Status.FAILED_OTHER)
        self.assertIn('verification', result.detail)
        conn.save_config.assert_not_called()
        self.assertEqual(len(result.backups), 2)
        self.assertIn('after-failure', result.backups[-1].read_text())
        conn.disconnect.assert_called_once()

    def test_ios_error_stops_before_save(self):
        """Phát hiện lỗi cú pháp IOS để tránh báo thành công sai."""
        conn = self.connection()
        conn.send_config_set.side_effect = None
        conn.send_config_set.return_value = '% Invalid input detected at marker'
        result = self.process(conn)
        self.assertEqual(result.status, app.Status.FAILED_OTHER)
        conn.save_config.assert_not_called()

    def test_ios_authorization_and_command_rejection_never_save(self):
        """Không báo OK hoặc lưu startup khi IOS từ chối quyền hay lệnh cấu hình."""
        for output in ('% Authorization failed.', '% Command rejected: unsupported operation',
                       '% Unrecognized command', '% Unknown command', '% Failure applying configuration'):
            with self.subTest(output=output):
                conn = self.connection()
                conn.send_config_set.side_effect = None
                conn.send_config_set.return_value = output
                result = self.process(conn)
                self.assertEqual(result.status, app.Status.FAILED_OTHER)
                conn.save_config.assert_not_called()
                self.assertEqual(len(result.backups), 2)

    def test_connect_failures_continue_and_never_leak_credentials(self):
        """Tiếp tục sau lỗi xác thực hoặc hết thời gian chờ và không ghi bí mật vào nhật ký."""
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        app.LOGGER.addHandler(handler)
        self.addCleanup(app.LOGGER.removeHandler, handler)
        good = self.connection(compliant=True)
        with patch.object(app, 'connect', side_effect=[app.NetmikoAuthenticationException(self.creds.password), app.NetmikoTimeoutException(self.creds.enable_secret), good]), patch.object(app, 'capture_state', return_value=self.root / 'capture.cfg'):
            results = app.run_all([self.device] * 3, self.creds, self.payload, 'all', False, 1)
        self.assertEqual([r.status for r in results], [app.Status.FAILED_AUTH, app.Status.FAILED_TIMEOUT, app.Status.SKIPPED])
        self.assertNotIn(self.creds.password, stream.getvalue() + repr(self.creds))
        self.assertNotIn(self.creds.enable_secret, stream.getvalue() + repr(self.creds))

    def test_host_key_rejection_is_not_reported_as_timeout(self):
        """Khóa SSH lạ hoặc đổi sau khi dựng lại lab báo hướng dẫn known_hosts, không báo nhầm là timeout."""
        rejects = [app.NetmikoTimeoutException("\nA paramiko SSHException occurred during connection creation:\n\nServer '10.1.252.21' not found in known_hosts\n"),
                   app.NetmikoTimeoutException("Host key for server '10.1.252.21' does not match: got 'AAA', expected 'BBB'")]
        with patch.object(app, 'connect', side_effect=rejects):
            results = app.run_all([self.device] * 2, self.creds, self.payload, 'all', False, 1)
        for result in results:
            self.assertEqual(result.status, app.Status.FAILED_OTHER)
            self.assertIn('known_hosts', result.detail)

    def test_backup_names_unique_across_worker_threads(self):
        """Nhiều luồng --workers cùng xin tên sao lưu trong một giây vẫn nhận tên khác nhau."""
        from concurrent.futures import ThreadPoolExecutor
        with patch.object(app, 'datetime') as clock:
            clock.now.return_value.strftime.return_value = '20261028_120000'
            with ThreadPoolExecutor(max_workers=8) as pool:
                paths = list(pool.map(lambda _: app.build_backup_path('HCMC-CORE-SW01', self.root), range(64)))
        self.assertEqual(len(set(paths)), 64)

    def test_enable_failure_disconnects(self):
        """Đóng phiên SSH đã mở khi nâng đặc quyền thất bại."""
        conn = Mock()
        conn.check_enable_mode.return_value = False
        conn.enable.side_effect = RuntimeError('enable failed')
        with patch.object(app, 'ConnectHandler', return_value=conn), self.assertRaises(RuntimeError):
            app.connect(self.device, self.creds)
        conn.disconnect.assert_called_once()

    def test_router_skips_vlan_cli_and_strict_host_keys(self):
        """Không truy vấn VLAN trên router và bắt buộc xác minh khóa máy chủ SSH."""
        router, conn = self.devices[0], Mock()
        app.plan_changes(conn, router, self.payload, '')
        conn.send_command.assert_not_called()
        with patch.object(app, 'ConnectHandler', return_value=conn) as factory:
            app.connect(router, self.creds)
        self.assertTrue(factory.call_args.kwargs['ssh_strict'])
        self.assertTrue(factory.call_args.kwargs['system_host_keys'])
        self.assertGreaterEqual(factory.call_args.kwargs['read_timeout_override'], 30)

    def test_parallel_result_order_and_exit_status(self):
        """Giữ thứ tự thiết bị và chuyển lỗi thiết bị thành mã thoát thất bại."""
        with patch.object(app, 'process_device', side_effect=lambda d, *args: app.DeviceResult(d.hostname, app.Status.OK)):
            results = app.run_all(self.devices, self.creds, self.payload, 'backup', False, 1, workers=3)
        self.assertEqual([r.hostname for r in results], [d.hostname for d in self.devices])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(app.print_summary(results), 0)
            self.assertEqual(app.print_summary([app.DeviceResult('bad', app.Status.FAILED_AUTH)]), 1)

    def test_all_function_docstrings_are_one_line(self):
        """Yêu cầu mọi hàm Python có docstring ngắn gọn trên một dòng."""
        for path in sorted(app.BASE_DIR.rglob('*.py')):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    docstring = ast.get_docstring(node)
                    self.assertTrue(docstring, f'{path.name}:{node.name}')
                    self.assertNotIn('\n', docstring)


class SecurityTests(unittest.TestCase):
    def setUp(self):
        """Đọc mô hình không chứa bí mật để kiểm tra chính sách được sinh."""
        self.model = app.read_mapping(security.MODEL_PATH)

    def test_subnets_match_existing_topology(self):
        """Đối chiếu mọi tiền tố SVI với kế hoạch mạng gốc của từng thiết bị."""
        devices = app.load_inventory(app.DEFAULT_INVENTORY)
        for device in devices:
            if device.role not in ('core-switch', 'branch-l3-switch'):
                continue
            source = next(p for p in (app.BASE_DIR.parent / 'Configurations').glob('Generated/*_Startup_Configs/*.cfg') if p.stem == device.hostname)
            text = source.read_text(encoding='utf-8')
            for vlan, cidr in self.model['sites'][device.site]['subnets'].items():
                match = re.search(rf'(?m)^interface Vlan{vlan}\n((?:[ \t].*\n|!.*\n)*)', text)
                self.assertIsNotNone(match, f'{device.hostname}: missing Vlan{vlan}')
                address = re.search(r'(?m)^ ip address (\S+) (\S+)$', match[1])
                self.assertIsNotNone(address, f'{device.hostname}: missing IPv4 on Vlan{vlan}')
                self.assertEqual(ipaddress.IPv4Interface(f'{address[1]}/{address[2]}').network,
                                 ipaddress.IPv4Network(cidr), f'{device.hostname}: Vlan{vlan}')
                site_id = self.model['sites'][device.site]['id']
                address6 = re.search(r'(?m)^ ipv6 address (\S+)$', match[1])
                self.assertIsNotNone(address6, f'{device.hostname}: missing IPv6 on Vlan{vlan}')
                self.assertEqual(ipaddress.IPv6Interface(address6[1]).network,
                                 ipaddress.IPv6Network(f'2001:db8:{site_id}:{vlan}::/64'))

    def test_overlay_boundaries(self):
        """Yêu cầu chính sách cho cả hai họ địa chỉ và không tin cậy cổng máy trạm."""
        for device in app.load_inventory(app.DEFAULT_INVENTORY):
            text = security.render_device(device, self.model)
            self.assertIn('ipv6 access-class ACL-MGMT-VTY6 in', text)
            if device.role in ('core-switch', 'branch-l3-switch'):
                self.assertIn('ip access-group M3-V50-4 in', text)
                self.assertIn('ipv6 traffic-filter M3-V50-6 in', text)
                self.assertIn('deny ipv6 any any log', text)
            if 'router' in device.role:
                self.assertIn('priority percent 30', text)
                self.assertIn('match dscp af31', text)
                self.assertIn('zone-member security OUTSIDE', text)
                self.assertIn('ipv6 traffic-filter M3-WAN6-CLOSED out', text)
            self.assertNotIn('permit gre', text)
            self.assertNotIn('ip nat ', text)
            self.assertNotIn('M3-NAT', text)
            self.assertNotIn('M3-PAT-', text)

    def test_guest_iot_and_finance_restrictions(self):
        """Kiểm tra ngoại lệ dịch vụ đứng trước luật chặn mạng riêng và luật chặn cuối."""
        site = self.model['sites']['HCMC']
        guest = security.client_acl(site, 50, self.model)
        self.assertLess(guest.index('permit udp 10.1.128.0 0.0.1.255 host 10.1.160.10 eq 53'), guest.index('deny ip 10.1.128.0 0.0.1.255 10.0.0.0 0.255.255.255 log'))
        iot = '\n'.join(security.client_acl(site, 40, self.model))
        self.assertIn('host 10.1.160.20 eq 8883', iot)
        self.assertNotIn('permit ip 10.1.64.0 0.0.7.255 any', iot)
        corp = '\n'.join(security.client_acl(site, 20, self.model))
        self.assertNotIn('host 10.1.160.40 eq 443', corp)

    def test_dhcpv6_client_and_relay_reply_paths(self):
        """Giữ đường DHCPv6 qua relay cho mọi VLAN động mà không mở cổng server khác."""
        replies = security.server_acl(self.model['sites']['HCMC'], self.model, True)
        for site in self.model['sites'].values():
            for vlan in site['subnets']:
                if vlan in (90, 99):
                    continue
                source = f"2001:db8:{site['id']}:{vlan}::/64"
                rules = security.client_acl(site, vlan, self.model, True)
                self.assertIn(f'permit udp {source} eq 546 ff02::1:2/128 eq 547', rules)
                self.assertIn(f'permit udp {source} eq 546 host 2001:db8:1:90::10 eq 547', rules)
            destination = f"2001:db8:{site['id']}::/48"
            for port in (546, 547):
                self.assertIn(f'permit udp host 2001:db8:1:90::10 eq 547 {destination} eq {port}', replies)
        self.assertEqual(replies[-1], 'deny ipv6 any any log')
        self.assertNotIn('permit udp any any', replies)

    def test_management_switch_services_keep_admin_restriction(self):
        """Thiết bị VLAN 99 dùng NTP/syslog/RADIUS tới máy chủ hạ tầng nhưng không được SSH ngang hoặc ra Internet."""
        rules = security.client_acl(self.model['sites']['HCMC'], 99, self.model)
        services = [('udp', 123), ('udp', 514)]
        if security.feature(self.model, 'radius'):
            services += [('udp', 1812), ('udp', 1813)]
        for source in ('10.1.252.21', '10.1.252.22'):
            for protocol, port in services:
                self.assertEqual(self.evaluate_v4(rules, protocol, source, '10.1.160.10', destination_port=port), 'permit')
            for destination, port in (('10.2.255.1', 22), ('192.0.2.80', 443), ('10.1.160.40', 443)):
                self.assertEqual(self.evaluate_v4(rules, 'tcp', source, destination, destination_port=port), 'deny')

    def test_lacp_member_trust_matches_channel_and_topology(self):
        """Đồng bộ DAI trust trên Po1 và đúng cổng LACP; cổng người dùng vẫn không trust."""
        for device in app.load_inventory(app.DEFAULT_INVENTORY):
            profile = self.model['switches'].get(device.hostname, {})
            if 'Port-channel1' not in profile.get('trusted', []):
                continue
            startup = next((app.BASE_DIR.parent / 'Configurations').glob(f'Generated/*_Startup_Configs/{device.hostname}.cfg')).read_text(encoding='utf-8')
            text = security.render_device(device, self.model)
            for port in ['Port-channel1'] + profile['trusted_members']:
                # Có thể có thêm dòng IPv6 FHS (raguard/dhcp guard) trước 'exit' khi bật features.ipv6_fhs.
                self.assertIn(f'interface {port}\n ip dhcp snooping trust\n ip arp inspection trust\n', text)
                if port != 'Port-channel1':
                    block = startup.split(f'\ninterface {port}\n', 1)[1].split('\ninterface ', 1)[0]
                    self.assertIn(' channel-group 1 mode active', block)
            for port in profile['access']:
                self.assertNotIn(f'interface {port}\n ip dhcp snooping trust', text)

    def evaluate_v4(self, rules, protocol, source, destination, source_port=40000, destination_port=443, established=False):
        """Đánh giá ACE IPv4 độc lập theo nguyên tắc khớp địa chỉ và cổng đầu tiên."""
        aliases = {'bootpc': 68, 'bootps': 67}

        def address(tokens, value):
            """Đọc biểu thức địa chỉ IOS và đối chiếu địa chỉ gói tin cụ thể."""
            token = tokens.pop(0)
            if token == 'any':
                return True
            if token == 'host':
                return value == tokens.pop(0)
            wildcard = int(ipaddress.IPv4Address(tokens.pop(0)))
            mask = 0xFFFFFFFF ^ wildcard
            return int(ipaddress.IPv4Address(value)) & mask == int(ipaddress.IPv4Address(token)) & mask

        def port(tokens, value):
            """Đọc điều kiện cổng nguồn hoặc đích tùy chọn của IOS."""
            if not tokens or tokens[0] not in ('eq', 'range'):
                return True
            op = tokens.pop(0)
            token = tokens.pop(0)
            first = aliases[token] if token in aliases else int(token)
            return value == first if op == 'eq' else first <= value <= int(tokens.pop(0))

        for rule in rules:
            tokens = rule.split()
            action, kind = tokens.pop(0), tokens.pop(0)
            if kind not in ('ip', protocol):
                continue
            source_match = address(tokens, source)
            source_port_match = port(tokens, source_port)
            destination_match = address(tokens, destination)
            destination_port_match = port(tokens, destination_port)
            if 'echo-reply' in tokens:  # Bộ đánh giá kiểm thử này chỉ cung cấp gói TCP/UDP.
                continue
            flags_match = 'established' not in tokens or established
            if all((source_match, source_port_match, destination_match, destination_port_match, flags_match)):
                return action
        return 'deny'

    def test_packets_follow_first_match_policy(self):
        """Kiểm tra dịch vụ được phép, giả mạo nguồn và truy cập ngang bằng gói tin mẫu."""
        site = self.model['sites']['HCMC']
        packets = [
            (50, 'udp', '0.0.0.0', '255.255.255.255', 68, 67, 'permit'),
            (50, 'udp', '10.1.128.11', '10.1.160.10', 40000, 53, 'permit'),
            (50, 'tcp', '10.1.128.11', '10.1.0.11', 40000, 443, 'deny'),
            (50, 'tcp', '10.1.128.11', '10.2.160.10', 40000, 443, 'deny'),
            (50, 'tcp', '10.1.128.11', '192.0.2.80', 40000, 443, 'permit'),
            (50, 'tcp', '10.1.0.11', '192.0.2.80', 40000, 443, 'deny'),
            (40, 'tcp', '10.1.64.11', '10.1.160.20', 40000, 8883, 'permit'),
            (40, 'tcp', '10.1.64.11', '10.1.160.20', 40000, 80, 'deny'),
            (40, 'tcp', '10.1.64.11', '192.0.2.80', 40000, 443, 'deny'),
            (20, 'tcp', '10.1.16.11', '10.1.160.60', 40000, 443, 'permit'),
            (20, 'tcp', '10.1.16.11', '10.1.160.40', 40000, 443, 'deny'),
            (20, 'tcp', '10.1.16.11', '10.2.16.11', 40000, 443, 'permit'),
            (10, 'tcp', '10.1.0.11', '10.1.160.40', 40000, 443, 'permit'),
            (99, 'tcp', '10.1.252.100', '10.2.255.1', 40000, 22, 'permit'),
            (99, 'tcp', '10.1.252.101', '10.2.255.1', 40000, 22, 'deny'),
        ]
        for vlan, proto, src, dst, sport, dport, expected in packets:
            with self.subTest(vlan=vlan, source=src, destination=dst):
                self.assertEqual(self.evaluate_v4(security.client_acl(site, vlan, self.model), proto, src, dst, sport, dport), expected)

    def test_server_reply_paths(self):
        """Cho phép phản hồi DNS, NTP và DHCP nhưng chặn phiên TCP mới từ máy chủ."""
        rules = security.server_acl(self.model['sites']['HCMC'], self.model)
        for proto, src, dst, sport, dport, ack, expected in [
            ('udp', '10.1.160.10', '10.3.64.11', 53, 40000, False, 'permit'),
            ('udp', '10.1.160.10', '10.2.255.1', 123, 123, False, 'permit'),
            ('udp', '10.1.160.10', '10.2.16.2', 67, 67, False, 'permit'),
            ('udp', '10.1.160.10', '192.0.2.53', 40000, 53, False, 'permit'),
            ('tcp', '10.1.160.10', '192.0.2.80', 40000, 443, False, 'deny'),
            ('tcp', '10.1.160.40', '10.1.0.11', 443, 40000, True, 'permit'),
            ('tcp', '10.1.160.40', '10.1.0.11', 443, 40000, False, 'deny'),
            ('tcp', '10.1.160.40', '10.1.16.11', 443, 40000, True, 'deny'),
        ]:
            with self.subTest(source=src, destination=dst, port=sport, ack=ack):
                self.assertEqual(self.evaluate_v4(rules, proto, src, dst, sport, dport, ack), expected)


class ProbeTests(unittest.TestCase):
    def test_sender_writes_numbered_timestamped_udp(self):
        """Kiểm tra gói đo có số thứ tự, thời gian và kích thước đúng yêu cầu."""
        sock = Mock()
        with patch.object(probe.time, 'monotonic', side_effect=[0, 0, 0, 0, 2, 2]), patch.object(probe.time, 'time_ns', return_value=1234):
            result = probe.send_probe(sock, '127.0.0.1', 16384, 1, 1, 160)
        packet, target = sock.sendto.call_args.args
        self.assertEqual(len(packet), 160)
        self.assertEqual(probe.HEADER.unpack_from(packet), (0, 1234))
        self.assertEqual(target, ('127.0.0.1', 16384))
        self.assertEqual(result['packets'], 1)

    def test_receiver_counts_gaps_duplicates_and_foreign_sender(self):
        """Đếm thiếu gói và gói trùng mà không gộp hai nguồn gửi độc lập."""
        sock = Mock()
        sock.recvfrom.side_effect = [
            (probe.HEADER.pack(0, 1000), ('127.0.0.1', 10000)),
            (probe.HEADER.pack(2, 1000), ('127.0.0.1', 10000)),
            (probe.HEADER.pack(2, 1000), ('127.0.0.1', 10000)),
            (probe.HEADER.pack(1, 1000), ('127.0.0.1', 10001)),
        ]
        with patch.object(probe.time, 'monotonic', side_effect=[0, 0, 0.1, 0.2, 0.3, 2, 2]), patch.object(probe.time, 'time_ns', return_value=2000):
            result = probe.receive_probe(sock, '127.0.0.1', 16384, 1)
        self.assertEqual(result['unique_packets'], 2)
        self.assertEqual(result['internal_missing'], 1)
        self.assertEqual(result['duplicates'], 1)
        self.assertEqual(result['foreign_packets'], 1)
        self.assertEqual(result['arrival_jitter_ms'], 0)


if __name__ == '__main__':
    unittest.main()
