# Kết quả mô phỏng ping OFFLINE

> **Đây là mô phỏng, KHÔNG phải kết quả lab.** Sinh bởi `Tools/offline_ping_sim.py` từ các file `Paste_Ready`.
> Không thay thế test EVE-NG: chỉ mô hình IPv4 (L2, OSPF, BGP, ACL, NAT, ZBF, GRE/IPsec); không chạy IOS, không đo hội tụ.
> Kết quả lab thật nằm ở `Evidence/Verification_Matrix.xlsx` và `Evidence/EVIDENCE_CHECKLIST.md`.

| Nhóm | Đúng kỳ vọng | Tổng |
|---|---|---|
| Link /30 | 38 | 38 |
| OSPF HCMC | 12 | 12 |
| OSPF HANOI | 6 | 6 |
| OSPF DANANG | 2 | 2 |
| Tunnel | 8 | 8 |
| Liên site | 10 | 10 |
| Edge Internet | 8 | 8 |
| PC gateway | 6 | 6 |
| Cùng VLAN liên site | 4 | 4 |
| PC Internet (PAT) | 7 | 7 |
| Chính sách chặn | 13 | 13 |
| Dịch vụ DNS | 7 | 7 |
| DHCP relay | 5 | 5 |
| AUTO01 quản trị | 26 | 26 |
| Failover (8 kịch bản) | 70 | 70 |

## Chi tiết

| Nhóm | Kiểm tra | Kỳ vọng | Kết quả |
|---|---|---|---|
| Link /30 | HCMC-EDGE-RTR01 GigabitEthernet0/1 -> HCMC-CORE-SW01 10.1.254.2 | OK | ✅ OK |
| Link /30 | HCMC-EDGE-RTR01 GigabitEthernet0/2 -> HCMC-CORE-SW02 10.1.254.6 | OK | ✅ OK |
| Link /30 | HCMC-EDGE-RTR01 GigabitEthernet0/3 -> HCMC-EDGE-RTR02 10.1.254.18 | OK | ✅ OK |
| Link /30 | HCMC-EDGE-RTR01 GigabitEthernet0/0 -> ISPA-RTR01 203.0.113.1 | OK | ✅ OK |
| Link /30 | HCMC-EDGE-RTR02 GigabitEthernet0/1 -> HCMC-CORE-SW01 10.1.254.10 | OK | ✅ OK |
| Link /30 | HCMC-EDGE-RTR02 GigabitEthernet0/2 -> HCMC-CORE-SW02 10.1.254.14 | OK | ✅ OK |
| Link /30 | HCMC-EDGE-RTR02 GigabitEthernet0/3 -> HCMC-EDGE-RTR01 10.1.254.17 | OK | ✅ OK |
| Link /30 | HCMC-EDGE-RTR02 GigabitEthernet0/0 -> ISPB-RTR01 198.51.100.1 | OK | ✅ OK |
| Link /30 | HANOI-RND-RTR01 GigabitEthernet0/2 -> HANOI-RND-SW01 10.2.254.2 | OK | ✅ OK |
| Link /30 | HANOI-RND-RTR01 GigabitEthernet0/3 -> HANOI-RND-SW02 10.2.254.6 | OK | ✅ OK |
| Link /30 | HANOI-RND-RTR01 GigabitEthernet0/0 -> ISPA-RTR01 203.0.113.5 | OK | ✅ OK |
| Link /30 | HANOI-RND-RTR01 GigabitEthernet0/1 -> ISPB-RTR01 198.51.100.5 | OK | ✅ OK |
| Link /30 | DANANG-LOG-RTR01 GigabitEthernet0/2 -> DANANG-LOG-SW01 10.3.254.2 | OK | ✅ OK |
| Link /30 | DANANG-LOG-RTR01 GigabitEthernet0/0 -> ISPA-RTR01 203.0.113.9 | OK | ✅ OK |
| Link /30 | DANANG-LOG-RTR01 GigabitEthernet0/1 -> ISPB-RTR01 198.51.100.9 | OK | ✅ OK |
| Link /30 | HCMC-CORE-SW01 GigabitEthernet0/0 -> HCMC-EDGE-RTR01 10.1.254.1 | OK | ✅ OK |
| Link /30 | HCMC-CORE-SW01 GigabitEthernet0/1 -> HCMC-EDGE-RTR02 10.1.254.9 | OK | ✅ OK |
| Link /30 | HCMC-CORE-SW01 GigabitEthernet1/3 -> HCMC-CORE-SW02 10.1.254.26 | OK | ✅ OK |
| Link /30 | HCMC-CORE-SW01 Vlan900 -> HCMC-CORE-SW02 10.1.254.22 | OK | ✅ OK |
| Link /30 | HCMC-CORE-SW02 GigabitEthernet0/0 -> HCMC-EDGE-RTR01 10.1.254.5 | OK | ✅ OK |
| Link /30 | HCMC-CORE-SW02 GigabitEthernet0/1 -> HCMC-EDGE-RTR02 10.1.254.13 | OK | ✅ OK |
| Link /30 | HCMC-CORE-SW02 GigabitEthernet1/3 -> HCMC-CORE-SW01 10.1.254.25 | OK | ✅ OK |
| Link /30 | HCMC-CORE-SW02 Vlan900 -> HCMC-CORE-SW01 10.1.254.21 | OK | ✅ OK |
| Link /30 | HANOI-RND-SW01 GigabitEthernet0/0 -> HANOI-RND-RTR01 10.2.254.1 | OK | ✅ OK |
| Link /30 | HANOI-RND-SW01 GigabitEthernet1/3 -> HANOI-RND-SW02 10.2.254.14 | OK | ✅ OK |
| Link /30 | HANOI-RND-SW01 Vlan900 -> HANOI-RND-SW02 10.2.254.10 | OK | ✅ OK |
| Link /30 | HANOI-RND-SW02 GigabitEthernet0/0 -> HANOI-RND-RTR01 10.2.254.5 | OK | ✅ OK |
| Link /30 | HANOI-RND-SW02 GigabitEthernet1/3 -> HANOI-RND-SW01 10.2.254.13 | OK | ✅ OK |
| Link /30 | HANOI-RND-SW02 Vlan900 -> HANOI-RND-SW01 10.2.254.9 | OK | ✅ OK |
| Link /30 | DANANG-LOG-SW01 GigabitEthernet0/0 -> DANANG-LOG-RTR01 10.3.254.1 | OK | ✅ OK |
| Link /30 | ISPA-RTR01 GigabitEthernet0/0 -> HCMC-EDGE-RTR01 203.0.113.2 | BLOCK | ✅ BLOCK HCMC-EDGE-RTR01 GigabitEthernet0/0: ZBF drop (M3-OUTSIDE-SELF/class-default) |
| Link /30 | ISPA-RTR01 GigabitEthernet0/1 -> HANOI-RND-RTR01 203.0.113.6 | BLOCK | ✅ BLOCK HANOI-RND-RTR01 GigabitEthernet0/0: ZBF drop (M3-OUTSIDE-SELF/class-default) |
| Link /30 | ISPA-RTR01 GigabitEthernet0/2 -> DANANG-LOG-RTR01 203.0.113.10 | BLOCK | ✅ BLOCK DANANG-LOG-RTR01 GigabitEthernet0/0: ZBF drop (M3-OUTSIDE-SELF/class-default) |
| Link /30 | ISPA-RTR01 GigabitEthernet0/3 -> ISPB-RTR01 192.0.2.254 | OK | ✅ OK |
| Link /30 | ISPB-RTR01 GigabitEthernet0/0 -> HCMC-EDGE-RTR02 198.51.100.2 | BLOCK | ✅ BLOCK HCMC-EDGE-RTR02 GigabitEthernet0/0: ZBF drop (M3-OUTSIDE-SELF/class-default) |
| Link /30 | ISPB-RTR01 GigabitEthernet0/1 -> HANOI-RND-RTR01 198.51.100.6 | BLOCK | ✅ BLOCK HANOI-RND-RTR01 GigabitEthernet0/1: ZBF drop (M3-OUTSIDE-SELF/class-default) |
| Link /30 | ISPB-RTR01 GigabitEthernet0/2 -> DANANG-LOG-RTR01 198.51.100.10 | BLOCK | ✅ BLOCK DANANG-LOG-RTR01 GigabitEthernet0/1: ZBF drop (M3-OUTSIDE-SELF/class-default) |
| Link /30 | ISPB-RTR01 GigabitEthernet0/3 -> ISPA-RTR01 192.0.2.253 | OK | ✅ OK |
| OSPF HCMC | HCMC-EDGE-RTR01 Lo0 -> HCMC-EDGE-RTR02 Lo0 | OK | ✅ OK |
| OSPF HCMC | HCMC-EDGE-RTR01 Lo0 -> HCMC-CORE-SW01 Lo0 | OK | ✅ OK |
| OSPF HCMC | HCMC-EDGE-RTR01 Lo0 -> HCMC-CORE-SW02 Lo0 | OK | ✅ OK |
| OSPF HCMC | HCMC-EDGE-RTR02 Lo0 -> HCMC-EDGE-RTR01 Lo0 | OK | ✅ OK |
| OSPF HCMC | HCMC-EDGE-RTR02 Lo0 -> HCMC-CORE-SW01 Lo0 | OK | ✅ OK |
| OSPF HCMC | HCMC-EDGE-RTR02 Lo0 -> HCMC-CORE-SW02 Lo0 | OK | ✅ OK |
| OSPF HCMC | HCMC-CORE-SW01 Lo0 -> HCMC-EDGE-RTR01 Lo0 | OK | ✅ OK |
| OSPF HCMC | HCMC-CORE-SW01 Lo0 -> HCMC-EDGE-RTR02 Lo0 | OK | ✅ OK |
| OSPF HCMC | HCMC-CORE-SW01 Lo0 -> HCMC-CORE-SW02 Lo0 | OK | ✅ OK |
| OSPF HCMC | HCMC-CORE-SW02 Lo0 -> HCMC-EDGE-RTR01 Lo0 | OK | ✅ OK |
| OSPF HCMC | HCMC-CORE-SW02 Lo0 -> HCMC-EDGE-RTR02 Lo0 | OK | ✅ OK |
| OSPF HCMC | HCMC-CORE-SW02 Lo0 -> HCMC-CORE-SW01 Lo0 | OK | ✅ OK |
| OSPF HANOI | HANOI-RND-RTR01 Lo0 -> HANOI-RND-SW01 Lo0 | OK | ✅ OK |
| OSPF HANOI | HANOI-RND-RTR01 Lo0 -> HANOI-RND-SW02 Lo0 | OK | ✅ OK |
| OSPF HANOI | HANOI-RND-SW01 Lo0 -> HANOI-RND-RTR01 Lo0 | OK | ✅ OK |
| OSPF HANOI | HANOI-RND-SW01 Lo0 -> HANOI-RND-SW02 Lo0 | OK | ✅ OK |
| OSPF HANOI | HANOI-RND-SW02 Lo0 -> HANOI-RND-RTR01 Lo0 | OK | ✅ OK |
| OSPF HANOI | HANOI-RND-SW02 Lo0 -> HANOI-RND-SW01 Lo0 | OK | ✅ OK |
| OSPF DANANG | DANANG-LOG-RTR01 Lo0 -> DANANG-LOG-SW01 Lo0 | OK | ✅ OK |
| OSPF DANANG | DANANG-LOG-SW01 Lo0 -> DANANG-LOG-RTR01 Lo0 | OK | ✅ OK |
| Tunnel | HCMC-EDGE-RTR01 -> HANOI-RND-RTR01 Tunnel1 | OK | ✅ OK |
| Tunnel | HANOI-RND-RTR01 Tunnel1 -> HCMC-EDGE-RTR01 | OK | ✅ OK |
| Tunnel | HCMC-EDGE-RTR01 -> DANANG-LOG-RTR01 Tunnel1 | OK | ✅ OK |
| Tunnel | DANANG-LOG-RTR01 Tunnel1 -> HCMC-EDGE-RTR01 | OK | ✅ OK |
| Tunnel | HCMC-EDGE-RTR02 -> HANOI-RND-RTR01 Tunnel2 | OK | ✅ OK |
| Tunnel | HANOI-RND-RTR01 Tunnel2 -> HCMC-EDGE-RTR02 | OK | ✅ OK |
| Tunnel | HCMC-EDGE-RTR02 -> DANANG-LOG-RTR01 Tunnel2 | OK | ✅ OK |
| Tunnel | DANANG-LOG-RTR01 Tunnel2 -> HCMC-EDGE-RTR02 | OK | ✅ OK |
| Liên site | HCMC-EDGE-RTR01 Lo0 -> HANOI-RND-RTR01 Lo0 | OK | ✅ OK |
| Liên site | HCMC-EDGE-RTR01 Lo0 -> DANANG-LOG-RTR01 Lo0 | OK | ✅ OK |
| Liên site | HCMC-EDGE-RTR02 Lo0 -> HANOI-RND-RTR01 Lo0 | OK | ✅ OK |
| Liên site | HCMC-EDGE-RTR02 Lo0 -> DANANG-LOG-RTR01 Lo0 | OK | ✅ OK |
| Liên site | HANOI-RND-RTR01 Lo0 -> HCMC-EDGE-RTR01 Lo0 | OK | ✅ OK |
| Liên site | HANOI-RND-RTR01 Lo0 -> HCMC-EDGE-RTR02 Lo0 | OK | ✅ OK |
| Liên site | HANOI-RND-RTR01 Lo0 -> DANANG-LOG-RTR01 Lo0 | OK | ✅ OK |
| Liên site | DANANG-LOG-RTR01 Lo0 -> HCMC-EDGE-RTR01 Lo0 | OK | ✅ OK |
| Liên site | DANANG-LOG-RTR01 Lo0 -> HCMC-EDGE-RTR02 Lo0 | OK | ✅ OK |
| Liên site | DANANG-LOG-RTR01 Lo0 -> HANOI-RND-RTR01 Lo0 | OK | ✅ OK |
| Edge Internet | HCMC-EDGE-RTR01 -> Internet ISP-A 192.0.2.80 | OK | ✅ OK |
| Edge Internet | HCMC-EDGE-RTR01 -> Internet ISP-B 192.0.2.53 | OK | ✅ OK |
| Edge Internet | HCMC-EDGE-RTR02 -> Internet ISP-A 192.0.2.80 | OK | ✅ OK |
| Edge Internet | HCMC-EDGE-RTR02 -> Internet ISP-B 192.0.2.53 | OK | ✅ OK |
| Edge Internet | HANOI-RND-RTR01 -> Internet ISP-A 192.0.2.80 | OK | ✅ OK |
| Edge Internet | HANOI-RND-RTR01 -> Internet ISP-B 192.0.2.53 | OK | ✅ OK |
| Edge Internet | DANANG-LOG-RTR01 -> Internet ISP-A 192.0.2.80 | OK | ✅ OK |
| Edge Internet | DANANG-LOG-RTR01 -> Internet ISP-B 192.0.2.53 | OK | ✅ OK |
| PC gateway | PC-HQ-V10 -> gateway 10.1.0.1 | OK | ✅ OK |
| PC gateway | PC-HQ-V20 -> gateway 10.1.16.1 | OK | ✅ OK |
| PC gateway | PC-HQ-V30 -> gateway 10.1.32.1 | OK | ✅ OK |
| PC gateway | PC-HAN-V20 -> gateway 10.2.16.1 | OK | ✅ OK |
| PC gateway | PC-HAN-V60 -> gateway 10.2.48.1 | OK | ✅ OK |
| PC gateway | PC-DAD-V30 -> gateway 10.3.32.1 | OK | ✅ OK |
| Cùng VLAN liên site | PC-HQ-V20 -> PC-HAN-V20 | OK | ✅ OK |
| Cùng VLAN liên site | PC-HAN-V20 -> PC-HQ-V20 | OK | ✅ OK |
| Cùng VLAN liên site | PC-HQ-V30 -> PC-DAD-V30 | OK | ✅ OK |
| Cùng VLAN liên site | PC-DAD-V30 -> PC-HQ-V30 | OK | ✅ OK |
| PC Internet (PAT) | PC-HQ-V10 -> 192.0.2.80 | OK | ✅ OK |
| PC Internet (PAT) | PC-HQ-V20 -> 192.0.2.80 | OK | ✅ OK |
| PC Internet (PAT) | PC-HQ-V30 -> 192.0.2.80 | OK | ✅ OK |
| PC Internet (PAT) | PC-HQ-V50 -> 192.0.2.80 | OK | ✅ OK |
| PC Internet (PAT) | PC-HAN-V20 -> 192.0.2.80 | OK | ✅ OK |
| PC Internet (PAT) | PC-HAN-V60 -> 192.0.2.80 | OK | ✅ OK |
| PC Internet (PAT) | PC-DAD-V30 -> 192.0.2.80 | OK | ✅ OK |
| Chính sách chặn | PC-HQ-V40 -> Internet | BLOCK | ✅ BLOCK HCMC-CORE-SW01 Vlan40 M3-V40-4: deny ip any any log |
| Chính sách chặn | PC-HQ-V80 -> Internet | BLOCK | ✅ BLOCK HCMC-CORE-SW01 Vlan80 M3-V80-4: deny ip any any log |
| Chính sách chặn | PC-DAD-V40 -> Internet | BLOCK | ✅ BLOCK DANANG-LOG-SW01 Vlan40 M3-V40-4: deny ip any any log |
| Chính sách chặn | PC-DAD-V80 -> Internet | BLOCK | ✅ BLOCK DANANG-LOG-SW01 Vlan80 M3-V80-4: deny ip any any log |
| Chính sách chặn | Guest->Finance: PC-HQ-V50 -> PC-HQ-V10 | BLOCK | ✅ BLOCK HCMC-CORE-SW01 Vlan50 M3-V50-4: deny ip 10.1.128.0 0.0.1.255 10.0.0.0 0.255.255.255 log |
| Chính sách chặn | IoT->Finance: PC-HQ-V40 -> PC-HQ-V10 | BLOCK | ✅ BLOCK HCMC-CORE-SW01 Vlan40 M3-V40-4: deny ip any any log |
| Chính sách chặn | Finance->RnD: PC-HQ-V10 -> PC-HQ-V20 | BLOCK | ✅ BLOCK HCMC-CORE-SW01 Vlan10 M3-V10-4: deny ip 10.1.0.0 0.0.3.255 10.0.0.0 0.255.255.255 log |
| Chính sách chặn | BG-06 liên VLAN: PC-HQ-V10 -> PC-HAN-V20 | BLOCK | ✅ BLOCK HCMC-CORE-SW01 Vlan10 M3-V10-4: deny ip 10.1.0.0 0.0.3.255 10.0.0.0 0.255.255.255 log |
| Chính sách chặn | BG-06 liên VLAN: PC-HAN-V20 -> PC-DAD-V30 | BLOCK | ✅ BLOCK HANOI-RND-SW01 Vlan20 M3-V20-4: deny ip 10.2.16.0 0.0.7.255 10.0.0.0 0.255.255.255 log |
| Chính sách chặn | Guest ping VIP VLAN10 (SE-01) | BLOCK | ✅ BLOCK HCMC-CORE-SW01 Vlan50 M3-V50-4: deny ip 10.1.128.0 0.0.1.255 10.0.0.0 0.255.255.255 log |
| Chính sách chặn | Guest ping server (SE-01) | BLOCK | ✅ BLOCK HCMC-CORE-SW01 Vlan50 M3-V50-4: deny ip 10.1.128.0 0.0.1.255 10.0.0.0 0.255.255.255 log |
| Chính sách chặn | Finance ping server (chỉ cho DNS/NTP) | BLOCK | ✅ BLOCK HCMC-CORE-SW01 Vlan10 M3-V10-4: deny ip 10.1.0.0 0.0.3.255 10.0.0.0 0.255.255.255 log |
| Chính sách chặn | Server ping Internet | BLOCK | ✅ BLOCK HCMC-CORE-SW01 Vlan90 M3-V90-4: deny ip any any log |
| Dịch vụ DNS | PC-HQ-V10 -> DNS udp/53 | OK | ✅ OK |
| Dịch vụ DNS | PC-HQ-V50 -> DNS udp/53 | OK | ✅ OK |
| Dịch vụ DNS | PC-HQ-V40 -> DNS udp/53 | OK | ✅ OK |
| Dịch vụ DNS | PC-HAN-V20 -> DNS udp/53 | OK | ✅ OK |
| Dịch vụ DNS | PC-DAD-V30 -> DNS udp/53 | OK | ✅ OK |
| Dịch vụ DNS | PC-DAD-V40 -> DNS udp/53 | OK | ✅ OK |
| Dịch vụ DNS | Server -> upstream 192.0.2.53 udp/53 | OK | ✅ OK |
| DHCP relay | HANOI-RND-SW01 Vlan20 -> .10 udp/67 | OK | ✅ OK |
| DHCP relay | HANOI-RND-SW02 Vlan60 -> .10 udp/67 | OK | ✅ OK |
| DHCP relay | DANANG-LOG-SW01 Vlan30 -> .10 udp/67 | OK | ✅ OK |
| DHCP relay | DANANG-LOG-SW01 Vlan40 -> .10 udp/67 | OK | ✅ OK |
| DHCP relay | HCMC-CORE-SW01 Vlan10 -> .10 udp/67 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ping HCMC-EDGE-RTR01 10.1.255.1 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ssh tcp/22 HCMC-EDGE-RTR01 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ping HCMC-EDGE-RTR02 10.1.255.2 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ssh tcp/22 HCMC-EDGE-RTR02 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ping HANOI-RND-RTR01 10.2.255.1 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ssh tcp/22 HANOI-RND-RTR01 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ping DANANG-LOG-RTR01 10.3.255.1 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ssh tcp/22 DANANG-LOG-RTR01 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ping HCMC-CORE-SW01 10.1.255.11 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ssh tcp/22 HCMC-CORE-SW01 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ping HCMC-CORE-SW02 10.1.255.12 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ssh tcp/22 HCMC-CORE-SW02 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ping HANOI-RND-SW01 10.2.255.11 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ssh tcp/22 HANOI-RND-SW01 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ping HANOI-RND-SW02 10.2.255.12 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ssh tcp/22 HANOI-RND-SW02 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ping DANANG-LOG-SW01 10.3.255.11 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ssh tcp/22 DANANG-LOG-SW01 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ping HCMC-ACC-SW01 10.1.252.21 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ssh tcp/22 HCMC-ACC-SW01 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ping HCMC-ACC-SW02 10.1.252.22 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ssh tcp/22 HCMC-ACC-SW02 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ping HCMC-SRV01 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ping PC-HQ-V10 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ping PC-HAN-V20 | OK | ✅ OK |
| AUTO01 quản trị | AUTO01 ping PC-DAD-V30 | OK | ✅ OK |

## Failover

| Kịch bản | Nguồn | Đích | Kết quả |
|---|---|---|---|
| FO-01 CORE-SW01 mất link tới RTR01 | PC-HQ-V20 | PC-HAN-V20 | ✅ |
| FO-01 CORE-SW01 mất link tới RTR01 | PC-HQ-V30 | PC-DAD-V30 | ✅ |
| FO-01 CORE-SW01 mất link tới RTR01 | PC-HQ-V10 | 192.0.2.80 | ✅ |
| FO-01 CORE-SW01 mất link tới RTR01 | PC-HQ-V50 | 192.0.2.80 | ✅ |
| FO-01 CORE-SW01 mất link tới RTR01 | PC-HAN-V20 | 192.0.2.80 | ✅ |
| FO-01 CORE-SW01 mất link tới RTR01 | PC-HAN-V60 | 192.0.2.80 | ✅ |
| FO-01 CORE-SW01 mất link tới RTR01 | PC-DAD-V30 | 192.0.2.80 | ✅ |
| FO-01 CORE-SW01 mất link tới RTR01 | HCMC-AUTO01 | 10.2.255.1 | ✅ |
| FO-01 CORE-SW01 mất link tới RTR01 | HCMC-AUTO01 | 10.3.255.1 | ✅ |
| FO-02 CORE-SW01 chết | PC-HQ-V20 | PC-HAN-V20 | ✅ |
| FO-02 CORE-SW01 chết | PC-HQ-V30 | PC-DAD-V30 | ✅ |
| FO-02 CORE-SW01 chết | PC-HQ-V10 | 192.0.2.80 | ✅ |
| FO-02 CORE-SW01 chết | PC-HQ-V50 | 192.0.2.80 | ✅ |
| FO-02 CORE-SW01 chết | PC-HAN-V20 | 192.0.2.80 | ✅ |
| FO-02 CORE-SW01 chết | PC-HAN-V60 | 192.0.2.80 | ✅ |
| FO-02 CORE-SW01 chết | PC-DAD-V30 | 192.0.2.80 | ✅ |
| FO-02 CORE-SW01 chết | HCMC-AUTO01 | 10.2.255.1 | ✅ |
| FO-02 CORE-SW01 chết | HCMC-AUTO01 | 10.3.255.1 | ✅ |
| FO-03 RTR01 mất ISP-A | PC-HQ-V20 | PC-HAN-V20 | ✅ |
| FO-03 RTR01 mất ISP-A | PC-HQ-V30 | PC-DAD-V30 | ✅ |
| FO-03 RTR01 mất ISP-A | PC-HQ-V10 | 192.0.2.80 | ✅ |
| FO-03 RTR01 mất ISP-A | PC-HQ-V50 | 192.0.2.80 | ✅ |
| FO-03 RTR01 mất ISP-A | PC-HAN-V20 | 192.0.2.80 | ✅ |
| FO-03 RTR01 mất ISP-A | PC-HAN-V60 | 192.0.2.80 | ✅ |
| FO-03 RTR01 mất ISP-A | PC-DAD-V30 | 192.0.2.80 | ✅ |
| FO-03 RTR01 mất ISP-A | HCMC-AUTO01 | 10.2.255.1 | ✅ |
| FO-03 RTR01 mất ISP-A | HCMC-AUTO01 | 10.3.255.1 | ✅ |
| FO-04 Hà Nội mất ISP-A | PC-HQ-V20 | PC-HAN-V20 | ✅ |
| FO-04 Hà Nội mất ISP-A | PC-HQ-V30 | PC-DAD-V30 | ✅ |
| FO-04 Hà Nội mất ISP-A | PC-HQ-V10 | 192.0.2.80 | ✅ |
| FO-04 Hà Nội mất ISP-A | PC-HQ-V50 | 192.0.2.80 | ✅ |
| FO-04 Hà Nội mất ISP-A | PC-HAN-V20 | 192.0.2.80 | ✅ |
| FO-04 Hà Nội mất ISP-A | PC-HAN-V60 | 192.0.2.80 | ✅ |
| FO-04 Hà Nội mất ISP-A | PC-DAD-V30 | 192.0.2.80 | ✅ |
| FO-04 Hà Nội mất ISP-A | HCMC-AUTO01 | 10.2.255.1 | ✅ |
| FO-04 Hà Nội mất ISP-A | HCMC-AUTO01 | 10.3.255.1 | ✅ |
| Đà Nẵng mất ISP-A | PC-HQ-V20 | PC-HAN-V20 | ✅ |
| Đà Nẵng mất ISP-A | PC-HQ-V30 | PC-DAD-V30 | ✅ |
| Đà Nẵng mất ISP-A | PC-HQ-V10 | 192.0.2.80 | ✅ |
| Đà Nẵng mất ISP-A | PC-HQ-V50 | 192.0.2.80 | ✅ |
| Đà Nẵng mất ISP-A | PC-HAN-V20 | 192.0.2.80 | ✅ |
| Đà Nẵng mất ISP-A | PC-HAN-V60 | 192.0.2.80 | ✅ |
| Đà Nẵng mất ISP-A | PC-DAD-V30 | 192.0.2.80 | ✅ |
| Đà Nẵng mất ISP-A | HCMC-AUTO01 | 10.2.255.1 | ✅ |
| Đà Nẵng mất ISP-A | HCMC-AUTO01 | 10.3.255.1 | ✅ |
| EDGE-RTR01 chết | PC-HQ-V20 | PC-HAN-V20 | ✅ |
| EDGE-RTR01 chết | PC-HQ-V30 | PC-DAD-V30 | ✅ |
| EDGE-RTR01 chết | PC-HQ-V10 | 192.0.2.80 | ✅ |
| EDGE-RTR01 chết | PC-HQ-V50 | 192.0.2.80 | ✅ |
| EDGE-RTR01 chết | PC-HAN-V20 | 192.0.2.80 | ✅ |
| EDGE-RTR01 chết | PC-HAN-V60 | 192.0.2.80 | ✅ |
| EDGE-RTR01 chết | PC-DAD-V30 | 192.0.2.80 | ✅ |
| EDGE-RTR01 chết | HCMC-AUTO01 | 10.2.255.1 | ✅ |
| EDGE-RTR01 chết | HCMC-AUTO01 | 10.3.255.1 | ✅ |
| ACC-SW01 mất uplink chính | PC-HQ-V20 | PC-HAN-V20 | ✅ |
| ACC-SW01 mất uplink chính | PC-HQ-V30 | PC-DAD-V30 | ✅ |
| ACC-SW01 mất uplink chính | PC-HQ-V10 | 192.0.2.80 | ✅ |
| ACC-SW01 mất uplink chính | PC-HQ-V50 | 192.0.2.80 | ✅ |
| ACC-SW01 mất uplink chính | PC-HAN-V20 | 192.0.2.80 | ✅ |
| ACC-SW01 mất uplink chính | PC-HAN-V60 | 192.0.2.80 | ✅ |
| ACC-SW01 mất uplink chính | PC-DAD-V30 | 192.0.2.80 | ✅ |
| ACC-SW01 mất uplink chính | HCMC-AUTO01 | 10.2.255.1 | ✅ |
| ACC-SW01 mất uplink chính | HCMC-AUTO01 | 10.3.255.1 | ✅ |
| HANOI-SW01 chết | PC-HQ-V30 | PC-DAD-V30 | ✅ |
| HANOI-SW01 chết | PC-HQ-V10 | 192.0.2.80 | ✅ |
| HANOI-SW01 chết | PC-HQ-V50 | 192.0.2.80 | ✅ |
| HANOI-SW01 chết | PC-HAN-V60 | 192.0.2.80 | ✅ |
| HANOI-SW01 chết | PC-DAD-V30 | 192.0.2.80 | ✅ |
| HANOI-SW01 chết | HCMC-AUTO01 | 10.2.255.1 | ✅ |
| HANOI-SW01 chết | HCMC-AUTO01 | 10.3.255.1 | ✅ |

## Lint file cấu hình

- Không có lỗi.
