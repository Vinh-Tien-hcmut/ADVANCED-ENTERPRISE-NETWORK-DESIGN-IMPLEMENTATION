#!/usr/bin/env python3
"""Quét repo tìm mật khẩu/khóa thật trong cấu hình; chỉ chấp nhận chỗ trống dạng <...> hoặc dòng chú thích."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCAN = ("Configurations", "Paste_Ready", "Automation", "Evidence", "docs")
SUFFIXES = {".cfg", ".txt", ".yaml", ".yml", ".py", ".md", ".sh", ".conf"}
SKIP = {"secret_scan.py", "AU-05_repo_secret-scan.txt"}
# Lệnh IOS/Linux mang bí mật theo sau là một giá trị thật (không phải <PLACEHOLDER>, biến hay mô tả).
RULES = [
    re.compile(r"(?i)^\s*username \S+ (privilege \d+ )?(secret|password) (?!(\d+ )?<)(\d+ )?\S+"),
    re.compile(r"(?i)^\s*enable (secret|password) (?!(\d+ )?<)(\d+ )?\S+"),
    re.compile(r"(?i)^\s*crypto isakmp key (?!<)\S+ address"),
    re.compile(r"(?i)^\s*(ntp authentication-key \d+ md5|key-string|snmp-server community) (?!(\d+ )?<)\S+"),
    re.compile(r"(?i)^\s*(key|secret)\b\s*=?\s*(?!<|\$)\S{6,}\s*$"),
    re.compile(r"(?i)\b(TVI_SSH_PASS|TVI_SSH_ENABLE)=(?!\$|<|\s|\")\S+"),
]


def tracked_files(root: Path) -> set[Path]:
    """File Git đang theo dõi; không có git thì trả rỗng (khi đó backups/logs/raw bị bỏ qua như cũ)."""
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return set()
    return {(root / n).resolve() for n in out.decode("utf-8").split("\0") if n}


def scan(root: Path = ROOT) -> list[str]:
    """Trả về danh sách 'tệp:dòng: nội dung' có vẻ chứa bí mật thật."""
    hits = []
    tracked = tracked_files(root)
    for folder in SCAN:
        for path in (root / folder).rglob("*"):
            # backups/, logs/, raw/ là bản sao thật trên máy (gitignore): bỏ qua, TRỪ file đã commit
            # (backup mẫu đã che, automation.log) thì vẫn phải quét.
            parts = set(path.parts)
            if not path.is_file() or path.suffix not in SUFFIXES or path.name in SKIP:
                continue
            if {"raw", "logs", "backups"} & parts and path.resolve() not in tracked:
                continue
            for number, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                if line.lstrip().startswith(("!", "#")):
                    continue
                if any(rule.search(line) for rule in RULES):
                    hits.append(f"{path.relative_to(root)}:{number}: {line.strip()[:80]}")
    return hits


def main() -> int:
    """In các dòng nghi vấn và trả mã lỗi 1 nếu có."""
    hits = scan()
    for hit in hits:
        print("SECRET? " + hit)
    print(f"{len(hits)} suspicious line(s)")
    return int(bool(hits))


if __name__ == "__main__":
    raise SystemExit(main())
