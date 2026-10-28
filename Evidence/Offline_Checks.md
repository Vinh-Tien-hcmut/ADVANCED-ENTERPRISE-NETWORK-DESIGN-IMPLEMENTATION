# Kiểm tra phần mềm offline – Thành viên 3

Thực hiện ngày 28/10/2026 (Asia/Saigon), Windows, Python 3.12.14,
Netmiko 4.8.0, PyYAML 6.0.3. Thư viện kiểm thử cài riêng trong `.deps/` và được
Git-ignore; không thay đổi Python hệ thống.

| Kiểm tra | Kết quả thực tế |
|---|---|
| `python -m unittest discover -s Automation/tests -q` | 23 tests, OK |
| `python Automation/render_security.py` | 11 overlays consistent |
| `python Automation/render_security.py --check` | 11 overlays consistent |
| `python Automation/auto_provision.py --help` | CLI hiển thị đầy đủ lựa chọn |
| Parse AST theo grammar Python 3.10 | Không lỗi cú pháp |
| Docstring cho mọi function trong các file Python được thêm/sửa | Một dòng, không thiếu |

Các test sử dụng fake IOS SSH sessions, kiểm tra backup thực trong thư mục tạm,
readback state, no-op lần hai, input validation, exception isolation, strict host
keys, không rò credential vào log/repr và kiểm tra policy generated. Bộ đánh giá
IPv4 độc lập chạy các packet cases cho DHCP, DNS, Guest/IoT/Finance, spoofed source,
server replies và admin allowlist. IPv6 có kiểm tra policy attachment/structure;
chưa có packet/data-plane test trên image Cisco.

Probe UDP được kiểm tra frame sequence/timestamp, packet size, sequence gaps,
duplicate và nhiều sender bằng mocked socket/clock. Chưa có phép đo UDP trên WAN.

Không suy ra PASS cho lab: chưa thực hiện SSH vào các địa chỉ trong inventory,
boot vIOS, BGP/IPsec failover, NAT data plane, packet capture hay congestion test.
Không có số đo jitter/loss/outage mạng thực trong kết quả trên. Các test lab vẫn
NOT_RUN tại `Member3_Verification.md`.
