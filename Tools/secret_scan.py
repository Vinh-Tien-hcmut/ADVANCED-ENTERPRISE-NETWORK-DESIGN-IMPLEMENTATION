#!/usr/bin/env python3
"""Quét repo tìm mật khẩu/khóa thật trong cấu hình; chỉ chấp nhận chỗ trống dạng <...> hoặc dòng chú thích."""
from __future__ import annotations

import re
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


def scan(root: Path = ROOT) -> list[str]:
    """Trả về danh sách 'tệp:dòng: nội dung' có vẻ chứa bí mật thật."""
    hits = []
    for folder in SCAN:
        for path in (root / folder).rglob("*"):
            # backups/ và logs/ của Automation nằm trong .gitignore (bản sao thật trên máy, không lên repo);
            # riêng backups/samples/ được commit nên vẫn quét.
            parts = set(path.parts)
            if not path.is_file() or path.suffix not in SUFFIXES or path.name in SKIP                     or {"raw", "logs"} & parts or ("backups" in parts and "samples" not in parts):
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
