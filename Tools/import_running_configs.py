#!/usr/bin/env python3
"""Đưa running-config thật (task 19 TV1) từ backup của AUTO01 vào repo, đã bỏ bí mật.

Đầu vào: các file `<host>_<stamp>_backup.cfg` do `auto_provision.py --mode backup` sinh ra
(chép từ AUTO01 về `Automation/backups/`, thư mục này bị .gitignore).
Đầu ra:  `Configurations/<Site>_Startup_Configs/<host>.cfg` (chỉ phần `show running-config`).

Bản sinh từ generator (thiết kế, CI so với IP_Schema) nằm riêng ở `Configurations/Generated/`, không bị ghi đè.

Chạy ở gốc repo:  python Tools/import_running_configs.py [--src Automation/backups] [--date 2026-11-27]
"""
from __future__ import annotations

import argparse
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MASK = "<REDACTED>"
SITE_DIR = {"HCMC": "HQ_Startup_Configs", "HANOI": "Hanoi_Startup_Configs", "DANANG": "DaNang_Startup_Configs"}

# (mẫu, phần giữ lại). Mọi bí mật sau từ khóa được thay bằng <REDACTED>.
SECRET_RULES: list[re.Pattern[str]] = [
    re.compile(r"^(\s*enable (?:secret|password)(?: \d+)?) \S+"),
    re.compile(r"^(\s*username \S+(?: privilege \d+)? (?:secret|password)(?: \d+)?) \S+"),
    re.compile(r"^(\s*crypto isakmp key(?: \d+)?) \S+( address .*)$"),
    re.compile(r"^(\s*(?:pre-shared-key|key-string)(?: \d+)?) \S+"),
    re.compile(r"^(\s*ntp authentication-key \d+ \S+) \S+(.*)$"),
    re.compile(r"^(\s*(?:password|secret)(?: \d+)?) \S+"),  # line vty/con
    re.compile(r"^(\s*snmp-server community) \S+(.*)$"),
    re.compile(r"^(\s*ip ospf message-digest-key \d+ md5(?: \d+)?) \S+"),
    re.compile(r"^(\s*ip ospf authentication-key(?: \d+)?) \S+"),
    re.compile(r"^(\s*neighbor \S+ password(?: \d+)?) \S+"),
    re.compile(r"^(\s*standby \d+ authentication(?: md5 key-string)?(?: \d+)?) \S+"),
    re.compile(r"^(\s*radius-server key(?: \d+)?) \S+"),
    re.compile(r"^(\s*tacacs-server key(?: \d+)?) \S+"),
]


RADIUS_KEY = re.compile(r"^(\s+key(?: [0-9])?) \S+$")  # trong khối `radius server X`


def redact_line(line: str, parent: str = "") -> str:
    if parent.startswith("radius server") and RADIUS_KEY.match(line):
        return f"{RADIUS_KEY.match(line).group(1)} {MASK}"
    for rule in SECRET_RULES:
        m = rule.match(line)
        if m:
            tail = m.group(2) if m.re.groups >= 2 else ""
            return f"{m.group(1)} {MASK}{tail}"
    return line


def running_section(text: str) -> str:
    """Lấy phần `show running-config` trong file backup."""
    m = re.search(r"(?ms)^! COMMAND: show running-config\n(.*?)(?=^! COMMAND: |\Z)", text)
    if not m:
        raise ValueError("không thấy '! COMMAND: show running-config'")
    return m.group(1)


def sanitize(config: str) -> str:
    out: list[str] = []
    in_cert = False
    parent = ""
    for raw in config.splitlines():
        line = raw.rstrip()
        if line.startswith(("Building configuration", "Current configuration")):
            continue
        # Bỏ khối hex chứng chỉ self-signed: dài, không có giá trị đọc, đổi mỗi lần tạo khóa.
        if re.match(r"^ certificate (self-signed|ca) ", line):
            in_cert = True
            out.append(f"{line}\n  ! <certificate hex omitted>")
            continue
        if in_cert:
            if line.strip() == "quit":
                in_cert = False
                out.append(line)
            continue
        if line and not line[0].isspace():
            parent = line
        out.append(redact_line(line, parent))
    while out and not out[-1].strip():
        out.pop()
    return "\n".join(out).strip("\n") + "\n"


def latest_backups(src: Path) -> dict[str, Path]:
    """Mỗi host lấy file backup mới nhất (tên file có stamp UTC nên sắp xếp chuỗi là đủ)."""
    latest: dict[str, Path] = {}
    for path in sorted(src.glob("*_backup.cfg")):
        host = re.match(r"^(.+?)_\d{8}_\d{6}", path.name)
        if host:
            latest[host.group(1)] = path
    return latest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--src", type=Path, default=ROOT / "Automation" / "backups")
    parser.add_argument("--date", default=date.today().isoformat())
    args = parser.parse_args()
    found = latest_backups(args.src)
    if not found:
        raise SystemExit(f"no *_backup.cfg in {args.src}")
    for host, path in sorted(found.items()):
        site = host.split("-", 1)[0]
        if site not in SITE_DIR:
            print(f"{host}: skipped (unknown site {site})")
            continue
        out = ROOT / "Configurations" / SITE_DIR[site] / f"{host}.cfg"
        text = sanitize(running_section(path.read_text(encoding="utf-8", errors="replace")))
        out.write_text(f"! {host} - cấu hình XUẤT TỪ LAB EVE-NG ({args.date}, show running-config qua\n"
                       f"! auto_provision.py --mode backup), bí mật đã thay bằng {MASK}.\n"
                       f"! Bản thiết kế sinh từ generator: Configurations/Generated/{SITE_DIR[site]}/{host}.cfg\n" + text,
                       encoding="utf-8", newline="\n")
        print(f"{host}: {path.name} -> {out.relative_to(ROOT)} ({text.count(MASK)} secrets masked)")


if __name__ == "__main__":
    main()
