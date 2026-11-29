# Checklist thu bằng chứng (62 test của `Verification_Matrix.xlsx`: 48 gốc + 14 nâng cấp)

Dò theo bảng, chụp hoặc copy output, đặt đúng tên rồi đánh dấu trạng thái.

**Quy ước tên:** `<ID>_<hostname>_<nội-dung>.txt` (hoặc `.png`), lưu vào đúng thư mục.
Mỗi file **một thiết bị, một lệnh**, phải thấy **dấu nhắc có hostname + lệnh + kết quả**.

**Mẹo chụp gọn**
- Cisco: gõ `terminal length 0` trước lệnh `show` (output không bị `--More--`).
- VPCS: gõ `set pcname <TÊN-PC>` để dấu nhắc có tên máy; muốn màn hình sạch thì đóng rồi mở lại console.
- Ưu tiên `.txt` (copy đúng đoạn từ dòng lệnh tới hết output).

**Trạng thái:** ✅ đã chạy được trên lab, chỉ cần chụp lại · ⏳ chưa làm · 🔒 làm sau khi dán file `_2_security` · ⛔ cần dựng thêm (ghi rõ) · N-A không áp dụng (ghi lý do)

**Nền tảng:** lab đã chuyển sang EVE-NG Community Edition (bản Pro chưa license chỉ cho 7 node chạy cùng lúc). VM CE 8 GB RAM; node đã hạ RAM (vIOS 512 MB, vIOS-L2 768 MB, Ubuntu 1 GB/1 CPU) nên bật được cả 26 node. Start theo đợt (router → switch HCMC → switch chi nhánh → server/PC), kiểm tra `free -h` còn > 1 GB trước mỗi đợt. Cột *Bật* bên dưới chỉ còn là gợi ý nhóm test.

---

## Thứ tự chạy theo đợt (gom các test cùng nhóm node để đỡ bật/tắt)

| Đợt | Bật | Test |
|---|---|---|
| 0 | Không cần lab | AU-05 (đã xong) |
| 1 · HCMC nội bộ | HCMC-CORE-SW01/02, HCMC-ACC-SW01/02, HCMC-SRV01, PC-HQ-V10/V20/V40/V50 | L2-01..06 (phần HCMC), FH-01, FH-02, FH-03, FH-05, OS-03, SE-01, SE-02, SE-04, SE-05, SE-06 |
| 2 · HCMC biên + Internet | ISPA, ISPB, HCMC-EDGE-RTR01/02, HCMC-CORE-SW01/02, HCMC-ACC-SW01, HCMC-SRV01, PC-HQ-V20 | OS-01, OS-02, OS-05, BG-01, BG-02, BG-07, BG-08, SE-07, SE-08, SE-09, QS-02, FO-01, FO-02 |
| 3 · Liên site (cần RAM VM ≥ 10 GB) | ISPA, ISPB, 4 router biên, HCMC-CORE-SW01, HCMC-ACC-SW01, HCMC-SRV01, HANOI-RND-SW01, DANANG-LOG-SW01, PC-HQ-V20/V30, PC-HAN-V20, PC-DAD-V30/V80 | L2-01/03 (phần chi nhánh), OS-01 (chi nhánh), BG-03..06, FH-04, QS-01, QS-04, FO-03..06 |
| 4 · Cần dựng HCMC-AUTO01 | Như đợt 2 + HCMC-AUTO01 | SE-03 (chiều được phép), QS-03, AU-01..04 |
| 5 · Nâng cấp (sau PR #8 của TV1 + bản sửa BGP của TV2) | Như đợt 3 + HCMC-CORE-SW02, HANOI-RND-SW02, HCMC-AUTO01 | OS-07, OS-08, FH-06, FH-07, BG-09..12, SE-11..14. Thu bằng `python Automation/collect_evidence.py --ids ...` |
| — | — | OS-04: N-A trên switch (ghi version vIOS-L2), chụp phần router nếu muốn |

---

## Evidence/L2/

| ID | File | Bật · lệnh (trên thiết bị nào) | Kỳ vọng | TT |
|---|---|---|---|---|
| L2-01 | `L2-01_<switch>_show-vlan-brief.txt` (7 file, mỗi switch 1 file) | Từng switch: `show vlan brief` | Core HCMC/Hà Nội: 10–99, 900, 998, 999. ACC: không có 900. Đà Nẵng: thêm 41–45, không có 900 | ✅ (png 7/7 switch, chụp lại 29/11: CORE-SW01/02, HANOI-SW01 có 900; ACC-SW01/02, DANANG-SW01 không có 900; Đà Nẵng có 41-45; HANOI-SW01 Gi1/0-1/2 về 999. Phát hiện 2 cổng PC mất VLAN access (ACC-SW02 Gi0/3 PC-HQ-V50, HANOI-SW01 Gi0/3 PC-HAN-V20 nằm VLAN 1), đã sửa và chụp lại 29/11: Gi0/3 về VLAN 50 / 20, xuất lại cấu hình 2 máy (FIX_NOTES #39). Gi0/1 ACC-SW02, Gi0/3 CORE-SW02 hiện VLAN 1 vì đang shutdown (workaround Po1/uplink)) |
| L2-02 | `L2-02_HCMC-CORE-SW01_show-interfaces-trunk.txt`, `L2-02_HCMC-ACC-SW01_show-interfaces-trunk.txt` | `show interfaces trunk` | `trunking`, native **998**; Po1 có 900, trunk xuống access không có 900 | ✅ (png CORE-SW01, ACC-SW01: native 998, Gi0/1 forwarding none = Alternate. HANOI-SW01 sau khi sửa (png 29/11): Po1 trunking, native 998, allowed + forwarding 10-99, 900. Hình `..._before-fix` giữ cho FIX_NOTES #16) |
| L2-03 | `L2-03_HCMC-CORE-SW01_show-etherchannel-summary.txt`, `L2-03_HANOI-RND-SW01_show-etherchannel-summary.txt` | `show etherchannel summary` | `Po1(SU)`, 2 cổng `(P)` | ✅ |
| L2-04 | `L2-04_HCMC-CORE-SW01_show-spanning-tree-vlan10.txt`, `L2-04_HCMC-ACC-SW01_show-spanning-tree-vlan10.txt` | `show spanning-tree vlan 10` | CORE-SW01 `This bridge is the root` (4106); ACC: `Gi0/0 Root FWD`, `Gi0/1 Altn BLK` | ✅ |
| L2-05 | `L2-05_PC-HQ-V10_ping-during-failover.txt`, `L2-05_HCMC-ACC-SW01_spanning-tree-after.txt` | Bật CORE-SW01/02, ACC-SW01, PC-HQ-V10. PC: `ping 10.1.0.1 -t`; ACC-SW01: `interface Gi0/0` → `shutdown`; rồi `show spanning-tree vlan 10`; xong `no shutdown` | Ping mất vài gói rồi thông lại; `Gi0/1` thành `Root FWD`. Ghi số gói mất | ✅ (png 17/11, VLAN 20: trước Gi0/0 Root FWD / Gi0/1 Altn BLK; sau Gi0/1 Root FWD; ping 16/16 **không mất gói** nhờ Rapid PVST+ đưa cổng Alternate lên ngay) |
| L2-06 | `L2-06_HCMC-CORE-SW01_show-interfaces-status.txt` (+1 switch chi nhánh) | `show interfaces status` | Cổng không dùng: `disabled`, VLAN `999` | ✅ (png CORE-SW01; ACC-SW01 chụp lại 29/11: Gi1/2-1/3 `disabled` VLAN 999, running-config có `switchport access vlan 999` + `shutdown`) |

## Evidence/FHRP_DHCP/

| ID | File | Bật · lệnh | Kỳ vọng | TT |
|---|---|---|---|---|
| FH-01 | `FH-01_HCMC-CORE-SW01_show-standby-brief.txt`, `FH-01_HCMC-CORE-SW02_show-standby-brief.txt` | `show standby brief` | SW01 `Active` pri 110 + `P`; SW02 `Standby` 100 | ✅ (SW01) |
| FH-02 | `FH-02_PC-HQ-V10_ping-vip-failover.txt`, `FH-02_HCMC-CORE-SW02_show-standby-brief.txt` | PC: `ping 10.1.0.1 -t`; CORE-SW01: `interface Vlan10` → `shutdown`; SW02: `show standby brief`; xong `no shutdown` | SW02 thành `Active` sau ≈3 s; SW01 lấy lại sau 30 s (preempt delay) | ✅ (png 17/11: PC-HQ-V20 ping 192.0.2.80 -t, shutdown Vlan20 trên SW01 → mất 3 gói (seq 7-9) rồi thông; ACL chặn ping VIP nên ping Internet); SW02 `Active` pri 100 (png) |
| FH-03 | `FH-03_PC-HQ-V20_ip-dhcp.txt`, `FH-03_HCMC-SRV01_dnsmasq-log.txt` | PC: `ip dhcp`, `show ip`; SRV01: `sudo journalctl -u dnsmasq -n 20 --no-pager` | `DORA`, IP `10.1.16.x`/23, GW `10.1.16.1`, DNS `10.1.160.10`; log có DHCPACK | ✅ (png 17/11: 10.1.17.24, log đủ DISCOVER/OFFER/REQUEST/ACK) |
| FH-04 | `FH-04_PC-HAN-V20_ip-dhcp.txt`, `FH-04_HCMC-SRV01_dnsmasq-log.txt` | Bật ISPA, HCMC-EDGE-RTR01, CORE-SW01, ACC-SW01, SRV01, HANOI-RND-RTR01, HANOI-RND-SW01, PC-HAN-V20. PC: `ip dhcp`, `show ip` | IP `10.2.16.x`/21, GW `10.2.16.1`; log ghi `via 10.2.16.2` | ✅ (png PC `DORA 10.2.21.170`; log SRV01 DHCPOFFER/REQUEST/ACK 10.2.21.170. Ghi chú: khi SW02 chạy cùng thì 2 relay, SW02 snooping nuốt OFFER, FIX_NOTES #17) |
| FH-05 | `FH-05_HCMC-SRV01_nslookup.txt` | SRV01: `nslookup hcmc-core-sw01.tvi.lab 10.1.160.10` và `nslookup 10.1.255.11 10.1.160.10` | Ra `10.1.255.11` và tên PTR tương ứng | ✅ (png: A + AAAA; PTR 10.1.255.11 → hcmc-core-sw01.tvi.lab) |
| FH-06 | `FH-06_HCMC-CORE-SW01_show-track-20.txt`, `FH-06_HANOI-RND-SW01_show-track-20.txt` | `show track 20`; thử: shutdown 2 cổng routed lên router biên → `show standby brief` | `Boolean OR is Up` (object 21/22 Up); shutdown hết cổng routed: track 20 Down, SW01 giảm 20 priority, sang `Standby` (TV1 task 8) | ✅ (png 26-27/11: HCMC + Hà Nội `Boolean OR is Up`; shutdown 2 cổng lên router biên → track Down, CORE-SW01 sang Standby, SW02 Active, `no shutdown` thì quay lại) |
| FH-07 | `FH-07_HCMC-CORE-SW01_show-ip-dhcp-snooping.txt`, `FH-07_HCMC-ACC-SW01_show-ip-dhcp-snooping-binding.txt` | Core **không** gõ `no ip dhcp snooping`; PC VLAN 10 `ip dhcp`; `show ip dhcp snooping`, `show ip dhcp snooping binding` | Snooping bật trên core mà DHCP vẫn relay; binding có IP của PC (TV1 task 3) | ✅ (png 26/11: core `snooping is enabled`, trust Po1/uplink, option 82 allowed; PC VLAN 10 DORA 10.1.1.97; binding ở ACC-SW01. Hình PC tên `fallback`: có lúc phải tắt snooping trên core mới relay được, FIX_NOTES #17/#26) |

## Evidence/OSPF/

| ID | File | Bật · lệnh | Kỳ vọng | TT |
|---|---|---|---|---|
| OS-01 | `OS-01_<thiết bị>_show-ip-ospf-neighbor.txt` (HCMC-EDGE-RTR01, HCMC-CORE-SW01, HANOI-RND-RTR01, DANANG-LOG-SW01) | `show ip ospf neighbor` | Tất cả `FULL/ -` | ✅ (thêm png DANANG-LOG-RTR01 17/11) |
| OS-02 | `OS-02_HCMC-CORE-SW01_show-ip-route-ospf.txt`, `OS-02_HCMC-CORE-SW01_ping-loopbacks.txt` | `show ip route ospf`; `ping 10.1.255.1`, `ping 10.1.255.2`, `ping 10.1.255.12` | Loopback là route `O`; ping 5/5 | ✅ |
| OS-03 | `OS-03_HCMC-CORE-SW01_show-ip-ospf-interface-brief.txt` | `show ip ospf interface brief` | Chỉ Gi0/0, Gi0/1, Vlan900 có neighbor; SVI người dùng có trong danh sách nhưng passive | ✅ (png) |
| OS-04 | `OS-04_HCMC-EDGE-RTR01_show-ipv6-ospf-neighbor.txt` | `show ipv6 ospf neighbor` (chỉ router) | RTR01↔RTR02 qua Gi0/3 `FULL` | ✅ router: EDGE-RTR01↔RTR02 Gi0/3 `FULL/ -`; switch N-A: vIOS-L2 `15.2(4.0.55)E` không có OSPFv3 (png show version) |
| OS-05 | `OS-05_HCMC-CORE-SW01_show-ip-route-default.txt` | `show ip route 0.0.0.0` | `O*E2` qua `10.1.254.1`, metric 10 | ✅ |
| OS-06 | `OS-06_HCMC-CORE-SW01_show-ipv6-route-ospf.txt`, `OS-06_HCMC-EDGE-RTR01_show-ipv6-route-ospf.txt` | `show ipv6 route ospf` | Có prefix IPv6 các site (TV2 task 5, cần image switch mới) | ✅ router: OSPFv3 EDGE-RTR01↔RTR02 FULL Gi0/3, route `O` 2001:DB8:1:FE::4/127, ::6/127, 2001:DB8:1:FF::2/128 (png 29/11); switch N-A: vIOS-L2 `15.2(4.0.55)E` không có OSPFv3 |
| OS-07 | `OS-07_<thiết bị>_show-bfd-neighbors.txt` (HCMC-EDGE-RTR01, HCMC-CORE-SW01, HANOI-RND-RTR01, HANOI-RND-SW01) | `show bfd neighbors` | Phiên `Up` với router/switch láng giềng (TV1 + TV2 task 7) | ✅ (png 26-27/11: EDGE-RTR01, CORE-SW01 (3 phiên, có Gi1/3), HANOI-RND-RTR01 (7 phiên), HANOI-RND-SW01 (Gi0/0 + Gi1/3). SVI không có BFD trên vIOS-L2 → link routed Gi1/3, FIX_NOTES #31) |
| OS-08 | `OS-08_HCMC-CORE-SW01_show-ip-ospf-interface-gigabitethernet0-0.txt`, `OS-08_HCMC-EDGE-RTR01_show-ip-ospf-interface-gigabitethernet0-1.txt` | `show ip ospf interface Gi0/0` (SW) / `Gi0/1` (RTR) | `Hello 10, Dead 40`, có `BFD enabled` (task 7) | ✅ (png 26/11: Hello 10/Dead 40, `BFD enabled` trên Gi0/0 SW, Gi0/1 RTR và Gi1/3 cost 50) |

## Evidence/BGP_WAN/

| ID | File | Bật · lệnh | Kỳ vọng | TT |
|---|---|---|---|---|
| BG-01 | `BG-01_ISPA-RTR01_show-ip-bgp-summary.txt`, `BG-01_HCMC-EDGE-RTR01_show-ip-bgp-summary.txt` | `show ip bgp summary` | Neighbor ISP có số ở cột cuối (nhận default) | ✅ |
| BG-02 | `BG-02_HCMC-EDGE-RTR02_show-ip-bgp.txt` | `show ip bgp` | Route từ RTR01 có `i`, next-hop `10.1.255.1` (next-hop-self) | ✅ |
| BG-03 | `BG-03_HCMC-EDGE-RTR01_show-crypto-isakmp-sa.txt`, `BG-03_HCMC-EDGE-RTR01_show-crypto-ipsec-sa.txt` | `show crypto isakmp sa`; `show crypto ipsec sa \| include peer\|encaps\|decaps` | `QM_IDLE`; encaps/decaps tăng khi ping qua tunnel | ✅ (isakmp) |
| BG-04 | `BG-04_HCMC-EDGE-RTR01_show-ip-int-brief-tunnel.txt` | `show ip interface brief \| include Tunnel` | Tunnel1, Tunnel2 `up up` | ✅ (png) |
| BG-05 | `BG-05_HCMC-EDGE-RTR01_show-ip-bgp.txt`, `BG-05_HANOI-RND-RTR01_show-ip-bgp.txt` | `show ip bgp` | Có 10.1/16, 10.2/16, 10.3/16; best `>` qua tunnel LP 200 | ✅ |
| BG-06 | `BG-06_PC-HQ-V20_ping-PC-HAN-V20.txt`, `BG-06_PC-HQ-V30_ping-PC-DAD-V30.txt`, `BG-06_PC-HQ-V20_trace-PC-HAN-V20.txt` | PC: `ping 10.2.16.11`; `trace 10.2.16.11` | Thông; trace đi qua `10.0.1.x` (tunnel). Chỉ test **cùng VLAN** (khác VLAN bị chặn theo chính sách) | ✅ (png 17/11: ping 5/5 tới 10.2.21.170; trace 10.1.16.2 → 10.1.254.1 → **10.0.1.2 (tunnel)** → 10.2.254.2 → đích, hop cuối Port Unreachable = tới nơi) |
| BG-07 | `BG-07_HCMC-EDGE-RTR01_advertised-to-ISPA.txt` | `show ip bgp neighbors 203.0.113.1 advertised-routes` | Trống: không quảng bá 10.x ra ISP | ✅ (png) |
| BG-08 | `BG-08_PC-HQ-V20_ping-internet.txt`, `BG-08_HCMC-EDGE-RTR01_show-ip-nat-translations.txt` | PC: `ping 192.0.2.80`; RTR01: `show ip nat translations` ngay sau đó | Thông; có dòng `10.1.x → 203.0.113.2` | ✅ (png 17/11: 5/5 + 5 dòng icmp 10.1.17.24 → 203.0.113.2) |
| BG-09 | `BG-09_<RTR>_show-crypto-isakmp-sa-detail.txt` (HCMC-EDGE-RTR01, HANOI-RND-RTR01) | `show crypto isakmp sa detail \| include peer\|DPD\|keepalive` | DPD/keepalive 10/3 (TV2 task 6) | ✅ (png 27/11: SA ACTIVE, cờ D, `crypto isakmp keepalive 10 3 periodic`; Hà Nội có 3 peer) |
| BG-10 | `BG-10_<RTR>_show-track-brief.txt`, `BG-10_<RTR>_show-ip-sla-statistics.txt` (HCMC-EDGE-RTR01, HANOI-RND-RTR01) | `show track brief`; `show ip sla statistics` | Track `Up`, SLA `OK` (TV2 task 8) | ✅ (png 26-27/11: track 201/202 Up, SLA `OK`, 0 failures) |
| BG-11 | `BG-11_<RTR>_show-interfaces-tunnel3.txt`, `BG-11_<RTR>_show-crypto-ipsec-sa-interface-tunnel3.txt` (HANOI-RND-RTR01, DANANG-LOG-RTR01) | `show interfaces Tunnel3`; `show crypto ipsec sa interface Tunnel3` | Tunnel3 up/up, pkts encaps/decaps tăng (TV2 task 10) | ✅ (png 27/11: Tunnel3 up/up 2 đầu, ~9000 pkts encaps/decaps; `show ip bgp 10.3.0.0` best qua 10.0.1.18 LP 250; trace hop 1 = 10.0.1.18) |
| BG-12 | `BG-12_HANOI-RND-RTR01_show-ip-bgp-neighbors-203-0-113-5.txt` | `show ip bgp neighbors 203.0.113.5 \| include BGP state\|Maximum prefixes\|prefix-list\|BFD` | Established, maximum-prefix, prefix-list bogon, BFD (TV2 task 9) | ✅ (png 27/11: Established, BFD Up, `prefix filter list BOGON_V4`, Maximum prefixes 16) |

## Evidence/Security/ (🔒 sau khi dán `_2_security`)

| ID | File | Bật · lệnh | Kỳ vọng | TT |
|---|---|---|---|---|
| SE-01 | `SE-01_PC-HQ-V50_ping-tests.txt`, `SE-01_HCMC-CORE-SW01_show-access-lists-M3-V50-4.txt` | PC-HQ-V50: `ip dhcp`, `ping 10.1.0.1`, `ping 10.1.160.10`, `ping 192.0.2.80`; CORE-SW01: `show access-lists M3-V50-4` | 2 ping nội bộ **bị chặn**, Internet **thông**; bộ đếm `deny` tăng | ✅ (png 17/11: ICMP `administratively prohibited` từ 10.1.128.2; deny 12, permit any 6) |
| SE-02 | `SE-02_PC-HQ-V40_ping-tests.txt`, `SE-02_HCMC-CORE-SW01_show-access-lists-M3-V40-4.txt` | PC-HQ-V40: `ping 192.0.2.80`, ping PC-HQ-V10 | Cả hai **bị chặn**; deny tăng. (Server IoT `.20` chưa dựng nên không test được chiều cho phép) | ✅ (png 17/11: cả 2 `administratively prohibited`; deny any 4) |
| SE-03 | `SE-03_HCMC-SRV01_ssh-refused.txt`, `SE-03_HCMC-EDGE-RTR01_show-access-lists-ACL-MGMT-VTY.txt` | SRV01: `ssh admin@10.1.255.1` (phải bị từ chối); RTR01: `show access-lists ACL-MGMT-VTY` | Từ SRV01 bị từ chối; deny tăng. Chiều được phép cần `HCMC-AUTO01` | ✅ chiều chặn, 2 lớp: (1) SRV01 VLAN 90 bị ACL VLAN trên core chặn (`No route to host`, png 17/11); (2) chính VTY từ chối (png 29/11): CORE-SW01 `ssh -l admin 10.1.255.1` từ 10.1.254.2 → `% Connection refused by remote host`, ACL-MGMT-VTY `deny any log` 1 → 2 matches. Chiều cho phép ✅ `SE-03_HCMC-AUTO01_ssh-allowed.txt` |
| SE-04 | `SE-04_HCMC-ACC-SW01_show-ip-dhcp-snooping-binding.txt` | Sau khi PC `ip dhcp`: `show ip dhcp snooping binding` | Có dòng IP/MAC/VLAN/cổng của PC | ✅ (png: 10.1.17.24, VLAN 20, Gi1/0) |
| SE-05 | `SE-05_PC-HQ-V20_static-ip-blocked.txt`, `SE-05_HCMC-ACC-SW01_show-ip-arp-inspection-statistics.txt` | PC-HQ-V20: `ip 10.1.16.200/23 10.1.16.1`, `ping 10.1.16.1`; ACC: `show ip arp inspection statistics vlan 20` | Ping **fail**; bộ đếm `Dropped` > 0. Xong gõ lại `ip dhcp` | ✅ (png: `not reachable`, Dropped 6) |
| SE-06 | `SE-06_HCMC-ACC-SW01_show-port-security-gi1-0.txt` | `show port-security interface Gi1/0` | `Secure-up`, max 2, violation `Restrict` | ✅ (png, Violation 0) |
| SE-07 | `SE-07_HCMC-EDGE-RTR01_show-ip-ssh.txt`, `SE-07_HCMC-SRV01_telnet-refused.txt` | RTR01: `show ip ssh`; SRV01: `nc -vz 10.1.255.1 23` | `SSH Enabled - version 2.0`; cổng 23 bị từ chối | ✅ (png: `SSH Enabled - version 2.0`; 29/11: `section line vty` có `transport input ssh` + access-class; từ AUTO01 (được VTY ACL cho phép) `nc` cổng 22 succeeded, cổng 23 `Connection refused` → Telnet bị chính router tắt) |
| SE-08 | `SE-08_HCMC-EDGE-RTR01_show-run-snmp.txt` | `show running-config \| include snmp` | Không có community. Chính sách: **tắt SNMP** (ghi đúng như vậy, không ghi là SNMPv3 đang chạy) | ✅ (png) |
| SE-09 | `SE-09_HCMC-EDGE-RTR01_zbf-sessions.txt`, `SE-09_ISPA-RTR01_unsolicited-blocked.txt` | Trong lúc PC ping `192.0.2.80`: RTR01 `show policy-map type inspect zone-pair sessions`; ISPA: `telnet 203.0.113.2` | Có phiên inspect; ISPA vào thẳng router **bị drop** | ✅ (png: M3-IN-OUT 1 phiên; ISPA telnet `timed out`) |
| SE-10 | `SE-10_<SW>_show-ipv6-nd-raguard-policy.txt` (HCMC-ACC-SW01, HANOI-RND-SW01) | `show ipv6 nd raguard policy` | Policy M3-RA-HOST/ROUTER gắn đúng cổng (task 12, cần image mới) | N-A: vIOS-L2 `15.2(4.0.55)E` báo `% Invalid input` với `ipv6 nd raguard` (png show version); policy có trong overlay, tắt bằng `features.ipv6_fhs: false` |
| SE-11 | `SE-11_HCMC-EDGE-RTR01_show-policy-map-control-plane.txt` | `show policy-map control-plane` | Class M3-COPP-* có đếm gói, routing không bị drop (task 13) | ✅ (png 26/11, 2 hình: các class M3-COPP-* có đếm gói) |
| SE-12 | `SE-12_HCMC-EDGE-RTR01_show-access-lists-m3-wan-antispoof.txt` | `show access-lists M3-WAN-ANTISPOOF` | ACL gắn vào WAN; dòng `permit ip any any` có đếm (task 13) | ✅ (png 26/11: ACL gắn WAN, có đếm) |
| SE-13 | `SE-13_<thiết bị>_show-ntp-associations-detail.txt` (HCMC-EDGE-RTR01, HCMC-CORE-SW01) | `show ntp associations detail \| include configured\|authenticated\|sane` | `authenticated` (task 13, khóa gõ tay) | ✅ (png 27/11: EDGE-RTR01 + CORE-SW01 `authenticated`, sane) |
| SE-14 | `SE-14_HCMC-EDGE-RTR01_show-aaa-servers.txt` | `show aaa servers`; SSH bằng user RADIUS | RADIUS `UP`; tắt SRV01 vẫn vào bằng user local (task 14) | ✅ (png 26/11: RADIUS UP, AUTO01 SSH bằng user RADIUS, tắt SRV01 vẫn vào bằng local) |

## Evidence/QoS/

| ID | File | Bật · lệnh | Kỳ vọng | TT |
|---|---|---|---|---|
| QS-01 | `QS-01_PC-DAD-V80_udp-voice.txt`, `QS-01_DANANG-LOG-RTR01_policy-map-gi0-2-input.txt` | PC-DAD-V80: `ping 10.1.160.30 -P 17 -p 16384`; DN-RTR: `show policy-map interface Gi0/2 input` | Class `M3-MARK-VOICE` có gói, `set dscp ef` | ✅ (png 17/11: 20 gói UDP 16384 từ 10.3.145.94, `Packets marked 20`) |
| QS-02 | `QS-02_HCMC-EDGE-RTR01_policy-map-gi0-0-output.txt` | `show policy-map interface Gi0/0 output` | Shape 10 Mbps + đủ class, priority 30% | ✅ `QoS/QS-02_...txt` qua SSH từ AUTO01 (shape 10 Mbps, M3-VOICE priority 30%). Ghi chú cũ: Output quá dài để chụp trên console Html5. Lấy dạng `.txt` qua SSH từ AUTO01 (xem mục *Lấy output dài* cuối file) hoặc chụp bản lọc `\| include Class\|shape\|Priority\|packets` |
| QS-03 | `QS-03_HCMC-AUTO01_iperf-results.txt`, `QS-03_HCMC-EDGE-RTR01_policy-map-under-load.txt` | Tải nặng bằng iperf3 + luồng EF | EF không mất gói; default có drop | ✅ (làm ở Đà Nẵng thay AUTO01: shaper tạm 64 kbps, tải = router tự ping `size 1400 timeout 0` vì VPCS chỉ 1 gói/lần; PC-DAD-V80 UDP 16384 (EF) 40/40 có phản hồi, RTT 42-260 ms; M3-VOICE drops 0, class-default drops 18565. Phản hồi "host unreachable" từ 10.0.1.5 = gói đã qua WAN tới HCMC, 10.1.160.30 không có máy thật) |
| QS-04 | `QS-04_DANANG-LOG-RTR01_policy-map-gi0-0-output.txt` | Trong lúc chạy QS-01: `show policy-map interface Gi0/0 output` | Class `M3-VOICE` (EF) vẫn có gói trên cổng WAN vật lý | ✅ (png: 20 gói, 3320 B so với 1960 B ở LAN → DSCP giữ qua GRE/IPsec, Priority 30%) |

## Evidence/Failover/ (AU = automation, FO = failover)

| ID | File | Bật · lệnh | Kỳ vọng | TT |
|---|---|---|---|---|
| AU-01 | `AU-01_HCMC-AUTO01_auto-provision-run.txt` | AUTO01: `python3 Automation/auto_provision.py` | Mỗi thiết bị OK/SKIPPED, có 2 backup | ✅ (Failover/, 17/11: 6 thiết bị SKIPPED, 12 backup; `AU-01_..._drift-fix.txt`: xóa NTP trên ACC-SW01 → `OK changes verified and saved`) |
| AU-02 | `AU-02_HCMC-AUTO01_second-run.txt` | Chạy lại lần 2 | Tất cả `SKIPPED` | ✅ (6/6 SKIPPED, failed=0) |
| AU-03 | `AU-03_HCMC-AUTO01_dead-node.txt` | Tắt 1 node rồi chạy | Node đó `FAILED_TIMEOUT`, các node khác vẫn chạy | ✅ (CORE-SW02 đóng băng → FAILED_TIMEOUT, RTR01 SKIPPED) |
| AU-04 | `AU-04_HCMC-AUTO01_wrong-password.txt` | Nhập sai mật khẩu | `FAILED_AUTH`, không lộ mật khẩu | ✅ (grep mật khẩu sai trong log = 0) |
| AU-05 | `AU-05_repo_secret-scan.txt` | Máy Windows (Git Bash), gốc repo: `grep -rniE "password\|secret\|psk" Automation/ Configurations/ Paste_Ready/` | Chỉ tên biến/chú thích, không có giá trị thật (thêm một lần `grep` chuỗi PSK/mật khẩu lab thật, phải ra rỗng) | ✅ đã có file (11/11/2026) |
| FO-01 | `FO-01_PC-HQ-V10_ping-during-failover.txt` | PC: `ping 192.0.2.80 -t`; CORE-SW01: `interface Gi0/0` → `shutdown` | Mất ít gói rồi thông (qua RTR02 hoặc SW02). Ghi số giây | ✅ (png 17/11: shutdown Gi0/0 CORE-SW01 → mất 5 gói (seq 11-15, ≈5-10 s); route mặc định ECMP qua Vlan900 + Gi0/1; trace SW01 → SW02 (10.1.254.22) → RTR01 (10.1.254.5) → ISPA: vẫn ra ISPA do LP 200) |
| FO-02 | `FO-02_PC-HQ-V10_ping-core-down.txt`, `FO-02_HCMC-CORE-SW02_show-standby-brief.txt` | Stop node CORE-SW01 khi PC đang ping | SW02 `Active`, ping thông lại | ✅ (png 17/11: đóng băng CORE-SW01 (pkill -STOP, giả lập treo, link vẫn up) → mất 8 gói (seq 8-15) rồi thông; SW02 Vl20 `Active`. So với FO-01 (đứt link, 5 gói): phải chờ HSRP hold + STP mất BPDU + OSPF dead) |
| FO-03 | `FO-03_HANOI-RND-RTR01_ping-hq.txt`, `FO-03_HANOI-RND-RTR01_show-ip-bgp-after.txt` | Hà Nội: `ping 10.1.255.1 source Loopback0 repeat 1000`; HCMC-EDGE-RTR01: `interface Gi0/0` → `shutdown` | Ping gián đoạn rồi thông lại qua T3 (`10.0.1.9`), < 3 phút | ✅ (png 17/11: PC-HAN-V20 ping PC-HQ-V20 -t, shutdown Gi0/0 HCMC-EDGE-RTR01 → mất 5 gói (seq 5-9) rồi thông; BGP Hà Nội: 10.0.1.1 `Active`, 10.0.1.9 vẫn nhận 1 prefix. Lần 2 (27/11, có BFD): ping loopback 999/1000, log `BFD ... ECHO FAILURE` rồi BGP reset trong cùng giây, route sang 10.0.1.9) |
| FO-04 | `FO-04_HANOI-RND-RTR01_ping-hq-isp-a-down.txt` | Hà Nội: `interface Gi0/0` → `shutdown` khi đang ping HQ | Chuyển sang ISP-B/T3, ghi thời gian | ✅ (png: ping HQ-V20→10.2.21.170 mất 5 gói seq 6-10 rồi thông; BGP sau: 10.0.1.1 + 203.0.113.5 Idle, còn 10.0.1.9 + 198.51.100.5) |
| FO-05 | `FO-05_<thiết bị>_restore.txt` | `no shutdown` các cổng ở FO-01..04 | Quay về đường chính (LP 200), ghi hành vi | ✅ (png: HCMC/Hà Nội BGP Up lại sau FO-03; `show ip bgp 10.1.0.0` best qua 10.0.1.1 LP 200, 10.0.1.9 LP 100 dự phòng) |
| FO-06 | `FO-06_PC-HQ-V20_day-in-the-life.txt` | PC mới bật: `ip dhcp` → `ping 10.1.16.1` → `ping 10.2.16.11` → `ping 192.0.2.80` → `trace 10.2.16.11` | Từng bước thành công theo thứ tự | ✅ (png 17/11: DORA 10.1.17.24 → ping PC-HAN 3/3 → ping Internet 3/3 → trace qua 10.1.16.2, 10.1.254.1, ISPA 203.0.113.1. Bỏ `ping 10.1.16.1` vì ACL VLAN chặn ICMP tới gateway theo thiết kế) |

---

### Lấy output dài (không cần cuộn màn hình)
Trên `HCMC-AUTO01` (máy duy nhất được ACL cho SSH vào thiết bị), chạy lệnh rồi ghi thẳng ra file:
```bash
ssh admin@10.1.255.1 "show policy-map interface Gi0/0 output" > QS-02_HCMC-EDGE-RTR01_policy-map-gi0-0-output.txt
```
Chép file về Windows (PowerShell, trong thư mục `Evidence/QoS/`):
```bash
scp admin_mmtbtl2@192.168.80.132:~/QS-02_HCMC-EDGE-RTR01_policy-map-gi0-0-output.txt .
```

### Còn phải dựng trước khi làm hết bảng
- **`HCMC-AUTO01`** (Linux, `10.1.252.100/25`, gw `10.1.252.1`, nối `HCMC-ACC-SW02 Gi0/2`): cần cho SE-03, QS-03, AU-01..04.
- Các IP dịch vụ `.20/.30/.40/.60` trong VLAN 90 chưa có máy thật. Test "bị chặn" vẫn làm được; test "được phép" chỉ làm khi dựng thêm (có thể gắn IP phụ lên `HCMC-SRV01`).
- ~~RAM VM EVE-NG lên 10–11 GB~~: đã giải quyết bằng việc chuyển sang EVE-NG CE và hạ RAM từng node (xem mục *Nền tảng* ở đầu file).
