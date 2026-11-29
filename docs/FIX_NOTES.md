# Bản sửa lỗi cấu hình (FIX_NOTES)

## Đã sửa gì
| # | Lỗi | Cách sửa |
|---|---|---|
| 1 | 4 file router chỉ là skeleton, thiếu hostname và IP cổng LAN | `Tools/build_fix_configs.py` sinh `hostname` + IP/IPv6 từ `Diagrams/IP_Schema.xlsx`, ghép với Member2 -> `Generated/*_Startup_Configs/<router>.cfg` và `Paste_Ready/<router>_1_base_routing.txt` |
| 2 | Switch L3 không có OSPF | Thêm OSPFv2/OSPFv3 (area 0, p2p, hello 1/dead 3, passive SVI) vào 5 switch (cfg + Paste_Ready) |
| 3 | ISPA/ISPB trống | Viết đủ eBGP, `default-originate` cho khách, peering ISP-ISP, loopback Internet 192.0.2.80 / 192.0.2.53 |
| 4 | NAT khai báo 2 lần (Member2 + Member3) | Áp commit `8ea65a0`: Member3 không còn sinh NAT; overlay đã sinh lại |
| 5 | IPv6 loopback router `:ffff::` lệch IP_Schema | Sửa generator -> `2001:db8:<site>:ff::x` |
| 6 | IPv6 tunnel `fe:N::` lệch IP_Schema | Sửa generator -> `2001:db8:0:1::0..7/127` |
| 7 | ACL VLAN 99 chặn NTP/syslog của switch truy cập | Thêm `permit udp <mgmt> host 10.1.160.10 eq 123 / 514` |
| 8 | PSK IPsec nằm rõ trong repo | Thay bằng dòng chú thích; gõ tay khi nạp |
| 9 | Test `test_subnets_match_existing_topology` lỗi | Kiểm theo `ip address <ip> <mask>` |
| 10 | BGP timers 3/9 khác tài liệu | Cập nhật DESIGN_REFERENCE |
| 11 | ZBF chặn echo-reply nên ping do router phát ra WAN/Internet luôn fail | Thêm `permit icmp any host <WAN> echo-reply` vào `M3-WAN-SELF` |
| 12 | Trả lời DHCP relay về giaddr của switch HSRP kia bị `deny ip any any` trên SVI | Thêm `permit udp host 10.1.160.10 eq bootps <subnet> eq bootps` vào ACL IPv4 của VLAN client |
| 13 | `permit icmp any ff02::2 router-solicitation` sai cú pháp IOS (thiếu `/128`) | Đổi thành `ff02::2/128` |
| 14 | `Paste_Ready` không có overlay bảo mật của 7 switch (ACL/snooping/DAI/port-security không được nạp) | Sinh thêm `Paste_Ready/<switch>_2_security.txt` |
| 15 | Trên EVE-NG CE (26 node / 4 vCPU), OSPF HCMC hello 1 / dead 3 liên tục flap (`EXSTART`, mất default route); STP lỡ BPDU gây loop L2 | Chỉ khi chạy lab (không `write memory`): OSPF hello 3 / dead 12 trên 12 cổng OSPF của CORE-SW01/02, EDGE-RTR01/02; tạm `shutdown` Gi0/1 của 2 ACC; `no logging console`. Thiết kế giữ 1/3 cho phần cứng thật |
| 16 | Dán config qua console rớt dòng `switchport access vlan` (gặp ở ACC-SW01, ACC-SW02, DANANG-LOG-SW01; cổng PC/server nằm VLAN 1). HANOI-RND-SW01 còn rớt `channel-group 1` và `allowed vlan` trên Gi0/1-2 (trunk allowed `none`, không có Po1). Ví dụ ACC-SW01 (Gi0/2 SRV01, Gi0/3, Gi1/0, Gi1/1 về VLAN 1): CORE-SW01 ARP `Incomplete` tới 10.1.160.10, mọi DHCP fail | Gõ lại `switchport access vlan 90/10/20/30` + `no ip dhcp snooping information option` + trust Gi0/0, rồi `write memory` |
| 17 | IOSvL2 vừa bật DHCP snooping vừa làm relay (CORE-SW01): DISCOVER tới SVI nhưng không được relay (tcpdump trên SRV01: 0 gói) | Khi chạy lab: `no ip dhcp snooping` trên CORE-SW01 (không lưu). Snooping/DAI vẫn chạy ở ACC-SW01 (lớp truy cập), SE-04/SE-05 không ảnh hưởng |
| 18 | Dán console rớt dòng (#16) không có cách phát hiện ngoài kiểm tay | `Automation/deploy_config.py`: đẩy qua SSH theo khối, đọc lại running-config, báo `DRIFT` các dòng quan trọng (access vlan, channel-group, allowed vlan, ACL, HSRP, OSPF...) và chỉ `write memory` khi không lệch |
| 19 | Evidence chụp tay, dễ thiếu/lệch tên | `Automation/evidence_plan.yaml` + `collect_evidence.py`: chỉ lệnh show/ping, che bí mật, đặt tên `<ID>_<HOST>_<lệnh>.txt` |
| 20 | Bảo mật thiếu RADIUS, NTP auth, CoPP, chống giả mạo WAN, IPv6 FHS | Bật bằng `features` trong `security_model.yaml` (xem SECURITY_POLICY "Nâng cấp 20/11"); khóa RADIUS/NTP chỉ là `<RADIUS_KEY>`/`<NTP_KEY>` gõ tay; SRV01 cài bằng `HQ_Startup_Configs/HCMC-SRV01_radius_ntp_setup.sh` |
| 22 | Cấu hình TV2 mới (BFD với ISP, T5) bị ZBF của TV3 chặn: `M3-WAN-SELF` không có BFD, Tunnel3 không thuộc zone, chưa mở IKE/ESP Hà Nội - Đà Nẵng | Cờ `bfd_wan` và `t5` trong `security_model.yaml`; sinh lại overlay và `Paste_Ready/*RTR*_2_security.txt` |
| 23 | `offline_ping_sim.py` đọc `ip route ... <nh> 250 track 101` thành next-hop `101`, bỏ qua AD nên route dự phòng đè route BGP | Đọc đúng `[intf] [nh] [AD] [track N]`; IP SLA coi là up khi cổng ra up |
| 21 | Không có kiểm tra tự động khi push | `.github/workflows/ci.yml`: unittest, `render_security.py --check`, Paste_Ready khớp generator, offline ping sim, `Tools/secret_scan.py` |
| 24 | Timer OSPF hello 1/dead 3 trên switch lệch với thiết kế BFD của TV2 | `build_fix_configs.py`: switch dùng timer mặc định + BFD 300 ms x 3 (OSPFv2/v3); router có `bfd interval` trên cổng LAN. Cần nạp CÙNG LÚC với router đã sinh lại (timer hai đầu phải khớp) |
| 25 | HSRP không giảm priority khi mất ISP/WAN | `generate_tv1_configs.py`: `track 20 ip route 0.0.0.0 ... reachability`, `standby <nhóm> track 20 decrement 20` (IPv4 + IPv6) |
| 26 | DHCP snooping + relay trên cùng switch L3 (xem #17) | Thêm `ip dhcp relay information trust-all` + `ip dhcp snooping information option allow-untrusted`; chưa thử trên lab, xem `docs/TV1_UPGRADE.md` |
| 27 | Không có công cụ kiểm IP Loopback/Tunnel router so với schema | `Tools/check_wan_vs_schema.py` (hiện báo lệch IPv6 do generator của TV2, xem báo cáo gửi TV2) |
| 28 | Track 20 (#25) gần như không bao giờ Down: core vẫn học default qua OSPF trên Vlan900 từ switch kia | `generate_tv1_configs.py`: `track 21/22 interface <cổng routed> line-protocol` + `track 20 list boolean or` (Down khi mất HẾT cổng lên router biên) |
| 29 | ISPA/ISPB không có BFD nên phiên `fall-over bfd` của router TVI không lên | `build_fix_configs.py`: `bfd interval 300 min_rx 300 multiplier 3` trên cổng tới khách hàng + `neighbor <ip> fall-over bfd` |
| 30 | T5 làm vòng lặp HN<->DN khi HQ chỉ còn RTR02 | `tv2_routing_generator.py`: route-map `RM_T5_IN` chỉ nhận prefix site đầu kia, LP 250. Mô phỏng 218/218 |
| 31 | vIOS-L2 không có lệnh `bfd` trên SVI (`% Invalid input` trên Vlan900, lab 26/11): đường core-core chỉ có OSPF timer mặc định | Thêm link routed core-core Gi1/3 <-> Gi1/3 (IP_Schema H6 `10.1.254.24/30`, N3 `10.2.254.12/30`): `generate_tv1_configs.py` (`xroute`), `build_fix_configs.py` (OSPF p2p, `ip ospf cost 50`, BFD; Vlan900 bỏ BFD, giữ làm dự phòng), `security_model.yaml` bỏ Gi1/3 khỏi `unused` (overlay cũ sẽ shutdown cổng này). Mô phỏng 222/222 |
| 32 | Lab 26/11: Po1 chỉ còn Gi0/2 lên `(P)`, Gi0/3 một chiều -> loop L2 và hai core cùng HSRP Active khi CPU host quá tải | Khi chạy lab: `shutdown` Gi0/3 trên 2 core HCMC và Gi0/1 (uplink sang SW02) trên 2 ACC; `no logging console` trên core. Không lưu vào thiết kế |
| 33 | EVE CE 4 vCPU: vIOS-L2 báo `CPU hog` ở STP/BFD, lỡ BPDU | Lab: BFD switch `999 ms x 3` (tối đa 999, `1000` báo invalid). Thiết kế giữ 300 ms x 3 |
| 34 | `deploy_config.py` cắt khối bắt đầu bằng `exit` -> netmiko rời config mode rồi đăng xuất (`Socket is closed` ở EDGE-RTR01/02) | `chunks()` không mở khối bằng `exit`/`end`; ghi `REJECTED <lệnh> -> %...` và dừng trừ khi `--continue-on-error`. Test trong `test_tv3_upgrades.py` |
| 35 | Dán file nâng cấp: vIOS-L2 không có `ipv6 access-list resequence`; `no timers bgp` trần báo `% Incomplete command` | Bỏ dòng resequence khỏi bản console switch; `Tools/build_lab_upgrade_delta.py` sinh `timers bgp 60 180` |
| 36 | Dán console rớt đoạn: HANOI-RND-SW01 Gi0/0 còn `hello 1/dead 3` (router 10/40, không thành neighbor); Hà Nội thiếu dòng BFD/IKE trong `M3-WAN-SELF` | Dán lại đúng đoạn; kiểm `show ip ospf interface` (Hello/Dead) và `show bfd neighbors` sau mỗi lần dán |
| 37 | Switch chi nhánh chưa có khóa RSA nên SSH từ AUTO01 bị `Connection refused`; NTP `insane` vì đồng hồ vIOS lệch ~4 phút | `crypto key generate rsa general-keys modulus 2048`; `clock set` theo `date -u` của SRV01 rồi chờ đồng bộ |
| 38 | Task 19: running-config thật chưa có trong repo | `auto_provision.py --mode backup` (AUTO01) -> `Tools/import_running_configs.py` che bí mật -> `Configurations/<Site>_Startup_Configs/` (bản generator chuyển sang `Configurations/Generated/`). Khi xuất phát hiện HANOI-RND-RTR01 chưa có TV3 và HCMC-ACC-SW02 thiếu khóa RADIUS/NTP: đã bổ sung và xuất lại. `secret_scan.py` bỏ qua `backups/`, `logs/` (gitignore) và chấp nhận `secret 5 <REDACTED>` |
| 39 | Chụp lại L2-01 (29/11) thấy HCMC-ACC-SW02 Gi0/3 (PC-HQ-V50) và HANOI-RND-SW01 Gi0/3 (PC-HAN-V20) nằm VLAN 1: mất `switchport access vlan` (lỗi vIOS-L2 boot hỏng, đã `write memory` lúc mất nên có cả trong cấu hình xuất 27/11) | Gõ lại `switchport access vlan 50` / `20`, `write memory`, chụp lại `show vlan brief`, backup + import lại 2 máy (29/11, đã xong). Khi backup HANOI-RND-SW01: switch mất khóa RSA (gõ lại `crypto key generate rsa`), OpenSSH mới cần `-o KexAlgorithms=+diffie-hellman-group14-sha1 -o HostKeyAlgorithms=+ssh-rsa` để lưu host key; riêng cặp AUTO01 ↔ loopback 10.2.255.11 bị rơi gói (nghi ECMP phía HCMC) nên backup qua IP Gi0/0 10.2.254.2 bằng inventory tạm `--inventory`. Sau mỗi lần boot kiểm `show vlan brief` trên switch có PC |

## Trình tự nạp lab (mỗi router)
1. Console: tắt bộ gõ tiếng Việt, trả lời `no` ở System Configuration Dialog, `enable`, `configure terminal`.
2. Dán `Paste_Ready/<router>_1_base_routing.txt` (dán từng cụm 30-50 dòng nếu console rớt ký tự).
3. **Gõ tay** (không lưu vào repo):
   ```
   username admin privilege 15 secret <MAT_KHAU>
   crypto key generate rsa modulus 2048
   crypto isakmp key <PSK_CHUNG_CUA_LAB> address <IP peer>   ! các dòng "NHAP TAY" trong file, PSK giống nhau ở cả 2 đầu
   ```
4. Dán `Paste_Ready/<router>_2_security.txt` (AAA/SSH/QoS/ZBF).
5. `write memory`.

Switch: dán `Paste_Ready/<switch>.txt` (đã gồm OSPF), gõ tay user/RSA như ghi chú trong file, rồi dán `Paste_Ready/<switch>_2_security.txt`.
ISP: dán `Paste_Ready/ISPA-RTR01.txt`, `ISPB-RTR01.txt`.

Thứ tự đề nghị: ISP -> switch -> router base -> user/RSA/PSK -> router security -> switch security (sau khi đã test ping nền).

File security của switch dài 120–680 dòng, dán một lần qua console sẽ rớt dòng (ACL không gắn vào SVI, `show ip interface VlanX` báo `not set`). Dán theo phần trong `Paste_Ready/chunks/<switch>_2_security_pNNofMM.txt` (≈50 dòng/phần, mỗi phần bắt đầu `configure terminal` và kết thúc `end`, phần cuối có `write memory`, dán lại nhiều lần vẫn an toàn). Sinh lại: `python Tools/split_paste_ready.py`.

Phải tạo user trước khi dán file security: `aaa new-model` áp cả cho console, thiếu user sẽ bị khóa ngoài.

## Kiểm tra sau khi nạp
`show ip ospf neighbor` | `show ip bgp summary` | `show crypto isakmp sa` | `show interfaces Tunnel1` | `show ip nat translations` | `show policy-map interface Gi0/0` | `ping 192.0.2.80` (nguồn mặc định là IP WAN)

Không dùng `ping 192.0.2.80 source Loopback0`: gói do router phát không qua NAT, ISP không có route về 10.x nên luôn fail. Để thử PAT, ping từ PC.

Ping bị chặn theo chính sách, không phải lỗi: PC ping server `.10` (chỉ mở DNS/NTP/DHCP), khác VLAN nghiệp vụ, IoT/Voice ra Internet, Guest vào nội bộ. Dùng `Evidence/Offline_Ping_Sim.md` làm danh sách kỳ vọng.

Kiểm tra offline (mô phỏng, không thay lab): `python Tools/offline_ping_sim.py --report Evidence/Offline_Ping_Sim.md`

## Chưa làm / giới hạn (cập nhật 29/11)
- Toàn bộ đã nạp và kiểm trên EVE-NG 26-27/11 (gồm nâng cấp 20/11 và T5 Hà Nội-Đà Nẵng): 62 test: 59 PASS, OS-04/OS-06 PASS phần router, SE-10 N-A, xem `Evidence/EVIDENCE_CHECKLIST.md`.
- IPv6 trên link WAN/ISP không cấu hình (thiết kế đóng IPv6 ra Internet).
- Giới hạn image vIOS-L2 15.2(4.0.55)E: không có OSPFv3, IPv6 RA Guard/DHCPv6 Guard, BFD trên SVI -> OS-06 chỉ chứng minh phần router, SE-10 N-A. Overlay nạp bằng `deploy_config.py --continue-on-error` hoặc `features.ipv6_fhs: false`.
- Cấu hình xuất từ lab (27/11, đã che bí mật) nằm ở `Configurations/<Site>_Startup_Configs/`; bản generator (CI so với IP_Schema) ở `Configurations/Generated/`.
