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

Switch: dán `Paste_Ready/<switch>.txt` (đã gồm OSPF), tự gõ user/RSA như ghi chú trong file.
ISP: dán `Paste_Ready/ISPA-RTR01.txt`, `ISPB-RTR01.txt`.

Thứ tự đề nghị: ISP -> switch -> router base -> user/RSA/PSK -> router security.

## Kiểm tra sau khi nạp
`show ip ospf neighbor` | `show ip bgp summary` | `show crypto isakmp sa` | `show interfaces Tunnel1` | `show ip nat translations` | `show policy-map interface Gi0/0` | `ping 192.0.2.80 source Loopback0`

## Chưa làm / giới hạn
- Chưa chạy được trên IOS thật: cú pháp như `ipv6 tcp adjust-mss`, `default-information originate` cần thử trên vIOS và sửa nếu IOS báo lỗi.
- T5 (Hanoi-Da Nang, optional) và IPv6 trên link WAN/ISP không được cấu hình (thiết kế đóng IPv6 ra Internet).
- Sau khi lab chạy, ghi đè các `.cfg` bằng `show running-config` đã bỏ bí mật.
