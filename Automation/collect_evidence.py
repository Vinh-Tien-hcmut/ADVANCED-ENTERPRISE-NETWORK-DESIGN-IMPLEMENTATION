#!/usr/bin/env python3
"""Thu output lệnh show theo evidence_plan.yaml và lưu đúng tên tệp của EVIDENCE_CHECKLIST."""
from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import yaml
from netmiko.exceptions import NetmikoAuthenticationException, NetmikoTimeoutException, ReadTimeout

from auto_provision import (BASE_DIR, DEFAULT_INVENTORY, LOG_FILE, LOGGER, checked_output, connect, get_credentials,
                            load_inventory, read_mapping, safe_disconnect, select_devices, setup_logging)

PLAN_PATH = BASE_DIR / "evidence_plan.yaml"
EVIDENCE_DIR = BASE_DIR.parent / "Evidence"
FOLDERS = {"L2", "FHRP_DHCP", "OSPF", "BGP_WAN", "Security", "QoS", "Failover"}
# Chỉ cho phép lệnh show/ping/traceroute: script thu bằng chứng không bao giờ cấu hình thiết bị.
SAFE_COMMAND = re.compile(r"^(show|ping|traceroute) [A-Za-z0-9 ./:|_-]+$")
# Che giá trị bí mật nếu output lỡ chứa (vd. key RADIUS/NTP, community, secret).
SECRET_LINE = re.compile(r"(?i)\b(secret|password|key-string|community|pre-shared-key|authentication-key md5|isakmp key)\b(\s+\d)?\s+\S+")


@dataclass
class EvidenceItem:
    id: str
    folder: str
    host: str
    command: str
    needs: str = ""

    @property
    def filename(self) -> str:
        """Tạo tên tệp chuẩn <ID>_<HOST>_<lệnh-rút-gọn>.txt."""
        return f"{self.id}_{self.host}_{slug(self.command)}.txt"


def slug(command: str) -> str:
    """Rút gọn lệnh thành phần tên tệp an toàn, bỏ phần lọc sau dấu |."""
    base = command.split("|", 1)[0].strip().lower()
    return re.sub(r"[^a-z0-9]+", "-", base).strip("-")[:60]


def load_plan(path: Path = PLAN_PATH) -> list[EvidenceItem]:
    """Đọc và kiểm tra kế hoạch thu bằng chứng, tách mỗi (test, host) thành một mục."""
    rows = read_mapping(path).get("tests")
    if not isinstance(rows, list) or not rows:
        raise ValueError("tests must be a nonempty list")
    items = []
    for row in rows:
        if not isinstance(row, dict) or set(row) - {"id", "folder", "hosts", "command", "needs"}:
            raise ValueError("invalid evidence entry keys")
        if not re.fullmatch(r"[A-Z][A-Z0-9]-\d{2}", str(row.get("id", ""))) or row.get("folder") not in FOLDERS:
            raise ValueError(f"invalid id/folder in {row}")
        if not SAFE_COMMAND.match(str(row.get("command", ""))):
            raise ValueError(f"only show/ping/traceroute commands are allowed: {row.get('command')}")
        hosts = row.get("hosts")
        if not isinstance(hosts, list) or not hosts:
            raise ValueError("hosts must be a nonempty list")
        items += [EvidenceItem(row["id"], row["folder"], h, row["command"], str(row.get("needs", ""))) for h in hosts]
    return items


def redact(text: str) -> str:
    """Thay giá trị sau các từ khóa bí mật bằng <REDACTED>, giữ nguyên phần còn lại."""
    return SECRET_LINE.sub(lambda m: m.group(0).rsplit(None, 1)[0] + " <REDACTED>", text)


def write_item(item: EvidenceItem, output: str, out_dir: Path, overwrite: bool) -> Path | None:
    """Ghi output kèm đầu mục giờ UTC; không ghi đè tệp đã có trừ khi được yêu cầu."""
    path = out_dir / item.folder / item.filename
    if path.exists() and not overwrite:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    header = f"! {item.id} | {item.host} | {stamp} | collected by Automation/collect_evidence.py\n{item.host}#{item.command}\n"
    path.write_text(header + redact(output).rstrip() + "\n", encoding="utf-8", newline="\n")
    return path


def collect_host(host, items: list[EvidenceItem], creds, out_dir: Path, overwrite: bool, timeout: int) -> dict[str, list[str]]:
    """Mở một phiên SSH cho mỗi thiết bị và chạy lần lượt mọi lệnh của thiết bị đó."""
    report = {"written": [], "skipped": [], "failed": []}
    conn = None
    try:
        conn = connect(host, creds, timeout)
        for item in items:
            try:
                path = write_item(item, checked_output(conn.send_command(item.command)), out_dir, overwrite)
                (report["written"] if path else report["skipped"]).append(item.filename)
            except (RuntimeError, ReadTimeout) as exc:
                note = f" (needs {item.needs})" if item.needs else ""
                report["failed"].append(f"{item.filename}: {type(exc).__name__}{note}")
    except NetmikoAuthenticationException:
        report["failed"] += [f"{i.filename}: SSH authentication failed" for i in items]
    except (NetmikoTimeoutException, ReadTimeout):
        report["failed"] += [f"{i.filename}: SSH timeout" for i in items]
    finally:
        safe_disconnect(conn)
    return report


def main() -> int:
    """Chọn mục theo test ID/thiết bị, thu từng thiết bị và in tổng kết."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=PLAN_PATH)
    parser.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    parser.add_argument("--ids", default="", help="comma-separated test IDs, e.g. OS-01,BG-01")
    parser.add_argument("--limit", default="", help="comma-separated hostnames")
    parser.add_argument("--out", type=Path, default=EVIDENCE_DIR)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--list", action="store_true", help="print the selected items and exit")
    parser.add_argument("--timeout", type=int, default=20)
    args = parser.parse_args()
    try:
        setup_logging(LOG_FILE)
        items = load_plan(args.plan)
        ids = {s.strip() for s in args.ids.split(",") if s.strip()}
        limit = [s.strip() for s in args.limit.split(",") if s.strip()]
        items = [i for i in items if (not ids or i.id in ids) and (not limit or i.host in limit)]
        if not items:
            raise ValueError("no evidence item matches --ids/--limit")
        devices = {d.hostname: d for d in select_devices(load_inventory(args.inventory), sorted({i.host for i in items}), [])}
        if args.list:
            for i in items:
                print(f"{i.folder}/{i.filename}  <- {i.command}" + (f"  [needs {i.needs}]" if i.needs else ""))
            return 0
        creds = get_credentials()
    except (OSError, ValueError, TypeError, yaml.YAMLError, EOFError) as exc:
        LOGGER.error("INPUT %s", exc)
        return 2
    total = {"written": [], "skipped": [], "failed": []}
    for hostname, device in devices.items():
        report = collect_host(device, [i for i in items if i.host == hostname], creds, args.out, args.overwrite, args.timeout)
        for key in total:
            total[key] += report[key]
        LOGGER.info("%s evidence written=%d skipped=%d failed=%d", hostname, *(len(report[k]) for k in ("written", "skipped", "failed")))
    print(f"written {len(total['written'])}, skipped (exists, use --overwrite) {len(total['skipped'])}, failed {len(total['failed'])}")
    for line in total["failed"]:
        print("  FAILED " + line)
    return int(bool(total["failed"]))


if __name__ == "__main__":
    raise SystemExit(main())
