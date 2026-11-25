# TV1 – nâng cấp BTL2 (task 1, 2, 3, 7, 8, 10, 18, 19, 20)

Tài liệu này đi kèm các thay đổi code của TV1 (xem `docs/FIX_NOTES.md` mục 24-27). Không có mật khẩu/PSK trong file này.

## Việc đã làm bằng code
| Task | Thay đổi | File |
|---|---|---|
| 7 (phối hợp TV2) | Switch L3: bỏ OSPF hello 1 / dead 3 (về mặc định), thêm `bfd interval 300 min_rx 300 multiplier 3` + `bfd all-interfaces` (OSPFv2 và OSPFv3). Router: thêm `bfd interval ...` trên cổng LAN nối switch để phiên BFD lên | `Tools/build_fix_configs.py` (`SWITCH_BFD`, tắt bằng `--no-switch-bfd`) |
| 8 (phối hợp TV2) | HSRP tracking trên CORE-SW01/02 (HCMC, HANOI): `track 21/22 interface <cổng routed> line-protocol`, `track 20 list boolean or` + `standby <nhóm> track 20 decrement 20` cho cả nhóm IPv4 và IPv6. Mất hết cổng routed lên router biên thì priority 110 -> 90, switch kia lên active. (Không track `ip route 0.0.0.0`: core vẫn học default qua Vlan900 từ switch kia nên track không bao giờ Down.) Khi ISP chết, router biên tự rút default (IP SLA của TV2), không cần HSRP đổi | `Tools/generate_tv1_configs.py` |
| 3 | `ip dhcp relay information trust-all` + `ip dhcp snooping information option allow-untrusted` trên switch L3. **Chưa thử trên image thật**, xem bước thử bên dưới | `Tools/generate_tv1_configs.py` (`--no-dhcp-fix` để tắt) |
| 10 | `Tools/check_wan_vs_schema.py`: đối chiếu Loopback0 và Tunnel1-3 (T1-T5) với `IP_Schema.xlsx` | file mới |

Track ID: switch dùng **20**; TV2 dùng 101, 102, 201, 202, 301, 302 (IP SLA trên router biên), không trùng.

Sinh lại cấu hình (thứ tự quan trọng):
```
python Tools/generate_tv1_configs.py
python Tools/build_fix_configs.py
python Tools/check_tv1_configs.py
python Tools/check_wan_vs_schema.py
```

## Task 1 – chốt image switch có IPv6 routing (làm tay, không có code)
1. Chỉ lấy image từ nguồn hợp lệ (CML-Free refplat hoặc phòng lab trường). Snapshot VMware trước khi đổi.
2. Chỉ đổi trên HANOI-RND-SW01, dán `Paste_Ready/HANOI-RND-SW01.txt`, rồi kiểm tra:
   `show version | include IOS`, `show ipv6 route`, `show ipv6 ospf neighbor`, `ping ipv6 2001:db8:2:ff::1`.
3. Đạt (OSPFv3 lên FULL) mới đổi 6 switch còn lại. Không đạt thì giữ image cũ, ghi OS-04 "N-A" và đưa vào Limitations.

## Thử các thay đổi mới (trên lab)
**BFD + timer mặc định (task 7):** `show ip ospf interface Gi0/0 | include Timer` phải ra Hello 10, Dead 40; `show bfd neighbors` phải có phiên Up với router. Rút cáp CORE-SW01 Gi0/0 và đo thời gian OSPF mất neighbor (kỳ vọng dưới 1 giây). Nếu vIOS-L2 không nhận lệnh BFD: chạy `python Tools/build_fix_configs.py --no-switch-bfd`, switch còn timer mặc định, hội tụ chậm hơn, ghi vào report.

**HSRP tracking (task 8):** `show track 20`, `show standby brief`. Trên CORE-SW01 shutdown cả hai cổng routed lên router biên, `show standby brief` phải chuyển sang Standby, SW02 thành Active. Bật lại cổng, sau preempt delay 30 s SW01 lấy lại Active.

**DHCP snooping + relay (task 3):** trên CORE-SW01 **không** gõ `no ip dhcp snooping`; PC VLAN 10 chạy `ip dhcp`, kiểm tra `show ip dhcp snooping binding`. Nếu vẫn không relay: chạy `python Tools/generate_tv1_configs.py --no-dhcp-fix`, quay lại cách cũ (`no ip dhcp snooping` trên core) và giữ ghi chú FIX_NOTES #17.

**IPv6 tới client (task 2):** cấu hình đã có sẵn trong repo (SVI dual-stack, HSRP IPv6 nhóm 1000+VLAN, RA `other-config-flag`). Thử: PC VPCS `ip auto`, `ping 2001:db8:1:10::1` (VIP), ping6 khác VLAN, ping6 loopback site khác (cần image mới).

## Task 18, 19 (tài liệu)
- 18: mở `Diagrams/*.drawio`, thêm AUTO01, VPCS, prefix IPv6 từng VLAN, tunnel T1-T5, vùng tin cậy; xuất PNG. Cập nhật `IP_Schema.xlsx` trước, rồi chạy lại generator; `check_tv1_configs.py` phải báo ĐẠT.
- 19: sau khi lab ổn định, `show running-config` (qua `Automation/collect_evidence.py` của TV3), bỏ bí mật, ghi đè `Configurations/*.cfg`, cập nhật FIX_NOTES.

## Task 20 – DANANG-LOG-SW02 (chỉ là phương án, chưa cấu hình)
Cần: thêm 1 L3 switch cạnh SW01, Po1 giữa hai switch (như Hà Nội), SVI .2/.3 + HSRP với `DEVICES["DANANG-LOG-SW02"]` (kind `core`, prio 100), thêm link routed thứ hai tới DANANG-LOG-RTR01 (cần cổng thừa trên router và dòng mới trong `P2P_WAN_Tunnels`, TV2 gắn OSPF), cập nhật IP_Schema. Chi phí: +1 node EVE (vIOS-L2) trên máy đã chạy 26 node / 4 vCPU. Nếu CPU không đủ, đưa vào report như hướng phát triển, ghi rõ chưa triển khai.
