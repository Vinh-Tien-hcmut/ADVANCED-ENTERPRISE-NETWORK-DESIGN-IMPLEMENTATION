"""Kiểm tra generator routing của TV2 (Tools/tv2_routing_generator.py)."""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools"))

import tv2_routing_generator as gen  # noqa: E402


def render_all(include_t5=True):
    """Sinh cấu hình cả 4 router biên."""
    topo = gen.build_topology(include_t5=include_t5)
    return {r.hostname: gen.render_router(topo, r, gen.PSK_PLACEHOLDER, None) for r in topo.routers}


class TestTv2Generator(unittest.TestCase):
    def setUp(self):
        """Sinh cấu hình một lần cho mỗi test."""
        self.cfg = render_all()

    def test_no_real_psk_in_output(self):
        """Không có PSK thật, chỉ có dòng NHAP TAY."""
        for host, text in self.cfg.items():
            for line in text.splitlines():
                if "isakmp key" in line:
                    self.assertTrue(line.startswith("!"), f"{host}: PSK thật: {line}")
                    self.assertIn("<PSK_CHUNG_CUA_LAB>", line)

    def test_site_prefix_uses_network_not_aggregate(self):
        """Prefix /16 của site quảng bá bằng network, không dùng aggregate."""
        for host, text in self.cfg.items():
            self.assertNotIn("aggregate-address", text, host)
            self.assertRegex(text, r"\n  network 10\.\d\.0\.0 mask 255\.255\.0\.0\n", host)

    def test_t5_only_accepts_peer_site(self):
        """T5 chỉ nhận prefix của site đầu kia, chống vòng lặp."""
        han = self.cfg["HANOI-RND-RTR01"]
        dad = self.cfg["DANANG-LOG-RTR01"]
        self.assertIn("ip prefix-list SITE3_ONLY seq 5 permit 10.3.0.0/16", han)
        self.assertIn("ip prefix-list SITE2_ONLY seq 5 permit 10.2.0.0/16", dad)
        self.assertIn("route-map RM_T5_IN in", han)
        self.assertIn("route-map RM_T5_IN in", dad)
        block = han.split("route-map RM_T5_IN permit 10", 1)[1].split("route-map", 1)[0]
        self.assertIn("set local-preference 250", block)  # cao hơn T1/T2 (200): Hà Nội <-> Đà Nẵng đi thẳng T5

    def test_ipv6_matches_ip_schema(self):
        """IPv6 loopback và tunnel khớp IP_Schema."""
        han = self.cfg["HANOI-RND-RTR01"]
        self.assertIn(" ipv6 address 2001:db8:2:ff::1/128", han)
        self.assertNotIn(":ffff::", han)
        self.assertNotIn("2001:db8:fe:", han)
        self.assertIn(" ipv6 address 2001:db8:0:1::8/127", han)  # T5 phía Hà Nội

    def test_wan_has_bfd(self):
        """Mọi cổng WAN có bfd interval."""
        for host, text in self.cfg.items():
            wans = re.findall(r"interface (Gi\d/\d)\n description WAN[^\n]*\n[^\n]*\n([^\n]*)", text)
            self.assertTrue(wans, host)
            for iface, line in wans:
                self.assertIn("bfd interval", line, f"{host} {iface}")

    def test_no_t5_flag_removes_tunnel3(self):
        """Cờ --no-t5 bỏ hẳn Tunnel3 và route-map T5."""
        cfg = render_all(include_t5=False)
        self.assertNotIn("Tunnel3", cfg["HANOI-RND-RTR01"])
        self.assertNotIn("RM_T5_IN", cfg["DANANG-LOG-RTR01"])


if __name__ == "__main__":
    unittest.main()
