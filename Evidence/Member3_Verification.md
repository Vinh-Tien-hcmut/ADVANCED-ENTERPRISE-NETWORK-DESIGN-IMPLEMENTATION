# Ma trận kiểm chứng bổ sung – Thành viên 3

Trạng thái lab (EVE-NG CE, 17/11-29/11/2026, tester TV3): đã chạy; cột *Actual / Status* ghi kết quả thật,
chỗ nào chỉ đạt một phần hoặc DESIGN-ONLY thì ghi rõ. Unit tests trong `Automation/tests/` kiểm tra
hành vi Python bằng mock, không thay thế lab evidence.
NAT/PAT trong các điều kiện và test dưới đây do TV2 triển khai; TV3 chỉ phối hợp kiểm chứng.
Bảng chính là 62 test toàn nhóm trong `Verification_Matrix.xlsx`; bảng này bổ sung
chi tiết M3 và điều chỉnh những expected result không còn phù hợp với policy.

| ID | Tiền điều kiện | Lệnh/thao tác | Expected | Actual / Status | Evidence |
|---|---|---|---|---|---|
| SE-01 | Guest nhận DHCP, route/PAT hoạt động | DNS .10; ping Corp; ping 192.0.2.80; `show access-lists M3-V50-4` | DNS và Internet được phép, Corp bị chặn, deny counter tăng | PASS: Corp/gateway bị chặn (administratively prohibited), Internet thông, deny 12 (17/11). DNS TCP/UDP 53 tới .10 chưa chụp riêng | Security/SE-01_* |
| SE-02 | IoT .20 có listener 8883 | IoT connect TCP 8883; connect Corp TCP 443 | Chỉ MQTT/HTTPS đúng endpoint qua; Corp bị deny | PASS chiều chặn (Internet + Corp đều bị chặn, deny 4). Chiều cho phép MQTT/HTTPS: DESIGN-ONLY, chưa dựng máy IoT .20 | Security/SE-02_* |
| SE-03 | .100 đã xác minh SSH host key | SSH .100→mọi management IP; thử từ Corp | Admin thành công, Corp thất bại | PASS: SRV01 (VLAN 90) bị chặn; CORE-SW01 SSH bị chính VTY từ chối, ACL-MGMT-VTY deny 1 → 2 (29/11); AUTO01 10.1.252.100 SSH được | Security/SE-03_* |
| SE-04 | DHCP .10 hoạt động, lease đã renew | `show ip dhcp snooping binding`; rogue OFFER trên untrusted access port | Binding đúng IP/MAC/port; rogue OFFER bị drop | PASS binding (10.1.17.24, VLAN 20, Gi1/0). Rogue OFFER trên cổng untrusted: chưa thử | Security/SE-04_* |
| SE-05 | Có binding DHCP trên VLAN đang bật DAI | ARP hợp lệ rồi forged ARP trong VLAN test; `show ip arp inspection statistics` | ARP thật qua, forged bị drop; static .10/.100 vẫn dùng được | PASS: IP tĩnh giả bị DAI chặn, Dropped 6 | Security/SE-05_* |
| SE-06 | Max 2 sticky MAC trên một access port | Gửi từ MAC thứ ba; `show port-security interface <port>` | Violation tăng, unknown MAC bị restrict, port không shutdown | PASS cấu hình: Secure-up, max 2, Restrict, violation 0. Chưa thử MAC thứ ba | Security/SE-06_* |
| SE-07 | Admin SSH được | `show ip ssh`; thử Telnet/HTTP/HTTPS | SSHv2, Telnet/HTTP/HTTPS không nhận kết nối | PASS: SSH 2.0, `transport input ssh`; từ AUTO01 (được phép) cổng 22 succeeded, cổng 23 Connection refused (29/11) | Security/SE-07_* |
| SE-08 | Không triển khai telemetry SNMP | `show running-config` và thử SNMPv2c | SNMP tắt, không community; không claim SNMPv3 active | PASS: không có snmp-server community, SNMP tắt | Security/SE-08_* |
| SE-09 | WAN/ZBF/PAT đầy đủ, tạo luồng inside→outside | `show policy-map type inspect zone-pair sessions`; thử SYN unsolicited | Phiên inside nhận reply; unsolicited outside không qua | PASS: zone-pair M3-IN-OUT có phiên inspect; ISPA telnet vào router timed out | Security/SE-09_* |
| SE-10 | Internal IPv6 route qua GRE hoạt động | Guest6 DNS .10; Guest6→Corp; IoT6→.20:8883; `show ipv6 access-list` | Policy IPv6 tương ứng IPv4, không bypass bằng đổi family | DESIGN-ONLY: ACL IPv6 có trong overlay nhưng IPv6 tới PC xuyên VLAN chưa chạy được trên vIOS-L2 15.2(4.0.55)E (không có OSPFv3) | Security/SE-10_* |
| SE-11 | Finance .40 và app .60 có HTTPS | Corp20→.40:443; Finance10→.40:443; Corp20→.60:443 | Deny, permit, permit đúng thứ tự | DESIGN-ONLY: chưa dựng máy .40/.60 (VLAN 90 chỉ có SRV01 .10) | Security/SE-11_* |
| BG-08 | Hai ISP và default route sẵn | Corp→192.0.2.80; `show ip nat translations`; đổi ISP | Dịch theo WAN đang được route chọn; không NAT inter-site | PASS: PAT 10.1.17.24 → 203.0.113.2, 5 dòng icmp (17/11); khi đổi ISP xem FO-03/FO-04 | BGP_WAN/BG-08_* |
| BG-CTRL | Overlay M2 hoạt động trước tích hợp | So sánh `show ip bgp summary`, `show crypto ipsec sa` trước/sau ZBF | BGP/IPsec không mất vì firewall; ESP counters tăng | PASS: sau khi nạp ZBF/CoPP, BGP Established + Tunnel1-3 up, encaps/decaps tăng (BG-05, BG-09, BG-11, 26-27/11) | BGP_WAN/BG-CTRL_* |
| QS-01 | Voice UDP 16384, Engineering video UDP 5004 qua router | `traffic_probe.py`; `show policy-map interface <lan> input`; capture DSCP | Voice EF46, video AF31=26; Guest spoof EF bị remark 0 | PASS phần voice: 20 gói UDP 16384 set dscp ef (17/11). Video AF31 và guest remark: chưa đo | QoS/QS-01_* |
| QS-02 | WAN shaping 10 Mbps attached | `show policy-map interface <wan> output` | Parent 10 Mbps + child classes, LLQ30%, video20% | PASS: shape 10 Mbps, M3-VOICE priority 30% (txt qua SSH từ AUTO01) | QoS/QS-02_* |
| QS-03 | Baseline không tải đã ghi | Voice1M + video2M + bulk >10M, cùng đường WAN trong 60s | Ghi loss/jitter/throughput và drops; voice dưới cap có ưu tiên so baseline/bulk | PASS (làm ở Đà Nẵng, shaper tạm 64 kbps): EF 40/40, M3-VOICE drops 0, class-default drops 18565 | QoS/QS-03_* |
| QS-04 | Luồng inter-site thực qua GRE/IPsec | WAN capture outer ESP DSCP; show class counters | Nhãn EF/AF31 và counters còn đúng sau encapsulation | PASS: M3-VOICE trên Gi0/0 WAN có 20 gói, DSCP giữ qua GRE/IPsec | QoS/QS-04_* |
| AU-01 | Inventory SSH reachable, known_hosts đúng | `python3 auto_provision.py` | OK/SKIPPED; hai backup/device, log không secrets | PASS: 6 thiết bị SKIPPED, 12 backup; drift NTP được sửa (OK changes verified and saved) | Failover/AU-01_* |
| AU-02 | AU-01 thành công | Chạy lại, so plan/config/summary | SKIPPED mọi node, không config/save lần hai | PASS: 6/6 SKIPPED, failed=0 | Failover/AU-02_* |
| AU-03 | Có một node lab đã shutdown | Chạy với timeout ngắn | Node lỗi FAILED_TIMEOUT; các node khác vẫn xử lý | PASS: CORE-SW02 đóng băng → FAILED_TIMEOUT, máy khác vẫn chạy | Failover/AU-03_* |
| AU-04 | Chỉ chọn một node test, biết account đúng | Dùng getpass nhập sai một lần | FAILED_AUTH, không retry lockout loop, không lộ password | PASS: FAILED_AUTH, grep mật khẩu sai trong log = 0 | Failover/AU-04_* |
| AU-05 | Chuẩn bị commit/export cấu hình | Review `git diff --cached`, scan credentials, kiểm tra ignore backup/log | Không có credential thực/PSK/private key; chỉ field names/test sentinels | PASS: secret scan 0 dòng nghi vấn; backups/logs nằm trong .gitignore | Failover/AU-05_* |
| FO-01–05 | M1/M2 routing và redundancy đã kiểm tra | Continuous traffic hợp lệ; shut một link; ghi UTC và no shut | Đo outage thật và failback, mục tiêu brief dưới 3 phút; không ước lượng từ timers | PASS: FO-01 mất 5 gói, FO-02 mất 8 gói, FO-03 có BFD mất 1/1000, FO-04 mất 5 gói, FO-05 về LP 200 (17-27/11) | Failover/FO-0*_* |
| FO-06 | DHCP/DNS/GRE/PAT sẵn | Boot client→DHCP→ARP→DNS→app được phép→Internet | Chuỗi thành công, policy deny vẫn có hiệu lực qua đường dự phòng | PASS: DHCP → ping PC Hà Nội → Internet → trace đúng đường (17/11) | Failover/FO-06_* |

Image: vIOS (router), vIOS-L2 15.2(4.0.55)E (switch); ngày từng test xem `Verification_Matrix.xlsx`. Mỗi file capture phải có ID,
hostname, command, output và thời điểm. Chỉ chuyển PASS sau khi đối chiếu actual
với expected. Ghi cả negative tests; ping thất bại do thiếu route không chứng minh ACL.

BG-06 của matrix cũ mô tả HQ VLAN10↔Hanoi VLAN20↔DaNang VLAN30. Sau segmentation,
đó là **negative test**, không phải connectivity cần permit. Positive E2E dùng
cùng VLAN nghiệp vụ giữa hai site hoặc ứng dụng đã được cấp quyền. SE-01 ping
server .10 bị chặn nhưng DNS TCP/UDP53 tới .10 vẫn phải qua; không nhầm ICMP với DNS.
