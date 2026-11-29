# Checklist nâng cấp lab và chụp evidence (cập nhật 26/11, deadline 01/12 23:59)

Đánh dấu `[x]` khi xong. File dán nằm ở `Paste_Ready/UPGRADE_LAB/<HOST>.txt` (sinh lại bằng
`python Tools/build_lab_upgrade_delta.py`). Ảnh lưu vào `Evidence/<thư mục>/` theo tên ghi sẵn.

## Quy tắc chung (rút ra từ sáng 26/11)
- Dán qua **console**. Trước khi dán, dấu nhắc phải có **`(config)`**: gõ `configure terminal` trước. Dán từng đoạn `! ===== DOAN n =====`.
- Lỗi kiểu "đã tồn tại" thì bỏ qua: `Entry already running` (IP SLA đã có trên lab), dòng trùng. Gặp `Entry already running` thì kiểm tra
  `show ip sla configuration <id> | include Target|frequency`, gõ lại `configure terminal`, rồi dán tiếp từ dòng `track <id> ...`.
- `bfd` trên **SVI (Vlan900)** báo `% Unrecognized`/`% Invalid`: vIOS-L2 không hỗ trợ, là N-A. File mới đã bỏ dòng này.
  BFD trên cổng routed Gi0/0-1 của switch thì chạy được.
- Trước mỗi lệnh `show` gõ `terminal length 0`. Output dài thì chia ảnh `_1-...`, `_2-...`, hoặc lọc bằng `| include`.
- Kiểm tra đúng ở máy nào thì `write memory` máy đó ngay. **Không** lưu trong lúc đang `shutdown` để thử failover.

## Sau mỗi lần boot lab
- [ ] Bật node theo đợt: router → chờ 3 phút → switch → chờ 5 phút → server/PC. Hai switch ACC bật **sau cùng**.
- [ ] Console ACC-SW01/02: `show interfaces status`. Cổng nào ở VLAN 1 thì gõ `copy startup-config running-config` rồi Enter.
- [ ] Console CORE-SW01/02: `show etherchannel summary`, Po1 phải có **2 cổng `(P)`**. Cổng nào `(w)` thì vào cổng đó gõ `shutdown` / `no shutdown`,
      rồi gõ `show lacp neighbor` ở **cả hai đầu** (Age vài giây, State `0x3D`). Gi0/3 từng chạy một chiều làm 2 core cùng HSRP Active.

---

## Đợt A: HCMC + ISP
Node: ISPA, ISPB, HCMC-EDGE-RTR01/02, HCMC-CORE-SW01/02, HCMC-ACC-SW01/02, HCMC-SRV01, HCMC-AUTO01, PC-HQ-V10.

### Cấu hình (đã làm sáng 26/11)
- [x] ISPA-RTR01, ISPB-RTR01: dán file nâng cấp
- [x] HCMC-EDGE-RTR01, HCMC-EDGE-RTR02: dán file nâng cấp (IP SLA 101/102 đã có sẵn, bỏ qua)
- [x] HCMC-CORE-SW01, HCMC-CORE-SW02: dán file nâng cấp (bổ sung dòng `standby 1080/90/1090/99/1099 track 20` bị rớt)
- [x] Mở BFD từ ISP qua ZBF, gõ tay trên RTR01 (RTR02 thay IP thành `198.51.100.1`, `198.51.100.2`):
      `ip access-list resequence M3-WAN-SELF 10 10` → `ip access-list extended M3-WAN-SELF` →
      `81 permit udp host 203.0.113.1 host 203.0.113.2 eq 3784`, `82 permit udp host 203.0.113.2 host 203.0.113.2 eq 3785`
- [ ] Kiểm tra: `show bfd neighbors` trên RTR01/RTR02 có dòng ISP `Up`. `show ip bgp summary` trên RTR01 thấy 10.1.255.2 có prefix
      (nếu kẹt `Idle`/`Active` thì `router bgp 65001` → `no neighbor 10.1.255.2 fall-over bfd`, trên RTR02 là `10.1.255.1`)
- [ ] `write memory` trên ISPA, ISPB, RTR01, RTR02, SW01, SW02

### Evidence Đợt A
| ✓ | Ảnh | Console | Lệnh / kỳ vọng |
|---|---|---|---|
| [x] | `OSPF/OS-07_HCMC-CORE-SW01_show-bfd-neighbors.png` | CORE-SW01 | `show bfd neighbors`: 10.1.254.1, 10.1.254.9 Up |
| [x] | `OSPF/OS-07_HCMC-CORE-SW01_bfd-svi-not-supported.png` | CORE-SW01 | `interface Vlan900` → `bfd ?`: Unrecognized (N-A) |
| [x] | `OSPF/OS-07_HCMC-EDGE-RTR01_show-bfd-neighbors.png` | EDGE-RTR01 | 4 phiên Up (2 core, RTR02, ISPA) |
| [x] | `OSPF/OS-08_HCMC-CORE-SW01_show-ip-ospf-interface-gigabitethernet0-0.png` | CORE-SW01 | `show ip ospf interface Gi0/0`: Hello 10, Dead 40, BFD |
| [x] | `OSPF/OS-08_HCMC-EDGE-RTR01_show-ip-ospf-interface-gigabitethernet0-1.png` | EDGE-RTR01 | `show ip ospf interface Gi0/1` |
| [x] | `BGP_WAN/BG-10_HCMC-EDGE-RTR01_show-track-brief.png` | EDGE-RTR01 | `show track brief`: 101 Up |
| [x] | `BGP_WAN/BG-10_HCMC-EDGE-RTR01_show-ip-sla-statistics.png` | EDGE-RTR01 | `show ip sla statistics`: return code OK |
| [x] | `FHRP_DHCP/FH-06_HCMC-CORE-SW01_show-track-20.png` | CORE-SW01 | `show track 20`: Up, đủ 20 dòng HSRP |
| [x] | `FHRP_DHCP/FH-06_HCMC-CORE-SW01_standby-uplinks-down_1-track.png` | CORE-SW01 | sau khi `interface range Gi0/0 - 1` → `shutdown`, chờ 40 s: `show track 20` Down |
| [x] | `FHRP_DHCP/FH-06_HCMC-CORE-SW01_standby-uplinks-down_2-standby.png` | CORE-SW01 | `show standby brief`: Pri 90, Standby |
| [x] | `FHRP_DHCP/FH-06_HCMC-CORE-SW02_standby-active.png` | CORE-SW02 | `show standby brief`: Active |
| [x] | `FHRP_DHCP/FH-06_HCMC-CORE-SW01_standby-restored.png` | CORE-SW01 | `no shutdown` Gi0/0-1, chờ 70 s: Pri 110, Active |
| [x] | `FHRP_DHCP/FH-07_HCMC-CORE-SW01_show-ip-dhcp-snooping.png` | CORE-SW01 | `show ip dhcp snooping \| include Switch DHCP snooping is\|trust`: enabled |
| [x] | `FHRP_DHCP/FH-07_PC-HQ-V10_ip-dhcp-fallback.png` | PC-HQ-V10 | KẾT QUẢ 26/11: snooping bật trên core (kể cả trust-all/allow-untrusted) thì PC `Can't find dhcp server`, SRV01 tcpdump 0 gói; `no ip dhcp snooping` trên 2 core thì DORA 10.1.1.97/22 |
| [x] | `FHRP_DHCP/FH-07_HCMC-ACC-SW01_show-ip-dhcp-snooping-binding.png` | ACC-SW01 | `show ip dhcp snooping binding`: có IP của PC |
| [ ] | (Challenges) `FHRP_DHCP/FH-06_HCMC-CORE-SW01_split-brain-before-fix.png` | CORE-SW01 | nếu chụp lại được: hai core cùng Active khi Po1 lỗi |

---

## Đợt T: TV3 (RADIUS, NTP auth, CoPP, anti-spoof). Giữ nguyên node Đợt A
- [ ] **SRV01:** `dpkg -l freeradius | tail -1`. Chưa có thì cho SRV01 ra Internet tạm (thêm NIC Cloud, `sudo dhclient eth1`).
      Chạy `sudo sh HCMC-SRV01_radius_ntp_setup.sh`: user **`admin`** + đúng mật khẩu local, tự chọn RADIUS key và NTP key, ghi ra giấy.
- [ ] **Windows (gốc repo):** `python Automation/render_security.py --off ipv6_fhs --delta --out Automation/lab_overlays`
- [ ] **Windows:** `scp -r Automation admin_mmtbtl2@192.168.80.132:~/`
- [ ] **AUTO01** (`cd ~/Automation`): `python3 deploy_config.py --limit HCMC-ACC-SW01 --layer security --security-dir lab_overlays`
      rồi thử SSH lại ACC-SW01 (10.1.252.21).
- [ ] **AUTO01:** `python3 deploy_config.py --limit HCMC-ACC-SW02,HCMC-CORE-SW01,HCMC-CORE-SW02,HCMC-EDGE-RTR01,HCMC-EDGE-RTR02 --layer security --security-dir lab_overlays`
      (kết quả phải là `OK`; dòng ACL 81/82 đã có sẵn thì không sao)
- [x] 26/11 chiều: ACC-SW01 (deploy đứt giữa chừng, dán tay phần còn lại) và ACC-SW02 (`OK`) xong. EDGE/CORE: deploy lỗi (host EVE 95% CPU, core CPU hog STP/BFD) nên dán qua console: `Paste_Ready/UPGRADE_LAB/TV3_CONSOLE/<host>.txt`.
      Gi0/3 (Po1) tắt hẳn trên 2 core vì chạy một chiều gây loop; BFD core nới lên 999 ms. ISPA/ISPB/ACC-SW01 tạm Stop để giảm tải.
- [x] 26/11 tối: sửa bug `deploy_config.chunks()` (khối bắt đầu bằng `exit` làm đăng xuất SSH) → deploy EDGE-RTR01/02 `OK`. Core/ACC đã xong qua console + `--check-only`.
- [x] **Console 6 máy HCMC:** `conf t` → `ntp authentication-key 1 md5 <NTP_KEY>` → `radius server TVI-RADIUS-1` → `key <RADIUS_KEY>` → `end` → `write memory`
- [ ] Chờ **10 phút** cho NTP đồng bộ

| ✓ | Ảnh (`Security/`) | Console | Lệnh / kỳ vọng |
|---|---|---|---|
| [x] | `SE-11_HCMC-EDGE-RTR01_show-policy-map-control-plane_1/_2.png` | EDGE-RTR01 | `show policy-map control-plane`: M3-COPP-* có đếm gói |
| [x] | `SE-12_HCMC-EDGE-RTR01_show-access-lists-m3-wan-antispoof.png` | EDGE-RTR01 | `show access-lists M3-WAN-ANTISPOOF`: permit any có matches |
| [x] | `SE-13_HCMC-EDGE-RTR01_show-ntp-associations-detail.png` | EDGE-RTR01 | `show ntp associations detail \| include configured\|authenticated\|sane` |
| [x] | `SE-13_HCMC-CORE-SW01_show-ntp-associations-detail.png` | CORE-SW01 | như trên |
| [x] | `SE-14_HCMC-AUTO01_ssh-radius-login.png` | AUTO01 | SSH `admin@10.1.255.1`, `show users` |
| [x] | `SE-14_HCMC-EDGE-RTR01_show-aaa-servers.png` | EDGE-RTR01 | `show aaa servers`: UP, accepts > 0 |
| [x] | `SE-14_HCMC-EDGE-RTR01_local-fallback.png` | AUTO01 | Stop SRV01, SSH lại vẫn vào (local). Start lại SRV01 |

Gỡ nhanh nếu bị khóa ngoài (console luôn đăng nhập bằng user local): `aaa authentication login default local`, `no ntp authenticate`,
`control-plane` → `no service-policy input M3-COPP`.

---

## Đợt B: Hà Nội, Đà Nẵng, T5 (27/11)
- [ ] Stop ACC-SW01, PC-HQ-V10. Start HANOI-RND-RTR01, DANANG-LOG-RTR01 → chờ 3 phút → HANOI-RND-SW01/02, DANANG-LOG-SW01 → chờ 5 phút
- [ ] Console HANOI-RND-RTR01: dán file nâng cấp, gõ tay `crypto isakmp key <PSK> address 203.0.113.10` (IP SLA 201/202 có sẵn thì bỏ qua)
- [ ] Console DANANG-LOG-RTR01: dán file nâng cấp, gõ tay `crypto isakmp key <PSK> address 203.0.113.6` (IP SLA 301/302 có sẵn thì bỏ qua)
- [ ] Console HANOI-RND-SW01, HANOI-RND-SW02, DANANG-LOG-SW01: dán file nâng cấp. Kiểm tra `show etherchannel summary` trên 2 switch Hà Nội
- [ ] AUTO01: `python3 deploy_config.py --limit HANOI-RND-RTR01,DANANG-LOG-RTR01,HANOI-RND-SW01,HANOI-RND-SW02,DANANG-LOG-SW01 --layer security --security-dir lab_overlays`
      (bắt buộc cho T5: Tunnel3 vào zone INSIDE, mở IKE/ESP và BFD trên WAN). Không SSH được thì dán `Automation/lab_overlays/<HOST>.cfg` qua console.
- [ ] Gõ tay khóa NTP và RADIUS trên 5 máy, như Đợt T
- [ ] HANOI-RND-RTR01: `clear ip bgp * soft`, `ping 10.0.1.18 repeat 20`, chờ 1 phút, `show ip bgp summary` (10.0.1.18 có prefix)
- [ ] `write memory` trên 5 máy

| ✓ | Ảnh | Console | Lệnh / kỳ vọng |
|---|---|---|---|
| [x] | `OSPF/OS-07_HANOI-RND-RTR01_show-bfd-neighbors.png` | HANOI-RND-RTR01 | `show bfd neighbors` |
| [x] | `OSPF/OS-07_HANOI-RND-SW01_show-bfd-neighbors.png` | HANOI-RND-SW01 | `show bfd neighbors`: 10.2.254.1 Up |
| [x] | `FHRP_DHCP/FH-06_HANOI-RND-SW01_show-track-20.png` | HANOI-RND-SW01 | `show track 20` |
| [x] | `BGP_WAN/BG-09_HCMC-EDGE-RTR01_show-crypto-isakmp-sa-detail.png` | EDGE-RTR01 | `show crypto isakmp sa detail` + `show running-config \| include keepalive` |
| [x] | `BGP_WAN/BG-09_HANOI-RND-RTR01_show-crypto-isakmp-sa-detail.png` | HANOI-RND-RTR01 | như trên (3 peer) |
| [x] | `BGP_WAN/BG-10_HANOI-RND-RTR01_show-track-brief.png` | HANOI-RND-RTR01 | `show track brief`: 201, 202 Up |
| [x] | `BGP_WAN/BG-10_HANOI-RND-RTR01_show-ip-sla-statistics.png` | HANOI-RND-RTR01 | `show ip sla statistics` |
| [x] | `BGP_WAN/BG-11_HANOI-RND-RTR01_show-interfaces-tunnel3.png` | HANOI-RND-RTR01 | `show interfaces Tunnel3 \| include Tunnel3\|Internet address\|destination` |
| [x] | `BGP_WAN/BG-11_DANANG-LOG-RTR01_show-interfaces-tunnel3.png` | DANANG-LOG-RTR01 | như trên |
| [x] | `BGP_WAN/BG-11_HANOI-RND-RTR01_show-crypto-ipsec-sa-interface-tunnel3.png` | HANOI-RND-RTR01 | `ping 10.0.1.18 repeat 20` rồi `show crypto ipsec sa interface Tunnel3 \| include peer\|pkts` |
| [x] | `BGP_WAN/BG-11_DANANG-LOG-RTR01_show-crypto-ipsec-sa-interface-tunnel3.png` | DANANG-LOG-RTR01 | như trên (ping 10.0.1.17) |
| [x] | `BGP_WAN/BG-11_HANOI-RND-RTR01_show-ip-bgp-10-3.png` | HANOI-RND-RTR01 | `show ip bgp 10.3.0.0`: best qua 10.0.1.18, LocPrf 250 |
| [x] | `BGP_WAN/BG-11_HANOI-RND-RTR01_trace-danang.png` | HANOI-RND-RTR01 | `traceroute 10.3.255.1 source Loopback0`: hop 1 = 10.0.1.18 |
| [x] | `BGP_WAN/BG-12_HANOI-RND-RTR01_show-ip-bgp-neighbors-203-0-113-5.png` | HANOI-RND-RTR01 | `show ip bgp neighbors 203.0.113.5 \| include BGP state\|Maximum prefixes\|filter list\|BFD` (IOS ghi "prefix filter list", không có chữ "prefix-list") |
| [x] | `Failover/FO-03_HANOI-RND-RTR01_ping-hq-bfd.png` + `FO-03_HANOI-RND-RTR01_show-logging-bfd.png` | HANOI-RND-RTR01 + EDGE-RTR01 | `ping 10.1.255.1 source Loopback0 repeat 1000`, RTR01 `interface Gi0/0` → `shutdown`; đếm số `.`, xong `no shutdown` |

### Trước khi tắt lab hẳn
- [x] Xuất running-config thật (task 19 TV1): AUTO01 `python3 auto_provision.py --mode backup --limit ... --timeout 30` (2 đợt: HCMC, rồi chi nhánh) → `scp` về `Automation/backups/` → Windows `python Tools/import_running_configs.py` → `Configurations/<Site>_Startup_Configs/` (bí mật đã che; bản generator chuyển sang `Configurations/Generated/`) — 27/11: 11/11 máy, không lọt bí mật.
- [x] Thiếu TV3 phát hiện khi xuất config: **HANOI-RND-RTR01** chưa có RADIUS/NTP auth/CoPP (dán `TV3_CONSOLE/HANOI-RND-RTR01.txt` + gõ tay khóa); **HCMC-ACC-SW02** thiếu `key` RADIUS và `ntp authentication-key` (gõ tay). Xong thì backup lại 2 máy, chạy lại `Tools/import_running_configs.py`.
- [x] Switch chi nhánh (HANOI-RND-SW01/02, DANANG-LOG-SW01) chưa có khóa RSA nên SSH bị refused: đã `crypto key generate rsa general-keys modulus 2048` 27/11. Ghi vào FIX_NOTES.
- [x] Gửi ảnh để cập nhật `Evidence/EVIDENCE_CHECKLIST.md` (⏳ → ✅) và commit.

## Upgrade cuối: link routed core–core có BFD (thay cho BFD trên Vlan900)
| Site | Dây | IP | Lab |
|---|---|---|---|
| HCMC | CORE-SW01 Gi1/3 ↔ CORE-SW02 Gi1/3 | 10.1.254.25/30 ↔ .26 | [x] cấu hình  [x] `show bfd neighbors` đủ 3 phiên  [ ] `write memory` |
| Hà Nội | RND-SW01 Gi1/3 ↔ RND-SW02 Gi1/3 | 10.2.254.13/30 ↔ .14 | [x] cấu hình  [x] BFD Up với SW02 + router (Gi0/0 phải gỡ hello 1/dead 3 cũ, 27/11)  [ ] `write memory` |
| Đà Nẵng | không có (1 switch) | | N-A |

Ảnh: `OSPF/OS-07_HCMC-CORE-SW01_show-bfd-neighbors-3-sessions.png`, `OSPF/OS-07_HANOI-RND-SW01_show-bfd-neighbors.png`,
`OSPF/OS-08_HCMC-CORE-SW01_show-ip-ospf-interface-gigabitethernet1-3.png`.

**Việc phải sửa trong repo (đã làm 27/11; PNG sơ đồ cần xuất lại bằng draw.io):**
- [x] `Diagrams/Physical_Topology.drawio` + `Logical_Topology.drawio`: thêm 2 dây Gi1/3 ↔ Gi1/3 (HCMC, Hà Nội), ghi "routed transit, OSPF p2p cost 50, BFD"; xuất PNG.
- [x] `Diagrams/IP_Schema.xlsx`: thêm 2 dòng P2P (10.1.254.24/30, 10.2.254.12/30) với hostname/cổng/IP hai đầu.
- [x] Generator TV1 (`Tools/generate_tv1_configs.py` / `build_fix_configs.py`): sinh cấu hình Gi1/3 routed, bỏ BFD trên Vlan900; sinh lại `Paste_Ready`, `Configurations`; CI phải qua.
- [x] `docs/FIX_NOTES.md`: thêm mục vIOS-L2 không có BFD trên SVI → thêm link routed; LACP Gi0/3 một chiều gây split-brain HSRP.

## Không làm (ghi N-A trong report)
- OS-06, SE-10: vIOS-L2 không có IPv6 routing / RA Guard (ảnh `show version` đã có).
- BFD trên Vlan900: SVI không hỗ trợ BFD (ảnh đã có).
- ACL DHCPv6 546/547 (commit 63939d1): có trong thiết kế, chưa nạp lên lab, không test nào cần.
