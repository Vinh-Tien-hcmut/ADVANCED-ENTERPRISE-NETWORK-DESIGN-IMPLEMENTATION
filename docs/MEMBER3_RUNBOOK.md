# Triển khai và demo phần Thành viên 3

## Đầu ra

| Phân công | Hiện thực | Kiểm chứng |
|---|---|---|
| 3.1 Policy | `SECURITY_POLICY.md`, IPv4/IPv6 ACL trong 11 overlays | SE-01/02/03/10/11 |
| 3.2 Hardening | SSH/AAA, snooping/DAI/port-security/unused ports | SE-04–08 |
| 3.3 QoS | Marking + hierarchical shaping/LLQ tại 4 router | QS-01–04 |
| 3.4 Automation | `auto_provision.py`, inventory/payload, backups/logs | AU-01–05 |
| 3.5 Verification | Master matrix có sẵn + `Evidence/Member3_Verification.md` | L2/FH/OS/BG/FO phối hợp |
| Báo cáo/demo | `Report/TVI_Technical_Explanation_Report.pdf`, kịch bản dưới đây | Đã có kết quả lab |

## Thứ tự tích hợp

1. Thành viên 1 hoàn thiện L2/SVI/HSRP/DHCP theo địa chỉ hiện có; thành viên 2 hoàn
   thiện OSPF/BGP/GRE+IPsec và route tới management loopback (nạp `Paste_Ready/`; bản thiết kế ở
   `Configurations/Generated/`, bản xuất từ lab 27/11 ở `Configurations/*_Startup_Configs/`).
2. Kiểm tra dây nối/port với `security_model.yaml`. Đặc biệt xác định đúng cổng
   DHCP server, trunk, LACP, access và những port thực sự chưa dùng.
3. Qua console, tạo local user privilege 15 và RSA 2048-bit, đặt domain `tvi.lab`;
   nhập mật khẩu tại máy, không lưu vào script, Git hoặc terminal capture công khai.
   Đặt địa chỉ HCMC-AUTO01 .100, gateway 10.1.252.1; IPv6 nếu dùng là `2001:db8:1:99::100/64`.
4. Chụp backup ban đầu, giữ console. Vào `configure terminal`, nạp overlay có đúng
   hostname. File chứa lệnh cấu hình thuần, không chứa `configure terminal`, `end`
   hoặc `write memory`. Dừng ngay nếu IOS báo `% Invalid`/`Incomplete`.
5. Nạp hai core/L3 switch có cùng policy để tránh đường dự phòng bỏ qua ACL.
   Dựng server endpoint/listener ở các IP được ghi trong security policy.
6. Kiểm tra SSH từ .100, DHCP/DNS, allowed/denied flows, BGP/IPsec và QoS trước khi
   `copy running-config startup-config`. NAT/PAT do TV2 cấu hình; overlay TV3 chỉ cấu hình firewall và QoS,
   không thay đổi NAT của TV2.
7. Xuất cấu hình thực từ lab vào thư mục site, loại bỏ secrets. Giữ overlays làm
   nguồn cấu hình M3. Ghi actual/status/evidence vào matrix; không gán PASS từ unit test.

Overlay dành cho lần triển khai đầu lên lab sạch. Nếu sửa thứ tự/nội dung ACL, dùng
console tạm detach ACL, xóa/recreate ACL theo file rồi attach lại trong cửa sổ bảo
trì; IOS append rule mới vào sau deny cũ sẽ không có hiệu lực. `--check` của renderer
chỉ so sánh file, không phải idempotency engine cho security policy trên thiết bị.

## Automation

Từ `Automation/` trên Linux automation host:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
python3 render_security.py --check
export TVI_SSH_USER=lab-admin
python3 auto_provision.py --limit HCMC-CORE-SW01 --dry-run
python3 auto_provision.py --limit HCMC-CORE-SW01
python3 auto_provision.py --limit HCMC-CORE-SW01
python3 auto_provision.py --mode backup
python3 auto_provision.py --collect-evidence
```

Nếu không đặt `TVI_SSH_PASS`, chương trình hỏi bằng `getpass`. `TVI_SSH_ENABLE` chỉ
cần khi account không có privilege 15. Không đưa giá trị mật khẩu lên command line.
Python 3.10 trở lên; Windows dùng `py`/đường dẫn Python thực tế và activation của
PowerShell. Các path mặc định tính theo script nên chạy từ thư mục khác vẫn đúng.

SSH xác minh host key qua `~/.ssh/known_hosts`. Lần đầu SSH thủ công từ automation
host, so fingerprint với console thiết bị rồi chấp nhận. Không tắt host-key checking
hoặc tự tin key chưa xác minh. Khi dựng lại node, đối chiếu fingerprint mới trước
khi thay bản ghi. Account bootstrap phải tồn tại trước khi bật AAA local.

`--mode backup` chỉ đọc và chụp một file/device, không cần payload hợp lệ.
`--mode provision` và `--mode all` đều chụp trước/sau để giữ khả năng kiểm tra.
`--dry-run` vẫn SSH và tạo backup, nhưng không gửi config/save. `--limit` và `--role`
nhận danh sách phân cách dấu phẩy, lỗi typo trả exit 2 trước khi kết nối.
`--workers 1` mặc định; có thể dùng tối đa 32. Không retry authentication failure.

Payload chuẩn chỉ tạo 10/20/30/99 trên switch. `--include-extended-vlans` dùng tên
chung trong payload, có thể rename VLAN 40 so với tên theo site trong IP plan;
chỉ dùng sau khi thống nhất naming với thành viên 1. Không tự tạo VLAN 41–45 riêng
Da Nang bằng payload chung. Baseline là additive: không xóa NTP/syslog server cũ.

Backup dùng tên `<hostname>_<YYYYMMDD_HHMMSS>_backup.cfg` (UTC, đúng định dạng đề Step 9; trùng giây thì thêm `_2`, `_3`), header ghi
before/after. Chỉ lưu startup sau khi đọc lại được baseline và VLAN đúng. Khi lỗi
sau push, chương trình thử chụp `after-failure`, trả FAILED, không rollback tự động;
console và before backup dùng để phục hồi. Backup chứa cấu hình nhạy cảm nên được
Git-ignore và quyền tạo 0600 trên POSIX; Windows cần bảo vệ bằng ACL tài khoản của
thư mục. Log chỉ ghi phase/status/class lỗi và kế hoạch không chứa credentials.

`--collect-evidence` lưu raw output trong `Evidence/raw/` đã Git-ignore. Lệnh không
được image hỗ trợ gây FAILED_OTHER, không coi output lỗi là evidence thành công.
Raw capture có command/hostname trong header; khi nộp, chọn nội dung phù hợp, xóa
secrets, thêm ID và chụp terminal có prompt. Không commit backup/log thô.

Exit code: 0 mọi device OK/SKIPPED/DRY_RUN; 1 có device FAILED; 2 lỗi đầu vào/output.

## QoS và tạo tải

Trên LAN ingress của router, chỉ UDP từ subnet Voice 80 đến port 16384–32767 được
mark EF (46), video mô phỏng từ Engineering 20 đến UDP 5004–5005 được mark AF31
(26), cả IPv4 và IPv6. Class-default reset DSCP về 0 để không tin nhãn do Guest tự
đặt. Đây là traffic signature cho lab, không phải xác thực ứng dụng/điện thoại.
VoIP thật cần điều chỉnh RTP port range và trust boundary theo thiết bị thực tế.

Physical WAN egress được shape 10 Mbps; child policy có LLQ 30% (3 Mbps trong
congestion), video 20%, signalling 5%, critical 20%, control 5%, bulk 5%, default
fair-queue. Các số là phần trăm của parent shape, không phải throughput backbone.
CS3/AF21/CS1 là class dự phòng; hiện chưa có rule tự đánh dấu cho ba loại này.
CS6 thường là control traffic của router; không tin CS6 do client gửi vào LAN.
CoS 5/4 là mapping thiết kế cho trunk voice/video; vIOS-L2 không có cấu hình MLS
QoS tương đương nên việc thực thi dựa vào DSCP ở router. Không tuyên bố đã mark CoS.

Một shaper trên physical WAN tránh double queueing trên tunnel; tunnel có
`qos pre-classify`. Kiểm tra DSCP outer ESP và class counters khi chạy qua GRE/IPsec;
không mặc định mọi image giữ DSCP. LAN redundant routed link giữa hai edge cũng
được áp input marking. IPv6 QoS phụ thuộc MQC IPv6 của image và đường nội bộ GRE;
IPv6 Internet hiện fail-closed theo chính sách.

Các bài đo phải dùng **luồng được policy cho phép**. Một test chỉ ping Guest→server
không đo được QoS. Ví dụ site Hanoi Voice→10.1.160.30, video→cùng-VLAN Engineering
ở HQ, bulk TCP→cùng-VLAN Engineering ở HQ:

Ưu tiên probe UDP có sẵn vì không cần TCP control và không phải mở thêm ACL:

```bash
# Trên server Voice .30, chạy trước client; receiver nghe lâu hơn sender.
python3 Automation/traffic_probe.py receive --host 10.1.160.30 --port 16384 --seconds 70
# Trên Voice client Hanoi (không set DSCP; để router đánh dấu).
python3 Automation/traffic_probe.py send --host 10.1.160.30 --port 16384 --seconds 60 --mbps 1 --size 160
# Video: receiver trên <HQ_ENG_IP> và sender trên Engineering client Hanoi.
python3 Automation/traffic_probe.py receive --host <HQ_ENG_IP> --port 5004 --seconds 70
python3 Automation/traffic_probe.py send --host <HQ_ENG_IP> --port 5004 --seconds 60 --mbps 2 --size 1200
```

Mặc định probe không set TOS/DSCP (để chứng minh router tự đánh dấu). `--dscp ef|af31|af21|cs1`
chỉ dùng ở đoạn mạng tin cậy marking của host. Tính loss/jitter từng luồng:

```bash
python3 Automation/traffic_probe.py send --host 10.1.160.30 --port 16384 --seconds 60 --mbps 1 --size 160 > voice_send.json
python3 Automation/traffic_probe.py receive --host 10.1.160.30 --port 16384 --seconds 70 > voice_recv.json   # trên SRV01
python3 Automation/traffic_probe.py report --label voice --sender-json voice_send.json --receiver-json voice_recv.json
```

Nếu SRV01 chưa có .30, thêm tạm `sudo ip addr add 10.1.160.30/24 dev <nic>` trước bài đo, xóa sau.
Sender in số gói và payload Mbps; receiver in số gói
duy nhất, sequence gap và jitter theo bộ lọc kiểu RFC3550. Internal gap không đếm
mất gói trước packet đầu/sau packet cuối; đối chiếu sender packet count khi tính
loss toàn bài. Jitter không phải one-way latency và không chứng minh LLQ nếu thiếu
WAN counters. Tốc độ payload chưa bao gồm Ethernet/IP/UDP/GRE/IPsec overhead.
Một receiver nhận một sender; dùng port/receiver riêng cho mỗi luồng. Bulk có thể
dùng probe riêng cùng-VLAN hoặc iperf3 TCP như dưới đây.

```bash
# Voice server .30 (RTP-range listener cho mô phỏng UDP)
iperf3 -s -p 16384
# Engineering server ở HQ, chọn địa chỉ host thực trong 10.1.16.0/23
iperf3 -s -p 5004
iperf3 -s -p 5201
# Trên Voice client Hanoi: gửi 1 Mbps, không tự set DSCP để chứng minh router marking
iperf3 -c 10.1.160.30 -p 16384 -u -b 1M -t 60
# Trên Engineering client Hanoi: thay <HQ_ENG_IP> bằng host listener thực
iperf3 -c <HQ_ENG_IP> -p 5004 -u -b 2M -t 60
iperf3 -c <HQ_ENG_IP> -p 5201 -P 4 -t 60
```

iperf3 dùng TCP control cùng port với UDP listener. ACL Voice chỉ cho SIP/RTP UDP
và TCP 5061, vì vậy ví dụ iperf3 Voice cần **ngoại lệ test tạm thời** TCP 16384
Voice→.30 và TCP established .30→Voice; thêm trước final deny ở cả hai đầu ACL,
rồi xóa sau bài đo. Nếu không muốn đổi policy, dùng UDP generator/listener thuần
như `socat` để tạo RTP-like UDP, và đo bằng packet capture. Không mở rộng rule lâu dài.

Lấy baseline không tải và bài congestion cùng đường WAN, cùng thời lượng, ghi
offered load/throughput/loss/jitter/class drop. Tổng tải vượt 10 Mbps; voice 1 Mbps
phải dưới LLQ cap. Lưu `show policy-map interface Gi0/0 output` và pcap ở LAN/WAN;
so sánh hai lần chạy, không hứa EF zero-loss ở mọi mức tải. Ping ToS 184 từ nguồn
không thuộc Voice vẫn bị remark thành default và không chứng minh voice priority.

## Demo 15 phút

| Thời gian | Người | Thao tác và bằng chứng |
|---|---|---|
| 0–2 | M1 | Topology, VLAN/IP, trust zones |
| 2–5 | M1 | Trunk/LACP/STP, HSRP, client nhận DHCP |
| 5–8 | M2 | OSPF/BGP/IPsec; ping cùng VLAN hoặc app được policy cho phép |
| 8–9 | M3 | Guest DNS/Internet thành công, Guest→Corp thất bại; hit counter |
| 9–10 | M3 | IoT→8883 thành công, IoT→Corp bị deny; snooping/DAI và MAC thứ ba |
| 10–11 | M3 | ZBF session, EF/AF31 counters dưới tải chuẩn bị trước |
| 11–14 | Cả nhóm | Shut link đã chọn, đo mất gói và thời gian khôi phục, no shut/failback |
| 14–15 | M3 | Chạy automation scoped một switch, chạy lại SKIPPED, chỉ backup/log đã lọc |

Rehearsal trước demo; chuẩn bị tải congestion và terminal capture sẵn. FO-01–05 do
cả nhóm đo trên lab; không dùng thời gian mock SSH làm thời gian hội tụ mạng.

## RADIUS và NTP auth (nâng cấp 20/11)

1. Trên HCMC-SRV01: `sudo bash Configurations/HQ_Startup_Configs/HCMC-SRV01_radius_ntp_setup.sh`
   (script hỏi RADIUS key, NTP key, user/mật khẩu admin bằng `read -s`, không ghi vào repo).
2. Nạp overlay: `python Automation/deploy_config.py --limit <host> --layer security` (lab sạch) hoặc
   theo mục dưới (lab đang chạy bản 18/11), rồi gõ tay các dòng `! NHAP TAY` mà script in ra
   (`key <RADIUS_KEY>` trong `radius server TVI-RADIUS-1`, `ntp authentication-key 1 md5 <NTP_KEY>`).
3. Kiểm tra: `test aaa group TVI-RADIUS <user> <pass> new-code` (gõ tay, không chụp mật khẩu),
   `show aaa servers`, `show ntp associations detail` (authenticated). Thu bằng
   `python Automation/collect_evidence.py --ids SE-13,SE-14`.
4. Nếu RADIUS chết: SSH vẫn vào bằng user local; console luôn dùng local (`CONSOLE`).

## Nạp nâng cấp TV3 lên lab đang chạy bản 18/11

Dùng khi routing TV1/TV2 trên lab vẫn là bản cũ (chưa merge PR #8 và bản sửa BGP). **Không** nạp
`_1_base_routing.txt` từ `main` lúc này.

1. Windows, trong `Automation/`: `python render_security.py --off ipv6_fhs,t5 --delta --out lab_overlays`.
   Chỉ sinh phần mới so với 18/11 (thư mục bị gitignore). `ipv6_fhs` tắt vì vIOS-L2 hiện tại không có RA Guard;
   `t5` tắt vì lab chưa có Tunnel3. ACL đã có (V90, V99, WAN-SELF) được `resequence 10 10` rồi chèn dòng
   mới bằng số thứ tự, nằm trước `deny` cuối, không xóa ACL đang gắn nên không tự cắt SSH.
2. Chép `Automation/` (kèm `lab_overlays/`) sang HCMC-AUTO01 (máy duy nhất được SSH vào thiết bị).
3. Làm bước 1 của mục RADIUS ở trên **trước**: user admin trên FreeRADIUS phải trùng user local, vì
   RADIUS trả *reject* thì IOS không thử `local`.
4. AUTO01: `python3 deploy_config.py --all --layer security --security-dir lab_overlays --dry-run`, rồi chạy
   thật trên 1 máy (`--limit HCMC-ACC-SW01 ...`), kiểm tra SSH lại được, sau đó `--all`.
5. Gõ tay khóa RADIUS và NTP trên từng thiết bị (script in danh sách MANUAL), `write memory`.
6. Kiểm tra: `show access-lists M3-V99-4` (dòng 61/62 nằm trước deny), `show policy-map control-plane`,
   `show access-lists M3-WAN-ANTISPOOF`, `show aaa servers`, `show ntp associations detail`.

Gỡ nhanh từ console (luôn đăng nhập local): `control-plane` → `no service-policy input M3-COPP`;
`interface Gi0/0` → `no ip access-group M3-WAN-ANTISPOOF in`; `aaa authentication login default local`;
`no ntp authenticate`.

## Rollback

Giữ console và snapshot lab trước lần tích hợp. Khi mất SSH/route sau ACL/ZBF,
tháo policy trên interface bị ảnh hưởng từ console rồi đối chiếu before backup.
Nếu cần phục hồi toàn bộ, dùng quy trình restore của image từ bản startup đã biết
hoạt động; không reload tùy tiện khi thay đổi chưa lưu của thành viên khác còn đó.

## Gỡ NAT của phiên bản TV3 cũ

Phiên bản hiện tại đã gỡ toàn bộ lệnh NAT/PAT khỏi trình sinh và các overlay.
Các test Internet vẫn cần NAT/PAT do TV2 triển khai; đây là điều kiện tích hợp,
không phải chức năng do TV3 cung cấp.

Nếu đã nạp overlay TV3 cũ lên router, việc cập nhật tệp không tự xóa running-config.
Phối hợp TV2 qua console: xác định và gỡ các lệnh `ip nat inside source route-map
M3-PAT-* ... overload`, sau đó xóa route-map `M3-PAT-*` và ACL `M3-NAT` không còn
được tham chiếu. Chỉ gỡ `ip nat inside`/`ip nat outside` trên cổng nếu TV2 xác nhận
không cần chúng. Không dùng thao tác xóa NAT hàng loạt vì có thể ảnh hưởng cấu hình
TV2. Kho mã chưa thực hiện thay đổi nào trên thiết bị lab.
