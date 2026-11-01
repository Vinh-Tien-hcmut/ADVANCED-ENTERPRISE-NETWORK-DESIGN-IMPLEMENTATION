# BTL2 TVI – Phần code của Thành viên 1

**Phạm vi (theo `Phan_cong_BTL2_Nhom_3_Thanh_Vien.docx`):** Step 1–4 – kiến trúc/topology, IP, Layer 2, FHRP + DHCP.
Phần "code" của TV1 là cấu hình thiết bị (Step 3, 4) và máy chủ DHCP/DNS tập trung. Hai sơ đồ và `IP_Schema.xlsx` (Step 1–2) giữ nguyên bản trong `Diagrams/`.

> **Trạng thái trung thực:** cấu hình được soạn từ `docs/DESIGN_REFERENCE.md` + `IP_Schema.xlsx`, đã qua kiểm tra offline
> (script trong `Tools/`) và file dnsmasq đã chạy thử bằng dnsmasq thật. **Chưa nạp lên EVE-NG/vIOS-L2**, nên chưa có test PASS nào.
> Sau khi chạy lab, ghi đè các `.cfg` bằng `show running-config` (bỏ bí mật) như đề yêu cầu.

## 1. Đầu ra theo từng nhiệm vụ của TV1

| Nhiệm vụ | Nội dung đã làm | File |
|---|---|---|
| 1.1 Topology | Hai sơ đồ Draw.io (nguyên bản repo) | `Diagrams/*.drawio` |
| 1.2 IPv4 VLSM + IPv6 | Bảng IP (nguyên bản repo); cấu hình lấy dữ liệu trực tiếp từ bảng này | `Diagrams/IP_Schema.xlsx` |
| 1.3 VLAN + trunk | VLAN đúng tên từng site, trunk 802.1Q native 998, VLAN 900 chỉ trên Po1, cổng không dùng → VLAN 999 + shutdown | `Configurations/*/<switch>.cfg` |
| 1.4 EtherChannel + STP | Po1 LACP `mode active` giữa 2 switch của site; Rapid-PVST+; SW01 priority 4096, SW02 8192, access 61440; root guard trên trunk core→access; PortFast + BPDU Guard cổng access | như trên |
| 1.5 HSRP + DHCP | SVI dual-stack; HSRPv2 (IPv4 nhóm = VLAN, IPv6 nhóm = 1000+VLAN), priority 110/100, preempt, timer 1/3 s; `ip helper-address 10.1.160.10`; DHCP/DNS tập trung tại `HCMC-SRV01` | `.cfg` + `HCMC-SRV01_dhcp-dns.conf`, `HCMC-SRV01_setup.sh` |
| Nền L3 cho TV2 | `ip routing`, Loopback0, cổng routed /30, SVI VLAN 900 (đúng địa chỉ trong bảng P2P) | `.cfg` |

## 2. Cấu trúc gói

```
README_TV1.md
Configurations/                      (cùng đường dẫn với repo: copy đè lên skeleton)
  HQ_Startup_Configs/    HCMC-CORE-SW01, HCMC-CORE-SW02, HCMC-ACC-SW01, HCMC-ACC-SW02 (.cfg)
                         HCMC-SRV01_dhcp-dns.conf   (dnsmasq: DHCPv4 + DHCPv6 stateless + DNS)
                         HCMC-SRV01_setup.sh        (đặt IP, cài dnsmasq/chrony/rsyslog)
  Hanoi_Startup_Configs/ HANOI-RND-SW01, HANOI-RND-SW02 (.cfg)
  DaNang_Startup_Configs/ DANANG-LOG-SW01 (.cfg)
Paste_Ready/                         cùng nội dung các .cfg nhưng chỉ còn lệnh ASCII, không chú thích -> dán vào console
Evidence/Lenh_kiem_thu_TV1.md        lệnh, kỳ vọng, ô điền kết quả cho L2-01…L2-06, FH-01…FH-05
Tools/generate_tv1_configs.py        sinh toàn bộ file trên từ IP_Schema.xlsx
Tools/check_tv1_configs.py           kiểm tra chéo với IP_Schema.xlsx và overlay TV3
Diagrams/                            nguyên bản từ repo (cần cho Tools/)
```

Các `.cfg` TV1 **chỉ chứa phần TV1**. Cuối mỗi file có chỗ đánh dấu cho Step 5–6 (TV2) và overlay Step 7–8 (TV3).
Nếu copy đè lên skeleton gốc thì các dòng TODO của TV2/TV3 trong skeleton sẽ mất; TV2 nên đưa phần OSPF/BGP của mình vào đúng chỗ đánh dấu.

## 3. Quyết định thiết kế chính

| Chủ đề | Lựa chọn | Lý do |
|---|---|---|
| STP | Rapid-PVST+, root ép bằng `priority` | Test L2-04 yêu cầu root cố định; access switch không bao giờ làm root |
| HSRP ↔ STP | SW01 vừa là root vừa là HSRP active cho **mọi** VLAN | Tránh lưu lượng đi vòng qua Po1 |
| HSRP phiên bản 2 | Bắt buộc | Nhóm IPv6 > 255; khớp ngoại lệ `224.0.0.102:1985` và `ff02::66:2029` trong ACL của TV3 |
| Nhóm HSRP IPv6 | `1000 + VLAN` | IPv4 và IPv6 không dùng chung số nhóm trong một interface |
| Preempt | `preempt delay minimum 30` | SW01 quay lại sau khi định tuyến kịp hội tụ, tránh blackhole ngắn |
| Timer HSRP | hello 1 s / hold 3 s | Lab EVE-NG không báo link-down cho peer nên timer quyết định thời gian failover |
| Trunk | native VLAN 998, `nonegotiate`, danh sách allowed cắt gọn; VLAN 900 chỉ ở Po1 | Giảm VLAN hopping; transit L3 không lọt ra access |
| DHCP | Server tập trung ở HQ; mọi SVI người dùng/IoT/guest/voice/WLAN có helper; VLAN 90/99 tĩnh | Theo đề. Scope chọn theo `giaddr` (địa chỉ SVI) |
| Da Nang | 1 L3 switch: SVI = gateway `.1`, không HSRP | Điểm lỗi đơn – nêu trong mục Limitations của báo cáo |
| IPv6 | SLAAC (RA) + DHCPv6 stateless cho DNS (`other-config-flag` + relay) | Theo `IPv6_Plan` |

## 4. Cách dùng

### 4.1 Dựng lab (theo `docs/LAB_BRINGUP.md`)
1. Đấu dây đúng bảng cổng ở đầu mỗi file `.cfg`.
2. Khởi động theo lô 3–5 node: cores → access → branches → SRV01.
3. Trên từng switch, qua console, **nhập tay** (không đưa vào Git): `crypto key generate rsa modulus 2048`,
   `ip ssh version 2`, `username <tên> privilege 15 secret <mật khẩu>`.
4. `configure terminal`, dán nội dung `Paste_Ready/<hostname>.txt`. Dừng nếu IOS báo `% Invalid input`.
5. `write memory` sau khi test cơ bản qua.

Thứ tự khuyến nghị: CORE-SW01 → CORE-SW02 → ACC-SW01/02 → SRV01 → Hanoi → Da Nang.

### 4.2 Máy chủ HCMC-SRV01
Đặt `HCMC-SRV01_dhcp-dns.conf` và `HCMC-SRV01_setup.sh` cùng thư mục rồi chạy `sh HCMC-SRV01_setup.sh` bằng root
(cần Internet tạm thời để `apt`). Script đặt IP 10.1.160.10/24 + `2001:db8:1:90::10/64`, cài `dnsmasq chrony rsyslog`, chạy `dnsmasq --test`.
Kiểm tra: `journalctl -u dnsmasq -f`.

### 4.3 Tích hợp với TV2 và TV3
- **TV2:** thêm OSPF/OSPFv3 lên Loopback0, các cổng routed và `Vlan900`; để các SVI người dùng ở `passive-interface`.
  FH-04 (DHCP chi nhánh) chỉ chạy được khi HQ ↔ chi nhánh có định tuyến hai chiều.
- **TV3:** nạp overlay `Member3_Overlays/<hostname>.cfg` **sau** khi nền TV1 chạy. Hai bên không dùng chung phần cấu hình:
  TV1 lo VLAN/trunk/STP/SVI/HSRP/helper; TV3 lo AAA, ACL, snooping, DAI, port-security, QoS.
  Cổng access TV1 đã bật PortFast + BPDU Guard, TV3 bổ sung port-security trên đúng các cổng đó.
- Trước khi TV2 xong, vẫn test được trong HQ: L2-01…06, FH-01…03, FH-05 (SRV01 cùng switch, SVI nối trực tiếp VLAN 90 và VLAN người dùng).

### 4.4 Sinh lại cấu hình khi đổi thiết kế
Sửa `IP_Schema.xlsx` (hoặc bảng cổng trong `DEVICES` ở `Tools/generate_tv1_configs.py`) rồi:
```bash
pip install openpyxl
python3 Tools/generate_tv1_configs.py
python3 Tools/check_tv1_configs.py --overlays <repo>/Configurations/Member3_Overlays
```
Hai script không chứa mật khẩu. Đừng sửa tay `.cfg` mà quên sinh lại, vì `generate_tv1_configs.py --check` sẽ báo lệch.

## 5. Những gì đã kiểm tra offline (và giới hạn)

- `check_tv1_configs.py`: **đạt** – VLAN/tên, STP priority, trunk/native/allowed, Po1, cổng access, SVI IPv4/IPv6 đúng subnet,
  VIP HSRP = gateway, priority 110/100, helper-address, không trùng IP (128 địa chỉ), 29 scope DHCP khớp schema,
  bản ghi DNS cho mọi thiết bị, VLAN access và VLAN snooping của overlay TV3 khớp.
  Đã thử đột biến (sửa priority, helper, IP) và script bắt được lỗi.
- `dnsmasq --test`: cú pháp đạt. Gửi DHCPDISCOVER giả có `giaddr` (relay) cho HQ VLAN 10/50/80, Hanoi VLAN 20, Da Nang VLAN 41/50:
  mỗi yêu cầu nhận offer trong **đúng dải và đúng router**; VLAN 80 có option 66/150; VLAN 90 (tĩnh) không có scope.
- **Chưa kiểm chứng:** cú pháp trên vIOS-L2 thật, HSRP IPv6, `ipv6 dhcp relay destination`, DHCPv6 stateless qua relay của dnsmasq,
  LACP/RSTP và số đo failover. Phải test trên lab và ghi vào `Verification_Matrix.xlsx`.

## 6. Sự cố thường gặp

| Hiện tượng | Xử lý |
|---|---|
| `switchport trunk encapsulation dot1q` báo Invalid | Image chỉ hỗ trợ dot1q: xóa dòng này, các lệnh trunk khác giữ nguyên |
| `ipv6 dhcp relay destination` hoặc `standby … ipv6` báo Invalid | Image không hỗ trợ: bỏ dòng, SLAAC vẫn chạy; ghi giới hạn vào báo cáo, không tuyên bố đã triển khai |
| Po1 `(SD)`/`(s)` suspended | Hai đầu phải cùng mode trunk, native 998, allowed vlan; đầu kia phải `channel-group 1 mode active` |
| PC không nhận DHCP sau khi TV3 bật snooping | Overlay TV3 đã có `no ip dhcp snooping information option`; kiểm tra cổng uplink là `trust` và `show ip dhcp snooping binding` |
| HSRP flap / hai switch cùng Active | ACL của TV3 chặn HSRP hello: cần `permit udp … eq 1985 host 224.0.0.102` (đã có trong overlay); kiểm tra Po1 up |
| DHCP chi nhánh không có lease | Thiếu đường về `10.2.0.0/16`, `10.3.0.0/16` trên HQ (TV2) hoặc ACL; thử `ping 10.1.160.10 source VlanX` từ switch chi nhánh |

## 7. Kịch bản demo 5 phút của TV1 (0:00–5:00 trong kịch bản 15 phút)

1. (0:00–2:00) Mở `Physical_Topology` và `Logical_Topology`: 3 site, vùng tin cậy, quy tắc đánh số `10.<site>.0.0/16`; mở `IP_Schema.xlsx` chỉ ra VLSM và dự phòng tăng trưởng.
2. (2:00–3:00) `show vlan brief`, `show interfaces trunk`, `show etherchannel summary`, `show spanning-tree vlan 10` trên CORE-SW01: root bị ép, Po1 `(SU)`.
3. (3:00–4:00) `show standby brief` trên hai core; trên `PC-HQ-V10`: `ip dhcp`, `show ip`; trên SRV01 log DHCP; `ping 10.1.0.1 -t`.
4. (4:00–5:00) Shutdown `Vlan10` trên CORE-SW01 khi đang ping: SW02 lên Active, đọc số gói mất; `no shutdown` và nhắc preempt sau 30 s.
   Chỉ nói những gì đã tái hiện được trong lab; đề trừ điểm nếu failover trong báo cáo không lặp lại được khi demo.

## 8. Lưu ý nhất quán và liêm chính

- **Đã sửa trong `Diagrams/IP_Schema.xlsx`:** với Da Nang, cột "Primary SVI (.2)" (IPv4 và IPv6) từng ghi `.2` trong khi thiết kế dùng SVI = gateway `.1` (một switch, không HSRP); nay đã đổi thành `.1`. `check_tv1_configs.py` kiểm tra điều này.
- README của repo cảnh báo giảng viên kiểm tra trùng tên thiết bị và hash script giữa các nhóm. Cấu hình ở đây sinh từ bảng mẫu của repo;
  nếu nhóm đổi tên thiết bị/địa chỉ, hãy sửa `IP_Schema.xlsx` và `DEVICES` trong script rồi sinh lại để mọi tài liệu cùng thay đổi.
- Mật khẩu, khóa RSA, PSK không có trong gói này; chỉ có chỗ giữ chỗ trong chú thích.
