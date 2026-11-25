# Bản sửa lỗi cấu hình (FIX_NOTES)

## Đã sửa gì
| # | Lỗi | Cách sửa |
|---|---|---|
| 1 | 4 file router chỉ là skeleton, thiếu hostname và IP cổng LAN | `Tools/build_fix_configs.py` sinh `hostname` + IP/IPv6 từ `Diagrams/IP_Schema.xlsx`, ghép với Member2 -> `*_Startup_Configs/<router>.cfg` và `Paste_Ready/<router>_1_base_routing.txt` |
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

## Chưa làm / giới hạn
- Chưa chạy được trên IOS thật: cú pháp như `ipv6 tcp adjust-mss`, `default-information originate` cần thử trên vIOS và sửa nếu IOS báo lỗi.
- T5 (Hanoi-Da Nang, optional) và IPv6 trên link WAN/ISP không được cấu hình (thiết kế đóng IPv6 ra Internet).
- Overlay bảo mật mới có IPv6 RA Guard/DHCPv6 Guard: vIOS-L2 15.2(4.0.55)E báo lỗi các dòng này. Dùng `deploy_config.py --continue-on-error` hoặc đặt `features.ipv6_fhs: false`. Các nâng cấp 20/11 chưa được nạp lên EVE-NG.
- Sau khi lab chạy, ghi đè các `.cfg` bằng `show running-config` đã bỏ bí mật.
