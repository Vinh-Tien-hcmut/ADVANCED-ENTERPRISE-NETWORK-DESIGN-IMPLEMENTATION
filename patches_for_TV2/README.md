# Gửi TV2 (phát hiện khi TV1 chạy offline_ping_sim / check_wan_vs_schema)

1. `aggregate-address ... summary-only` không có route con nên BGP không quảng bá prefix site: mô phỏng liên site 0/10, DHCP relay 1/5. Đây là việc #2 trong bảng. Áp `keep_network_statement.patch` (`patch -p1 < patches_for_TV2/keep_network_statement.patch`), rồi sinh lại: kết quả mô phỏng liên site 10/10, DHCP relay 5/5, AUTO01 26/26.
2. Sau bước 1 vẫn còn Failover 62/70: FO-03 và "EDGE-RTR01 chết" bị routing loop HANOI <-> DANANG qua T5 (8 ca). Cần xem route-map/AD của T5 (không cho Hà Nội và Đà Nẵng học prefix HCMC của nhau qua T5 khi HQ còn đường khác).
3. `python Tools/check_wan_vs_schema.py` báo 14 chỗ lệch IPv6: Loopback `2001:db8:<site>:ffff::x` (schema: `:ff::x`) và tunnel `2001:db8:fe:N::` (schema: `2001:db8:0:1::N`). Đây là lỗi FIX_NOTES #5, #6 quay lại. Sửa generator hoặc sửa IP_Schema.xlsx cho thống nhất.
4. `tv2_routing_generator.py` đọc PSK từ biến môi trường `TVI_IPSEC_PSK` và ghi vào overlay; `build_fix_configs.py` mới gỡ PSK. Luôn chạy build_fix_configs.py và secret_scan.py trước khi commit.
