#!/usr/bin/env python3
"""Sinh file dán bổ sung (delta) để nâng lab đang chạy bản 18/11 lên cấu hình TV1/TV2 trên main.

Dán nguyên Paste_Ready mới lên thiết bị đang chạy KHÔNG gỡ được dòng cũ (vd. `ip ospf hello-interval 1`,
`timers bgp 3 9`), nên script này so sánh Paste_Ready tại commit 18/11 với bản hiện tại và chỉ ghi:
  - dòng/khối mới (BFD, track, IP SLA, T5, prefix-list bogon, maximum-prefix...),
  - lệnh `no ...` cho timer OSPF/BGP đã bị bỏ khỏi thiết kế,
  - dòng `ip dhcp snooping trust` / `ip arp inspection trust` mới trên cổng thành viên LACP
    (TV3, commit 63939d1; delta của render_security.py không có phần này vì nó không gắn cờ feature).
Không ghi PSK/mật khẩu: các dòng `NHAP TAY` mới được giữ nguyên dạng chú thích để gõ tay.

Chạy ở gốc repo:  python Tools/build_lab_upgrade_delta.py  -> Paste_Ready/UPGRADE_LAB/<host>.txt
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_REF = "8570a65"  # cấu hình đang chạy trên lab (evidence 18/11)
OUT = ROOT / "Paste_Ready" / "UPGRADE_LAB"

BASE_FILES = {
    "ISPA-RTR01": "ISPA-RTR01.txt",
    "ISPB-RTR01": "ISPB-RTR01.txt",
    "HCMC-EDGE-RTR01": "HCMC-EDGE-RTR01_1_base_routing.txt",
    "HCMC-EDGE-RTR02": "HCMC-EDGE-RTR02_1_base_routing.txt",
    "HCMC-CORE-SW01": "HCMC-CORE-SW01.txt",
    "HCMC-CORE-SW02": "HCMC-CORE-SW02.txt",
    "HANOI-RND-RTR01": "HANOI-RND-RTR01_1_base_routing.txt",
    "HANOI-RND-SW01": "HANOI-RND-SW01.txt",
    "HANOI-RND-SW02": "HANOI-RND-SW02.txt",
    "DANANG-LOG-RTR01": "DANANG-LOG-RTR01_1_base_routing.txt",
    "DANANG-LOG-SW01": "DANANG-LOG-SW01.txt",
}
SECURITY_SWITCHES = ["HCMC-CORE-SW01", "HCMC-CORE-SW02", "HANOI-RND-SW01", "HANOI-RND-SW02", "DANANG-LOG-SW01"]

REMOVABLE = re.compile(r"^\s*(ip(?:v6)? ospf (hello|dead)-interval \d+|timers bgp \d+ \d+)\s*$")
TRUST = re.compile(r"^\s*ip (dhcp snooping|arp inspection) trust\s*$")


def git_show(path: str) -> str:
    return subprocess.run(["git", "show", f"{BASE_REF}:{path}"], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", check=True).stdout


def blocks(text: str) -> list[tuple[tuple[str, int], list[str]]]:
    """Khối = dòng không thụt lề + các dòng thụt lề phía dưới; khóa (header, lần thứ n)."""
    items: list[tuple[str, list[str]]] = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("!"):
            continue
        if line.startswith(" "):
            if items:
                items[-1][1].append(line)
        else:
            items.append((line, []))
    seen: dict[str, int] = {}
    out = []
    for header, children in items:
        seen[header] = seen.get(header, 0) + 1
        out.append(((header, seen[header]), children))
    return out


def with_af(children: list[str], wanted: set[int]) -> list[str]:
    """Giữ dòng ở vị trí `wanted`, thêm lại `address-family` bao ngoài cho dòng thụt 2 cấp."""
    out: list[str] = []
    af = None
    af_open = False
    for i, line in enumerate(children):
        stripped = line.strip()
        if line.startswith(" address-family"):
            if af_open:
                out.append(" exit-address-family")
            af, af_open = line, False
            continue
        if stripped == "exit-address-family":
            if af_open:
                out.append(" exit-address-family")
            af, af_open = None, False
            continue
        if i not in wanted:
            continue
        if line.startswith("  ") and af and not af_open:
            out.append(af)
            af_open = True
        out.append(line)
    if af_open:
        out.append(" exit-address-family")
    return out


def delta(old_text: str, new_text: str, only_trust: bool = False) -> list[str]:
    old = dict(blocks(old_text))
    out: list[str] = []
    for key, children in blocks(new_text):
        header = key[0]
        if header in ("exit", "end"):
            continue
        prev = old.get(key)
        if only_trust:
            prev_set = set(prev or [])
            add = [c for c in children if TRUST.match(c) and c not in prev_set]
            if add and header.startswith("interface "):
                out += [header, *add, "exit"]
            continue
        if prev is None:
            out += [header, *children] + (["exit"] if children else [])
            continue
        prev_set, new_set = set(prev), set(children)
        # bỏ giá trị số: lab có thể đang chạy LAB_TUNING (3/12) chứ không phải 1/3
        # vIOS báo "% Incomplete command" với `no timers bgp` trần (lab 27/11): đặt lại mặc định 60/180.
        removed = [" timers bgp 60 180" if c.strip().startswith("timers bgp")
                   else " no " + re.sub(r"( \d+)+$", "", c.strip())
                   for c in prev if c not in new_set and REMOVABLE.match(c)]
        wanted = {i for i, c in enumerate(children) if c not in prev_set}
        added = with_af(children, wanted) if header.startswith("router bgp") else [children[i] for i in sorted(wanted)]
        added = [c for c in added if not c.strip().startswith("description ")]
        if removed or added:
            out += [header, *removed, *added, "exit"]
    return out


def strip_ipv6_ospf(lines: list[str]) -> list[str]:
    """vIOS-L2 15.2(4.0.55)E không có OSPFv3 (OS-04 N-A): bỏ khối/dòng ipv6 ospf để không báo % Invalid."""
    # Lab 26/11: vIOS-L2 nhận `bfd interval` trên cổng routed nhưng KHÔNG có lệnh bfd trên SVI (Vlan900).
    out: list[str] = []
    skip = False
    header = ""
    for line in lines:
        if not line.startswith(" "):
            if line == "exit" and skip:
                skip = False
                continue
            header = line
            skip = line.startswith("ipv6 router ospf")
            if skip:
                continue
        elif skip or "ipv6 ospf" in line or (header.startswith("interface Vlan") and line.strip().startswith("bfd ")):
            continue
        out.append(line)
    return out


def mark_chunks(lines: list[str], size: int = 20) -> list[str]:
    """Chèn mốc '! ===== DOAN n =====' (chỉ ở dòng toàn cục) để dán console từng đoạn, tránh rớt dòng."""
    out: list[str] = []
    count, n = size, 0
    for line in lines:
        is_global = not line.startswith(" ") and line != "exit" and not line.startswith("!")
        if is_global and count >= size:
            n += 1
            out.append(f"! ===== DOAN {n} =====")
            count = 0
        out.append(line)
        count += 1
    return out


def manual_notes(old_text: str, new_text: str) -> list[str]:
    old = {l.strip() for l in old_text.splitlines()}
    return [l.strip() for l in new_text.splitlines()
            if "NHAP TAY" in l and l.strip() not in old and "PSK" in l
            and l.strip().replace("PSK KHI NAP LAB", "tren console") not in old]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for host, fname in BASE_FILES.items():
        rel = f"Paste_Ready/{fname}"
        old_text, new_text = git_show(rel), (ROOT / rel).read_text(encoding="utf-8")
        body = delta(old_text, new_text)
        if "-SW" in host:
            body = strip_ipv6_ospf(body)
        if host in SECURITY_SWITCHES:
            srel = f"Paste_Ready/{host}_2_security.txt"
            trust = delta(git_show(srel), (ROOT / srel).read_text(encoding="utf-8"), only_trust=True)
            if trust:
                body += ["! --- TV3: trust DHCP snooping/DAI tren cong thanh vien LACP (Po1) ---", *trust]
        notes = manual_notes(old_text, new_text)
        lines = [f"! UPGRADE_LAB {host}: nang cau hinh lab 18/11 len main (TV1/TV2). Sinh boi Tools/build_lab_upgrade_delta.py",
                 "! Dan qua CONSOLE, tung doan ~20 dong. Kiem tra khong co '% Invalid' roi moi write memory."]
        lines += [f"{n}" for n in notes]
        lines += ["configure terminal", *mark_chunks(body), "end"]
        (OUT / f"{host}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"{host}: {len(body)} dong")


if __name__ == "__main__":
    main()
