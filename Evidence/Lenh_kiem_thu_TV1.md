# Lệnh kiểm thử và thu bằng chứng – Thành viên 1 (Step 3–4)

Phạm vi: 11 test thuộc TV1 trong `Evidence/Verification_Matrix.xlsx` (L2-01…L2-06, FH-01…FH-05).
**Chưa test nào được chạy trên lab thật.** Cột "Kết quả thực tế" để trống: điền sau khi chạy, không điền trước.

Quy tắc lưu bằng chứng (theo `Evidence/README.md` của repo):
- Tên file: `<ID>_<hostname>_<nội dung>.txt`, ví dụ `L2-03_HCMC-CORE-SW01_show-etherchannel-summary.txt`.
- Mỗi capture phải thấy **prompt hostname + lệnh + kết quả**. Lưu vào `Evidence/L2/` hoặc `Evidence/FHRP_DHCP/`.
- Ghi thời điểm (UTC) khi test failover; dùng `show clock` nếu đã có NTP.

Thiết bị thử: `PC-HQ-V10` (ACC-SW01 Gi0/3), `PC-HQ-V20` (Gi1/0), `PC-HQ-V30` (Gi1/1), `PC-HQ-V40/V50/V80` (ACC-SW02),
`PC-HAN-V20` (HANOI-RND-SW01 Gi0/3), `PC-HAN-V60` (SW02 Gi0/3), `PC-DAD-V30/V40/V80` (DANANG-LOG-SW01 Gi0/1–0/3). Đều là VPCS.

---

## Step 3 – Layer 2

### L2-01 VLAN database  (mọi switch)
```
show vlan brief
```
Kỳ vọng:
| Thiết bị | VLAN phải có | Không được có |
|---|---|---|
| HCMC-CORE-SW01/02, HANOI-RND-SW01/02 | 10,20,30,40,50,60,70,80,90,99, **900**, 998, 999 | 41–45 |
| HCMC-ACC-SW01/02 | 10,20,30,40,50,60,70,80,90,99, 998, 999 | 900 |
| DANANG-LOG-SW01 | 10,20,30,40,41,42,43,44,45,50,60,70,80,90,99, 998, 999 | 900 (một switch, không Po1) |

Tên VLAN đúng theo `IP_Schema.xlsx` (ví dụ HCMC VLAN 40 = `IOT_BUILDING`, Hanoi VLAN 40 = `IOT_LAB`, Da Nang VLAN 40 = `IOT_TRACKING`).
Cổng không dùng nằm trong VLAN 999 (xem L2-06).

Kết quả thực tế: ______________________  Trạng thái: ☐ PASS ☐ FAIL  Người test/ngày: ____________

### L2-02 Trunk 802.1Q  (core + access)
```
show interfaces trunk
```
Kỳ vọng: trạng thái `trunking`, **Native vlan 998**; "allowed" = đúng danh sách VLAN thiết kế.
- Trên `Port-channel1`: có thêm VLAN **900**.
- Trên trunk core→access (Gi1/0, Gi1/1) và access→core (Gi0/0, Gi0/1): **không** có VLAN 900.

Kết quả thực tế: ______________________  Trạng thái: ☐ PASS ☐ FAIL

### L2-03 LACP EtherChannel  (HCMC-CORE-SW01/02 và HANOI-RND-SW01/02)
```
show etherchannel summary
show lacp neighbor
show interfaces port-channel 1 trunk
```
Kỳ vọng: `Po1(SU)`, protocol `LACP`; hai cổng thành viên cờ `(P)` (HCMC: Gi0/2, Gi0/3; Hanoi: Gi0/1, Gi0/2);
`show lacp neighbor` thấy đối tác là switch còn lại của site.

Kết quả thực tế: ______________________  Trạng thái: ☐ PASS ☐ FAIL

### L2-04 Root bridge bị ép  (cả 2 core + access)
```
show spanning-tree vlan 10
show spanning-tree vlan 99
show spanning-tree summary
show spanning-tree root
```
Kỳ vọng:
- CORE-SW01: `This bridge is the root`; **Priority 4106** với VLAN 10 (4096 + system-id-extension 10; VLAN 99 sẽ là 4195).
- CORE-SW02: priority 8202 (VLAN 10); là root thứ hai.
- ACC: Root port = cổng nối CORE-SW01; cổng nối CORE-SW02 = `Altn BLK` (alternate/blocking).
- Cổng core nối access: `Desg`, bật root guard (`show spanning-tree inconsistentports` rỗng).
- HSRP active (FH-01) trùng root của cùng VLAN.

Kết quả thực tế: ______________________  Trạng thái: ☐ PASS ☐ FAIL

### L2-05 Failover uplink (RSTP)
1. Trên `PC-HQ-V10` (sau khi đã có IP, xem FH-03): `ping 10.1.0.1 -t` (VIP gateway).
2. Trên `HCMC-ACC-SW01`: `show spanning-tree vlan 10` → xác định root port (Gi0/0 nối CORE-SW01).
3. `configure terminal` → `interface Gi0/0` → `shutdown`. Ghi thời điểm.
4. Quan sát số gói mất và thời gian hồi phục; xác nhận Gi0/1 chuyển sang `Root FWD`.
5. `no shutdown` để khôi phục; ghi hành vi khi quay lại.

Lưu ý EVE-NG: shutdown một đầu không làm đầu kia xuống (link ảo). Phía core có thể phải chờ BPDU timeout (≈6 s)
mới biết đường cũ đã chết, nên thời gian mất gói thực tế có thể lớn hơn phía access. **Ghi số đo thật**, không ghi số ước lượng.

Kết quả thực tế (gói mất / giây): ______________________  Trạng thái: ☐ PASS ☐ FAIL

### L2-06 Cổng không dùng
```
show interfaces status
show vlan brief
```
Kỳ vọng: cổng không dùng ở trạng thái `disabled`, VLAN `999`. Danh sách:
ACC-SW01/02 và CORE-SW01/02: Gi1/2, Gi1/3 · HANOI-RND-SW01/02 và DANANG-LOG-SW01: Gi1/0–Gi1/3.

Kết quả thực tế: ______________________  Trạng thái: ☐ PASS ☐ FAIL

---

## Step 4 – FHRP, DHCP, DNS

### FH-01 Trạng thái HSRP và preempt  (CORE-SW01/02, HANOI-RND-SW01/02)
```
show standby brief
show standby vlan 10
```
Kỳ vọng:
- Nhóm IPv4 = số VLAN (10, 20, …); nhóm IPv6 = 1000 + VLAN (1010, 1020, …). **Phiên bản 2**.
- SW01: `Active`, priority 110, có `P` (preempt); SW02: `Standby`, priority 100.
- VIP IPv4 = địa chỉ đầu tiên của subnet (ví dụ 10.1.0.1); VIP IPv6 = `…::1`.
- Da Nang: không có HSRP, `show ip interface brief | include Vlan` thấy SVI = `.1`.

Kết quả thực tế: ______________________  Trạng thái: ☐ PASS ☐ FAIL

### FH-02 Chuyển gateway khi SW01 lỗi
1. `PC-HQ-V10`: `ping 10.1.0.1 -t`.
2. Trên `HCMC-CORE-SW01`: `interface Vlan10` → `shutdown` (hoặc shutdown cả Gi1/0, Gi1/1, Po1 để mô phỏng mất node; hoặc `reload`).
3. Trên `HCMC-CORE-SW02`: `show standby brief` → phải thành `Active` (hold time 3 s).
4. `no shutdown` trên SW01: sau `preempt delay minimum 30` SW01 lấy lại `Active`.

Kỳ vọng: mất gói ≲ hold time (mục tiêu < 10 s). Ghi số gói mất, thời điểm Active đổi, thời điểm preempt lại.

Kết quả thực tế: ______________________  Trạng thái: ☐ PASS ☐ FAIL

### FH-03 DHCP tại HQ
Trên VPCS:
```
PC-HQ-V10> ip dhcp
PC-HQ-V10> show ip
```
Kỳ vọng: IP trong 10.1.0.11 – 10.1.3.249, mask /22, gateway 10.1.0.1, DNS 10.1.160.10.
Lặp lại với `PC-HQ-V20` (10.1.16.x), `V30` (10.1.32.x), `V40` (10.1.64.x), `V50` (10.1.128.x, lease 2 h), `V80` (10.1.144.x).
Trên SRV01: `journalctl -u dnsmasq | grep -E "DHCP(DISCOVER|OFFER|ACK)"`.

Nếu không nhận IP sau khi TV3 bật DHCP snooping: xem mục "Sự cố thường gặp" trong `README_TV1.md`.

Kết quả thực tế: ______________________  Trạng thái: ☐ PASS ☐ FAIL

### FH-04 DHCP relay ở chi nhánh  (cần TV2 đã có định tuyến hai chiều HQ ↔ chi nhánh)
```
PC-HAN-V20> ip dhcp          (kỳ vọng 10.2.16.x/21, gateway 10.2.16.1)
PC-HAN-V60> ip dhcp          (kỳ vọng 10.2.48.x/22, gateway 10.2.48.1)
PC-DAD-V30> ip dhcp          (kỳ vọng 10.3.32.x/22, gateway 10.3.32.1)
PC-DAD-V40> ip dhcp          (kỳ vọng 10.3.64.x/21)
```
Trên SRV01 log phải thấy yêu cầu đến "via 10.2.16.2" (hoặc .3), "via 10.3.32.1" (giaddr = địa chỉ SVI của VLAN).
Nếu không có lease: kiểm tra `ping 10.1.160.10 source Vlan20` từ switch chi nhánh và đường về `10.2.0.0/16` trên HQ (việc của TV2).

Kết quả thực tế: ______________________  Trạng thái: ☐ PASS ☐ FAIL

### FH-05 DNS
Trên một máy có `nslookup`/`dig` (SRV01 hoặc AUTO01):
```
nslookup hcmc-core-sw01.tvi.lab 10.1.160.10      -> 10.1.255.11
nslookup hanoi-rnd-rtr01.tvi.lab 10.1.160.10     -> 10.2.255.1
nslookup 10.1.255.11 10.1.160.10                 -> hcmc-core-sw01.tvi.lab (PTR)
dig AAAA hcmc-core-sw01.tvi.lab @10.1.160.10     -> 2001:db8:1:ff::11
```

Kết quả thực tế: ______________________  Trạng thái: ☐ PASS ☐ FAIL

---

## Kiểm tra chéo trước khi tích hợp (không cần lab)

Chạy từ thư mục gốc gói TV1:
```bash
pip install openpyxl
python3 Tools/check_tv1_configs.py --overlays <repo>/Configurations/Member3_Overlays
python3 Tools/generate_tv1_configs.py --check
```
Kết quả mong đợi: `ĐẠT: cấu hình TV1 nhất quán với IP_Schema.xlsx và overlay TV3.` và `Tất cả file khớp.`
Đây chỉ chứng minh nhất quán giữa file, **không** chứng minh thiết bị chạy đúng.
