#!/bin/sh
# HCMC-SRV01 - cài đặt DHCP/DNS/NTP/syslog (THÀNH VIÊN 1, Step 4). Chạy bằng root trên node Linux của EVE-NG.
# Chưa kiểm chứng trên lab thật. Cần có đường ra Internet tạm thời (hoặc gói .deb tải sẵn) để apt cài đặt.
# Dùng:  sh HCMC-SRV01_setup.sh   (đặt cạnh file HCMC-SRV01_dhcp-dns.conf)
set -eu

IF=eth0
HERE="$(cd "$(dirname "$0")" && pwd)"

# 1) Địa chỉ tĩnh (không bền qua reboot - ghi vào netplan/interfaces nếu image yêu cầu)
ip link set "$IF" up
ip addr replace 10.1.160.10/24 dev "$IF"
ip route replace default via 10.1.160.1
ip -6 addr replace 2001:db8:1:90::10/64 dev "$IF"
ip -6 route replace default via 2001:db8:1:90::1

# 2) Gói
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y dnsmasq chrony rsyslog

# 3) dnsmasq (DHCP + DNS)
install -m 0644 "$HERE/HCMC-SRV01_dhcp-dns.conf" /etc/dnsmasq.d/tvi.conf
dnsmasq --test

# 4) NTP: phục vụ toàn dải 10.0.0.0/8 (nguồn thời gian nội bộ vì lab không ra Internet)
cat > /etc/chrony/conf.d/tvi.conf <<'EOF'
allow 10.0.0.0/8
allow 2001:db8::/32
local stratum 10
EOF

# 5) syslog: nhận UDP/514 từ thiết bị, ghi mỗi thiết bị một file /var/log/tvi/<host>.log
mkdir -p /var/log/tvi
cat > /etc/rsyslog.d/10-tvi.conf <<'EOF'
module(load="imudp")
input(type="imudp" port="514")
template(name="TviFile" type="string" string="/var/log/tvi/%HOSTNAME%.log")
if $fromhost-ip startswith '10.' then ?TviFile
& stop
EOF

systemctl enable dnsmasq chrony rsyslog
systemctl restart dnsmasq chrony rsyslog
systemctl --no-pager --lines=0 status dnsmasq chrony rsyslog || true
echo "Xong. Kiểm tra: journalctl -u dnsmasq -f   |   nslookup hcmc-core-sw01.tvi.lab 10.1.160.10"
