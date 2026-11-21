#!/bin/sh
# HCMC-SRV01 - FreeRADIUS (task 14) + khóa NTP MD5 cho chrony (task 13). Chạy bằng root SAU HCMC-SRV01_setup.sh.
# Mọi bí mật được nhập tại chỗ (không hiện trên màn hình), KHÔNG ghi vào repo.
# Thiết bị dùng: RADIUS key = <RADIUS_KEY>, NTP key 1 = <NTP_KEY> (xem dòng "NHAP TAY" trong Paste_Ready/*_2_security.txt).
# Chưa kiểm chứng trên lab: cần apt có Internet tạm thời như bước cài dnsmasq.
set -eu

ask() {  # ask <tên biến> <lời nhắc>: đọc giá trị ẩn, không rỗng
    printf '%s: ' "$2"; stty -echo; read -r val; stty echo; echo
    [ -n "$val" ] || { echo "Giá trị rỗng, dừng."; exit 1; }
    eval "$1=\$val"
}

ask RADIUS_KEY "RADIUS shared secret (giống 'key' trong radius server TVI-RADIUS-1)"
ask NTP_KEY "NTP MD5 key id 1 (ASCII, tối đa 16 ký tự, giống ntp authentication-key 1)"
printf 'Tên user đăng nhập thiết bị (vd. user của auto_provision): '; read -r ADMIN_USER
ask ADMIN_PASS "Mật khẩu của $ADMIN_USER"

export DEBIAN_FRONTEND=noninteractive
apt-get install -y freeradius freeradius-utils

RAD=/etc/freeradius/3.0
# Client: mọi thiết bị mạng nội bộ 10.0.0.0/8 (Loopback0 router/switch L3, SVI VLAN 99 switch truy cập).
cat > "$RAD/clients.conf.d-tvi" <<EOF
client tvi-network {
    ipaddr = 10.0.0.0/8
    secret = $RADIUS_KEY
    shortname = tvi-devices
}
EOF
grep -q 'clients.conf.d-tvi' "$RAD/clients.conf" || echo '$INCLUDE clients.conf.d-tvi' >> "$RAD/clients.conf"
chmod 640 "$RAD/clients.conf.d-tvi"; chgrp freerad "$RAD/clients.conf.d-tvi"

# User quản trị: Service-Type Administrative-User => IOS cấp privilege 15 qua 'aaa authorization exec'.
USERS="$RAD/mods-config/files/authorize"
sed -i "/^$ADMIN_USER[[:space:]]/,/^\$/d" "$USERS"
{ printf '%s Cleartext-Password := "%s"\n' "$ADMIN_USER" "$ADMIN_PASS"
  printf '\tService-Type = Administrative-User,\n\tCisco-AVPair = "shell:priv-lvl=15"\n\n'; cat "$USERS"; } > "$USERS.new"
mv "$USERS.new" "$USERS"; chmod 640 "$USERS"; chgrp freerad "$USERS"

freeradius -C   # kiểm tra cú pháp
systemctl enable freeradius && systemctl restart freeradius

# NTP: chrony ký phản hồi bằng khóa mà client yêu cầu (key 1). Dùng keyfile mặc định của Ubuntu.
KEYS=/etc/chrony/chrony.keys
touch "$KEYS"; sed -i '/^1 MD5 /d' "$KEYS"; printf '1 MD5 %s\n' "$NTP_KEY" >> "$KEYS"; chmod 640 "$KEYS"
grep -q '^keyfile' /etc/chrony/chrony.conf || echo "keyfile $KEYS" >> /etc/chrony/chrony.conf
systemctl restart chrony

unset RADIUS_KEY NTP_KEY ADMIN_PASS val
echo "Xong. Thử: radtest $ADMIN_USER '<mật khẩu>' 127.0.0.1 0 testing123   (hoặc từ router: test aaa group TVI-RADIUS $ADMIN_USER <mk> new-code)"
echo "Trên thiết bị: show aaa servers | show ntp associations detail | include authenticated"
