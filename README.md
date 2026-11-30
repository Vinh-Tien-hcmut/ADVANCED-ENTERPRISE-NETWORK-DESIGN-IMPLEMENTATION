# TechViet Innovations (TVI) – Large Enterprise Network Design & Implementation

**Môn học:** Mạng máy tính (CO3093) — **Lớp:** TN02 — **Học kỳ:** 261  
**Giảng viên hướng dẫn:** TS. Nguyễn Lê Duy Lai  
**Nền tảng mô phỏng:** EVE-NG Community Edition (26 nút mạng đồng thời: Cisco vIOS 15.2, Cisco vIOS-L2 15.2(4.0.55)E, Ubuntu Linux, VPCS)

## Thành viên nhóm

| Vai trò | Họ và tên | MSSV | Phụ trách chính |
|---|---|---|---|
| **TV1** | Huỳnh Tấn Tiến | `2413468` | Kiến trúc mạng, Quy hoạch IPv4/IPv6 (`IP_Schema.xlsx`), Hạ tầng Lớp 2 (VLAN, 802.1Q, LACP, Rapid PVST+), HSRP (`track 20`), DHCP/DNS tập trung |
| **TV2** | Huỳnh Hoàng Anh | `2410078` | Định tuyến Underlay (OSPF + BFD 300 ms), Overlay & WAN (eBGP/iBGP, GRE-over-IPsec gồm `Tunnel3`, IKE DPD, IP SLA, Bogon/Max-Prefix), NAT/PAT, Failover WAN |
| **TV3** | Lương Hoàng Vĩnh Tiến | `2413477` | Bảo mật đa lớp (ACL liên VLAN, ZBF, DHCP Snooping/DAI/Port Security, CoPP, WAN Anti-Spoof, NTP Auth, AAA RADIUS), QoS (DSCP/LLQ), Tự động hóa Python/Netmiko, Kiểm thử & Tổng hợp báo cáo |

---

## Tóm tắt kết quả triển khai & kiểm thử (Lab EVE-NG CE 26 nút, 17/11–29/11/2026)

- **Phạm vi đã triển khai và kiểm thử thực tế trên lab (62 hạng mục kiểm thử: 48 cốt lõi + 14 nâng cấp):**
  - **59 Đạt toàn phần (`PASS`):** Toàn bộ hạ tầng Lớp 2 (`L2-01` 7/7 switch, `L2-02` trunking, `L2-06` cổng trống VLAN 999), FHRP/DHCP/DNS, OSPF + BFD 300 ms, eBGP/iBGP, 5 đường hầm GRE/IPsec (gồm đường hầm trực tiếp Hà Nội – Đà Nẵng `Tunnel3` LP 250), NAT/PAT cục bộ, ACL phân đoạn vi mô, ZBF, L2 Security (DHCP Snooping, DAI, Port Security), SSHv2 & ACL VTY (`SE-03`/`SE-07`), CoPP, WAN Anti-Spoof, NTP xác thực MD5, AAA RADIUS có dự phòng cục bộ, QoS LLQ (`0 drops` cho thoại EF khi nghẽn WAN), Tự động hóa `auto_provision.py` và 6 kịch bản Failover / End-to-End (`FO-03` có BFD chuyển mạch `< 1 s`, mất `1/1000` gói).
  - **2 Đạt trên Router / N-A trên Switch (`OS-04`, `OS-06`):** OSPFv3 đạt `FULL` và học tuyến IPv6 OSPF trên cặp router biên `HCMC-EDGE-RTR01 ↔ RTR02`; switch `vIOS-L2 15.2(4.0.55)E` không hỗ trợ OSPFv3.
  - **1 Không áp dụng (`SE-10` — `N-A`):** IPv6 ND RA Guard không được hỗ trợ trên image `vIOS-L2 15.2(4.0.55)E` (đã có bằng chứng `show version`; policy có trong overlay thiết kế). Chính sách nhóm **tắt hoàn toàn SNMP** (`SE-08`) để thu hẹp bề mặt tấn công.
  - **Hạng mục Chỉ thiết kế (Design-only):** Data Center Spine-Leaf EVPN-VXLAN, Wi-Fi WLC/CAPWAP (Wi-Fi 6/7), ZTNA/SASE cho nhân sự từ xa, và bộ điều khiển SD-WAN thương mại.
- **Bảo mật cấu hình & xuất cấu hình lab thật:** 100% tệp cấu hình và mã nguồn sạch mật khẩu rõ (`Tools/secret_scan.py` trả về `0` cảnh báo). Toàn bộ 11 tệp cấu hình xuất trực tiếp từ lab thật (ngày 27/11 và cập nhật lại `HCMC-ACC-SW02`, `HANOI-RND-SW01` ngày 29/11 sau khi vá `Gi0/3`, đã che `<REDACTED>`) nằm tại `Configurations/<Site>_Startup_Configs/`. Bản sinh thiết kế cho CI nằm tại `Configurations/Generated/`.
- **Đóng gói nộp LMS:** Chạy lệnh dưới đây để tạo gói nộp chuẩn `dist/TVI_Project_<MaNhom>.zip` (chỉ gồm 5 thư mục `Report/`, `Configurations/`, `Automation/`, `Diagrams/`, `Evidence/` và `README.md`, loại bỏ thư mục nháp/trung gian):
  ```bash
  python Tools/build_submission_package.py --group GroupXX
  ```

---

## Cấu trúc thư mục

```text
.
├── README.md                                  # Tài liệu tổng quan và hướng dẫn chạy
├── Report/
│   ├── TVI_Technical_Explanation_Report.pdf   # Báo cáo kỹ thuật hoàn chỉnh (66 trang)
│   └── Member3_Sections.md                    # Nguồn markdown phần bảo mật/QoS/automation
├── Configurations/
│   ├── HQ_Startup_Configs/                    # 6 running-config HQ xuất từ lab (<REDACTED>) + scripts HCMC-SRV01
│   ├── Hanoi_Startup_Configs/                 # 3 running-config Hà Nội xuất từ lab (<REDACTED>)
│   ├── DaNang_Startup_Configs/                # 2 running-config Đà Nẵng xuất từ lab (<REDACTED>)
│   ├── ISP_Sim_Configs/                       # ISPA-RTR01.cfg, ISPB-RTR01.cfg
│   └── Generated/                             # Cấu hình sinh từ generator để CI đối chiếu IP_Schema.xlsx
├── Diagrams/
│   ├── Physical_Topology.drawio               # Sơ đồ vật lý đầy đủ chi tiết cổng & IP
│   ├── Physical_Topology_Split_2Pages.drawio  # Sơ đồ vật lý tách 2 trang (HQ & WAN/Chi nhánh) cho báo cáo
│   ├── Logical_Topology.drawio                # Sơ đồ logic (lớp phủ WAN & nội bộ site)
│   └── IP_Schema.xlsx                         # Quy hoạch IPv4 VLSM, IPv6, P2P/Tunnel, dung lượng 2030
├── Automation/
│   ├── auto_provision.py                      # Script Netmiko bất biến (idempotent) cấu hình & backup
│   ├── inventory.yaml                         # Danh sách 11 thiết bị quản trị (không chứa mật khẩu)
│   ├── payload.yaml                           # Cấu hình nền (domain, NTP, syslog, banner, AAA) & VLAN
│   ├── render_security.py, security_model.yaml# Sinh overlay bảo mật/QoS cho từng thiết bị
│   ├── deploy_config.py                       # Đẩy cấu hình qua SSH theo khối & kiểm tra drift
│   ├── collect_evidence.py, evidence_plan.yaml# Thu thập bằng chứng show tự động
│   ├── traffic_probe.py                       # Công cụ phát/đo gói UDP có DSCP cho kiểm thử QoS
│   ├── requirements.txt                       # Thư viện Python cần thiết
│   ├── tests/                                 # Unit tests offline (unittest)
│   ├── backups/                               # Bản sao lưu mẫu (<host>_<YYYYMMDD_HHMMSS>_backup.cfg) & samples/
│   └── logs/                                  # Nhật ký thực thi (automation.log)
└── Evidence/
    ├── Verification_Matrix.xlsx               # Ma trận kiểm thử tổng hợp (62 hạng mục)
    ├── EVIDENCE_CHECKLIST.md                  # Danh mục đối chiếu bằng chứng chi tiết
    └── L2/, FHRP_DHCP/, OSPF/, BGP_WAN/, Security/, QoS/, Failover/
```

---

## Hướng dẫn chạy Tự động hóa mạng (`Automation/auto_provision.py`)

### 1. Điều kiện tiên quyết
- Máy điều khiển `HCMC-AUTO01` (`10.1.252.100/25`, VLAN 99) kết nối tới dải địa chỉ quản trị trong `Automation/inventory.yaml` qua SSHv2 (cổng `22`).
- Khóa host SSH của các thiết bị đã được xác minh và lưu trong `~/.ssh/known_hosts` (script bật `ssh_strict=True`).

### 2. Cài đặt môi trường Python
```bash
cd Automation
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Nạp thông tin đăng nhập qua biến môi trường (không lưu mật khẩu vào tệp)
```bash
export TVI_SSH_USER=admin
read -rs TVI_SSH_PASS && export TVI_SSH_PASS
```
*(Nếu không đặt biến môi trường, chương trình sẽ nhắc nhập ẩn qua `getpass` một lần cho cả phiên.)*

### 4. Chạy kiểm thử và cấp phát
```bash
# 1) Chạy thử (dry-run): vẫn chụp backup trước thay đổi, lập kế hoạch nhưng không đẩy lệnh
python3 auto_provision.py --dry-run

# 2) Chạy thật toàn mạng: backup trước -> đẩy phần còn thiếu -> xác minh -> lưu startup -> backup sau
python3 auto_provision.py

# 3) Chạy lại lần thứ hai để kiểm chứng tính bất biến (idempotency -> toàn bộ báo SKIPPED)
python3 auto_provision.py

# 4) Các chế độ bổ sung
python3 auto_provision.py --limit HCMC-CORE-SW01          # Chạy giới hạn 1 thiết bị
python3 auto_provision.py --mode backup                   # Chỉ thu thập backup
python3 auto_provision.py --include-extended-vlans        # Bao gồm các VLAN mở rộng (40-90, 998, 999)
```

### 5. Kiểm tra kết quả & rà soát bảo mật
- Xem bản sao lưu trước/sau tại `Automation/backups/` (mẫu tại `Automation/backups/samples/`) và nhật ký tại `Automation/logs/automation.log`.
- Chạy kiểm tra đơn vị offline và quét bí mật từ thư mục gốc:
  ```bash
  python3 -m unittest discover -s Automation/tests -v
  python3 Tools/secret_scan.py
  ```
