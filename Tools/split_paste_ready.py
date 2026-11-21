#!/usr/bin/env python3
"""Tách Paste_Ready/<switch>_2_security.txt thành các phần nhỏ dán an toàn qua console.

Mỗi phần: bắt đầu bằng 'configure terminal', kết thúc bằng 'end' (phần cuối thêm
'write memory'), chỉ cắt ở ranh giới lệnh cấp cao nhất (không cắt giữa ACL/interface).
Trước mỗi ACL có 'no ... access-list' để dán lại nhiều lần không làm sai thứ tự luật.
Bỏ dòng chú thích '!' (có tiếng Việt, dễ lỗi ký tự trên console).

Chạy từ gốc repo:  python Tools/split_paste_ready.py [--max 50]
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PASTE = ROOT / "Paste_Ready"
OUT = PASTE / "chunks"


def blocks(lines: list[str]) -> list[list[str]]:
    """Gom dòng thành khối: một lệnh cấp cao nhất cùng các dòng thụt lề và 'exit' đi kèm."""
    out: list[list[str]] = []
    for line in lines:
        if not line.strip() or line.lstrip().startswith("!"):
            continue
        if line.startswith(" ") or line == "exit":
            if out:
                out[-1].append(line)
                continue
        out.append([line])
    return out


def with_reset(block: list[str]) -> list[str]:
    """Thêm 'no ... access-list' trước định nghĩa ACL để dán lại không bị nhân đôi luật."""
    head = block[0]
    if m := re.match(r"(ip access-list (?:extended|standard)|ipv6 access-list) (\S+)$", head):
        return [f"no {m[1]} {m[2]}"] + block
    return block


def fit(block: list[str], limit: int) -> list[list[str]]:
    """Khối dài hơn giới hạn: chia thân, phần sau lặp lại dòng mở khối để nối tiếp đúng thứ tự."""
    if len(block) <= limit:
        return [block]
    reset = block[0].startswith("no ")
    head = block[1] if reset else block[0]
    body = block[2:] if reset else block[1:]
    out, first = [], [block[0], head] if reset else [head]
    step = limit - len(first)
    out.append(first + body[:step])
    for i in range(step, len(body), limit - 1):
        out.append([head] + body[i:i + limit - 1])
    return out


def split(path: Path, limit: int) -> list[Path]:
    name = path.stem  # <switch>_2_security
    chunks: list[list[str]] = [[]]
    pieces = [p for b in map(with_reset, blocks(path.read_text(encoding="utf-8").splitlines())) for p in fit(b, limit)]
    for block in pieces:
        if chunks[-1] and len(chunks[-1]) + len(block) > limit:
            chunks.append([])
        chunks[-1].extend(block)
    files = []
    for i, body in enumerate(chunks, 1):
        tail = ["end", "write memory"] if i == len(chunks) else ["end"]
        target = OUT / f"{name}_p{i:02d}of{len(chunks):02d}.txt"
        # Phần trước đã 'end' nên chỉ cần vào config; thêm 'end' ở đầu sẽ bị IOS hiểu là tên máy.
        target.write_text("\n".join(["configure terminal", *body, *tail]) + "\n", encoding="ascii", newline="\n")
        files.append(target)
    return files


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--max", type=int, default=50, help="số dòng tối đa mỗi phần (không tính dòng đầu/cuối)")
    args = ap.parse_args()
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.txt"):
        old.unlink()
    for path in sorted(PASTE.glob("*-SW0*_2_security.txt")):
        files = split(path, args.max)
        print(f"{path.name}: {len(files)} phần")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
