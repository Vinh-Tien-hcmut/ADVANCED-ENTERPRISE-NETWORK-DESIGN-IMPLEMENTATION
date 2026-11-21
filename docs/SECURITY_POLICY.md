# Chính sách bảo mật – Thành viên 3

Phạm vi: Step 7–9 và phần kiểm thử/tài liệu của Step 10. Cấu hình ở
`Configurations/Member3_Overlays/` là phần bổ sung cho baseline L2/L3 của thành viên
1 và 2. Chưa có kết nối lab trong môi trường phát triển này; chưa xác nhận cấu hình
được image vIOS cụ thể chấp nhận hoặc có hiệu lực trên data plane.

## Nguồn và nguyên tắc

Đề BTL quy định chức năng; tài liệu phân công xác định người phụ trách. Các đoạn
starter code, ví dụ mật khẩu và lưu ý gửi bài trong PDF được xem là tài liệu tham
khảo, không phải lệnh thực thi. NAT/PAT do thành viên 2 toàn quyền triển khai. Cấu hình TV3 không sinh ACL NAT,
route-map PAT, lệnh dịch địa chỉ hoặc chỉ định cổng NAT inside/outside.

Kurose & Ross, 8th edition, §8.9.1, trang in 667–672: ACL xét từng gói theo thứ tự,
khớp đầu tiên quyết định; ACL với `established` chỉ xét cờ TCP, không giữ bảng phiên.
Vì vậy ACL ở SVI dùng để phân đoạn; ZBF ở edge dùng để theo dõi phiên Internet.
§4.3.3, trang 344–346 giải thích bảng dịch địa chỉ/cổng: PAT không thay thế firewall.
§6.4.1 và §4.3.2 giải thích ARP và DHCP; snooping/DAI là cơ chế Cisco triển khai
thêm dựa trên các nguyên lý này.

## Địa chỉ dịch vụ

| Vai trò | IPv4 | IPv6 | Trạng thái |
|---|---|---|---|
| DNS/DHCP/NTP/syslog | 10.1.160.10 | 2001:db8:1:90::10 | Đã có kế hoạch server, thành viên 1 triển khai dịch vụ |
| IoT HTTPS/MQTT TLS | 10.1.160.20 | 2001:db8:1:90::20 | Endpoint lab cần dựng |
| Voice SIP TLS/RTP | 10.1.160.30 | 2001:db8:1:90::30 | Endpoint lab cần dựng |
| Finance HTTPS | 10.1.160.40 | 2001:db8:1:90::40 | Endpoint lab cần dựng |
| WLC CAPWAP | 10.1.160.50 | 2001:db8:1:90::50 | Design-only nếu chưa có WLC |
| Ứng dụng chung HTTPS | 10.1.160.60 | 2001:db8:1:90::60 | Endpoint lab cần dựng |
| HCMC-AUTO01 | 10.1.252.100 | 2001:db8:1:99::100 | Máy quản trị được phép |

Các IPv4 dịch vụ đều nằm trong subnet HQ VLAN 90 đã có. Không tự gán chúng vào
server đang chạy; dựng host hoặc alias và listener khi kiểm thử. IPv6 dùng hậu tố
được ghi trong bảng (chuỗi `::20` là số hex), không chuyển suffix decimal sang hex.
`Automation/security_model.yaml` là đầu vào của trình sinh cấu hình.

## Policy matrix

Các rule áp inbound trên SVI ở cả hai core HQ, hai L3 switch Hanoi và L3 switch Da
Nang. `M3-V<vlan>-4` và `M3-V<vlan>-6` tương ứng IPv4/IPv6. Trừ bootstrap DHCP và
ND/HSRP link-local, nguồn phải thuộc đúng subnet VLAN; cuối ACL luôn deny có log.

| Nguồn | Đích | Dịch vụ/cổng | Quyết định | Lý do |
|---|---|---|---|---|
| Client DHCP | Relay/broadcast | UDP 68→67 | Permit | Nhận/renew lease trước khi có IP |
| Client hợp lệ | Infrastructure .10 | TCP/UDP 53, UDP 123 | Permit | DNS và đồng bộ giờ |
| Guest 50 | Internet | IPv4 đã qua ZBF/PAT | Permit | Internet-only; ngoại lệ DNS/DHCP nội bộ |
| Guest 50 | RFC1918 / site IPv6 / ULA | Mọi dịch vụ khác | Deny + log | Cách ly nội bộ |
| Finance 10 | Finance .40 và app .60 | TCP 443 | Permit | Ứng dụng theo vai trò |
| Corp 20/30/60 | App .60 | TCP 443 | Permit | Quyền tối thiểu |
| Corp/Finance | Cùng VLAN nghiệp vụ ở site khác | IP/IPv6 | Permit | Kết nối cùng miền nghiệp vụ qua WAN |
| Corp/Finance | VLAN nghiệp vụ khác / IoT / Mgmt | Khác các ngoại lệ trên | Deny + log | Phân đoạn ngang |
| Corp/Finance | Internet | IPv4 đã qua ZBF/PAT | Permit | SaaS/Internet |
| IoT 40–45 | IoT .20 | TCP 443, 8883 | Permit | HTTPS và MQTT TLS |
| IoT | Corp / Mgmt / Internet | Khác các ngoại lệ DNS/NTP | Deny + log | Không cho thiết bị IoT tự do đi ra |
| Voice 80 | Voice .30 | TCP/UDP 5061, UDP 16384–32767 | Permit | Signalling và RTP lab |
| WLAN 70 | WLC .50 | UDP 5246–5247 | Permit | CAPWAP nếu triển khai |
| Admin .100 | Mạng nội bộ | IP/IPv6 | Permit | Quản trị; VTY vẫn chỉ nhận SSH |
| Client/server | Admin .100 | TCP ACK/RST, ICMP echo-reply | Permit | Đường trả lời chẩn đoán; stateless |
| Nguồn khác trên VLAN 99 | Routed destination | IP/IPv6 | Deny + log | Chỉ một máy quản trị |
| Infrastructure .10 | Client/relay trong các site | DNS/NTP response, UDP 67→67/68 | Permit | Đường trả lời DNS/DHCP/NTP |
| Infrastructure .10 | giaddr trên SVI client (IPv4) | UDP 67→67 | Permit | Trả lời relay có thể vào SVI của switch HSRP kia qua L2, phải qua ACL inbound của SVI đó |
| DNS .10 | Simulated upstream 192.0.2.53 | TCP/UDP 53 | Permit | DNS forwarding qua ZBF/PAT |
| Các server ứng dụng | Đúng VLAN được cấp quyền | TCP established hoặc UDP service reply | Permit | Reply ACL, không phải stateful inspection |
| Server VLAN 90 | Mọi đích còn lại | IP/IPv6 | Deny + log | Server không tự khởi tạo kết nối tùy ý |
| Inside | Outside | TCP/UDP/ICMP | Inspect | Giữ trạng thái phiên Internet |
| Outside | Inside | Phiên mới không được yêu cầu | Drop | Không có zone-pair mở phiên chiều ngược |
| ISP peer | Router self/public IP | TCP 179 hai chiều | Pass | Không làm mất eBGP |
| VPN peer đã khai báo | Router self/public IP | UDP 500/4500, ESP | Pass | IKE và GRE được mã hóa trong ESP |
| Outside | Router public IP | ICMP unreachable/time-exceeded/echo-reply | Pass | PMTU, chẩn đoán lỗi và trả lời ping do chính router phát (self->OUTSIDE không inspect); echo request từ ngoài vẫn bị drop |
| Outside | Router self | Còn lại | Drop + log | Không mở quản trị từ ISP |

DHCPv6 discovery/RS/HSRPv6 có ngoại lệ link-local. NS/NA có ngoại lệ riêng như ACL
IPv6 mặc định của IOS, gồm cả unicast Neighbor Unreachability Detection. Không mở
toàn bộ ICMPv6. DHCPv6 và IPv6 DNS/NTP cần server tương ứng
do thành viên 1 dựng; ACL không tạo ra dịch vụ. IPv6 **Internet** bị đóng cả hai
chiều trên physical WAN tới khi có ISP routing và firewall IPv6 được kiểm chứng.
IPv6 nội bộ qua GRE có thể dùng sau khi thành viên 2 hoàn thành MP-BGP/OSPFv3.
Đây là giới hạn rõ ràng, không được ghi thành IPv6 Internet đã hoạt động.

## L2 và quản trị

- Snooping/DAI bật trên các VLAN DHCP 10/20/30/40–45/50/60/70/80 có ở từng site.
  VLAN 90/99 dùng IP tĩnh nên không đưa vào DAI nếu chưa có ARP ACL/binding tĩnh.
- Uplink trunk và Port-channel1 tin cậy theo model; không trust cổng người dùng.
  Riêng HCMC-ACC-SW01 Gi0/2 nối DHCP server .10 được snooping-trust. Một rogue server
  trên cổng khác phải bị chặn ở access switch đầu tiên.
- Không chèn Option 82 để tương thích relay hiện tại. Binding không tự tồn tại sau
  reload: renew lease trước khi kiểm thử DAI; chỉ cấu hình database persistence khi
  đã xác định filesystem/URL của image.
- Port-security max 2 MAC, sticky, violation restrict. **MAC thứ ba** vượt giới hạn;
  chỉ cắm MAC thứ hai sẽ không tạo vi phạm. Sticky có thể cần xóa khi thay endpoint.
- PortFast/BPDU Guard chỉ trên host access port; không áp lên routed port/trunk.
  Port chưa dùng được gán VLAN 999 và shutdown. Model giả định Gi0/0–Gi1/3;
  đối chiếu `show interfaces status` khi image có số cổng khác.
- Chỉ SSHv2, AAA local, timeout; VTY 0–15 có allowlist IPv4/IPv6 cùng lúc. Bootstrap
  local user và RSA key trên console trước khi nạp overlay; secrets không có trong Git.
- HTTP/HTTPS và toàn bộ SNMP bị tắt khi không sử dụng. Không tuyên bố SNMPv3 đang
  chạy. Nếu cần SNMP, tạo riêng authPriv user từ console, giới hạn host .100 và
  chứng minh `show snmp user`; không bật community v1/v2c. HTTPS chỉ bật sau khi có
  certificate và phương án AAA/ACL cho HTTP server được kiểm tra riêng.

## Nâng cấp 20/11 (cờ `features` trong security_model.yaml)

| Cờ | Sinh ra | Lý do thiết kế |
|---|---|---|
| `radius` | `radius server TVI-RADIUS-1` (10.1.160.10, 1812/1813), `aaa ... group TVI-RADIUS local`, accounting exec; source Vlan99 (switch truy cập) hoặc Loopback0 | Tài khoản tập trung, có log đăng nhập. `local` dự phòng khi RADIUS chết; console dùng method list `CONSOLE` = local để không bao giờ tự khóa mình. ACL VLAN 99/VLAN server mở đúng UDP 1812/1813 |
| `ntp_auth` | `ntp authenticate`, `ntp trusted-key 1`, `ntp server 10.1.160.10 key 1` | Chống giả thời gian (log, chứng chỉ, timer). Khóa MD5 gõ tay, chrony trên SRV01 dùng cùng khóa |
| `copp` | ACL + class `M3-COPP-ROUTING/MGMT/ICMP`, `policy-map M3-COPP` dưới `control-plane`; `login block-for 120 attempts 5 within 60` | Bảo vệ CPU router trước flood ICMP/SSH. Lớp định tuyến/VPN (BGP, OSPF, BFD, IKE, ESP) chỉ police với `exceed-action transmit` nên không bao giờ làm rớt neighbor |
| `wan_antispoof` | ACL `M3-WAN-ANTISPOOF` vào trên cổng WAN: chặn RFC1918, loopback, 0/8, link-local, CGNAT, multicast, class E | BCP 38 phía vào. Không dùng uRPF strict vì iBGP RTR01-RTR02 và chi nhánh dual-WAN tạo đường bất đối xứng; uRPF loose không chặn được RFC1918. Dải TEST-NET (192.0.2/24, 198.51.100/24, 203.0.113/24) là "Internet" của lab nên không bị chặn |
| `ipv6_fhs` | `ipv6 nd raguard policy M3-RA-HOST/M3-RA-ROUTER`, `ipv6 dhcp guard policy M3-DHCP6-CLIENT/M3-DHCP6-SERVER` | Cổng máy trạm không được phát RA/DHCPv6 server; uplink tin cậy dùng vai trò router/server. Bổ sung cho DAI (chỉ IPv4). Cần image switch hỗ trợ IPv6 FHS; vIOS-L2 hiện tại từ chối |

| `bfd_wan` | Trong `M3-WAN-SELF`: `permit udp host <ISP> host <WAN> eq 3784` và `permit udp host <WAN> host <WAN> eq 3785` | BGP với ISP dùng `fall-over bfd` (TV2 task 7). Không mở thì ZBF self drop gói BFD, phiên BFD không bao giờ lên. Echo 3785 là gói router tự gửi cho chính nó, ISP phản xạ lại |
| `t5` | Hà Nội/Đà Nẵng: Tunnel3 vào zone INSIDE + `qos pre-classify`; ZBF self mở IKE 500/4500 và ESP giữa 203.0.113.6 và 203.0.113.10 | Tunnel T5 (TV2 task 10). Cổng không thuộc zone nào thì không chuyển được traffic với cổng có zone, nên thiếu dòng này là T5 chết |

Tắt toàn bộ cờ thì `render_security.py` sinh lại đúng bản 18/11 (có test).

## Giới hạn cần bảo vệ trong báo cáo

ACL SVI không chặn được hai máy cùng broadcast domain hoặc giả mạo IP của máy quản
trị trong chính VLAN 99. DAI là IPv4; IPv6 RA Guard/DHCPv6 Guard đã được sinh nhưng
chỉ có hiệu lực trên image switch hỗ trợ, và chưa có IPv6 ND inspection/Source Guard.
TCP `established`/UDP service-reply chỉ là lọc stateless, server đã bị chiếm có thể
lạm dụng rule trả lời. ZBF edge không sửa giới hạn này cho liên VLAN. Production
cần firewall giữa zones, IP Source Guard/802.1X và IPv6 first-hop security theo
khả năng platform. Fragment/extension-header và ACL log flooding cũng cần đo trên
image thật. Không diễn giải VLAN isolation thành micro-segmentation theo endpoint.

Không cho phép GRE trần từ ISP: overlay dùng GRE được bảo vệ bằng IPsec. T5
(Tunnel3) được bật bằng cờ `t5`, khai báo `t5: {wan, peer, tunnel}` cho cả hai router
trong `security_model.yaml`; đổi IP/cổng T5 phải sửa đồng thời cấu hình TV2, model này và sơ đồ. ZBF self control hiện chỉ hỗ trợ ISP IPv4.

## Tài liệu triển khai chính thức

- [Cisco IOS 15M&T ZBF](https://www.cisco.com/c/en/us/td/docs/ios-xml/ios/sec_data_zbf/configuration/15-mt/sec-data-zbf-15-mt-book/sec-zone-pol-fw.html): zone-pair, self zone, pass ESP/GRE.
- [Cisco DAI](https://www.cisco.com/c/en/us/td/docs/switches/lan/catalyst9600/software/release/17-4/configuration_guide/sec/b_174_sec_9600_cg/configuring_dynamic_arp_inspection.pdf): snooping binding và ARP ACL cho static host; đối chiếu lệnh với vIOS-L2.
- [Cisco port security](https://www.cisco.com/c/en/us/td/docs/switches/lan/catalyst_microswitches/software/releases/15_2_7_e/configuration_guide/security/b_1527e_security_cms_cg/configuring_port_security.html): maximum/sticky/restrict.
- [Netmiko API](https://ktbyers.github.io/netmiko/docs/netmiko/): strict SSH host keys, checked config commands, save_config.
