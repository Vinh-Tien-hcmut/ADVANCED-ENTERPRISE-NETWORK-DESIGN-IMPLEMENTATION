#!/usr/bin/env python3
"""Nạp cấu hình Paste_Ready qua SSH theo từng khối và kiểm tra các dòng hay bị rớt khi dán console."""
from __future__ import annotations

import argparse
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from netmiko.exceptions import NetmikoAuthenticationException, NetmikoTimeoutException, ReadTimeout

from auto_provision import (BACKUP_DIR, BASE_DIR, CLI_ERROR, DEFAULT_INVENTORY, LOG_DIR, LOG_FILE, LOGGER, Device,
                            Status, capture_state, checked_output, connect, ensure_directories, get_credentials,
                            load_inventory, safe_disconnect, select_devices, setup_logging)

PASTE_DIR = BASE_DIR.parent / "Paste_Ready"
# Dòng điều khiển phiên console: SSH tự vào/ra chế độ cấu hình nên bỏ qua.
SESSION_LINES = re.compile(r"(?i)^(enable|conf(igure)?( t(erminal)?)?|end|wr(ite)?( mem(ory)?)?|copy run\S* start\S*)$")
# Dòng chứa chỗ trống cần gõ tay (mật khẩu, PSK, khóa) không bao giờ được đẩy tự động.
PLACEHOLDER = re.compile(r"<[^<>\s][^<>]*>")
# Các dòng con dưới interface bị rớt nhiều nhất khi dán (FIX_NOTES #16) và có ảnh hưởng chức năng.
KEY_SUBLINES = re.compile(r"^(switchport (access vlan|trunk (allowed|native) vlan|mode)|channel-group|ip access-group|"
                          r"ipv6 traffic-filter|service-policy|ip helper-address|standby \d+ (ip|ipv6|priority)|"
                          r"ip address|ipv6 address|zone-member security|ip ospf (network|cost)|ip dhcp snooping trust|"
                          r"ip arp inspection trust|ipv6 nd raguard attach-policy|ipv6 dhcp guard attach-policy)\b")
# Dòng toàn cục quan trọng: snooping/DAI và định tuyến.
KEY_GLOBALS = re.compile(r"^(ip dhcp snooping( vlan)?|ip arp inspection vlan|ip routing|ipv6 unicast-routing|"
                         r"spanning-tree mode|spanning-tree vlan \S+ priority)\b")
VLAN_LIST = re.compile(r"^(switchport trunk allowed vlan|ip dhcp snooping vlan|ip arp inspection vlan) (\S+)$")


@dataclass
class DeployResult:
    hostname: str
    status: Status
    detail: str = ""
    pushed: int = 0
    manual: list[str] = field(default_factory=list)
    drift: list[str] = field(default_factory=list)


def parse_args() -> argparse.Namespace:
    """Đọc phạm vi thiết bị, tệp cấu hình và chế độ chỉ kiểm tra hoặc chạy thử."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    parser.add_argument("--limit", default="", help="comma-separated hostnames (required unless --all)")
    parser.add_argument("--all", action="store_true", help="every device in the inventory")
    parser.add_argument("--files", default="", help="explicit files (comma-separated); default: Paste_Ready/<host>*.txt")
    parser.add_argument("--layer", choices=("all", "base", "security"), default="all",
                        help="all = <host>.txt + _1_base_routing + _2_security; base = 2 tệp đầu; security = chỉ lớp TV3")
    parser.add_argument("--security-dir", type=Path, default=None,
                        help="lấy lớp security từ <dir>/<host>.cfg (bản sinh bằng render_security.py --out) thay cho Paste_Ready")
    parser.add_argument("--check-only", action="store_true", help="push nothing; only report missing key lines")
    parser.add_argument("--dry-run", action="store_true", help="print the lines that would be pushed")
    parser.add_argument("--no-save", action="store_true", help="do not write memory after a clean verification")
    parser.add_argument("--continue-on-error", action="store_true",
                        help="keep pushing when IOS rejects a line (e.g. IPv6 on old vIOS-L2); drift check reports it")
    parser.add_argument("--chunk", type=int, default=40, help="config lines per SSH batch")
    parser.add_argument("--timeout", type=int, default=20)
    args = parser.parse_args()
    if not args.all and not args.limit:
        parser.error("choose devices with --limit or --all")
    if not 5 <= args.chunk <= 200 or args.timeout < 1:
        parser.error("chunk must be 5..200 and timeout positive")
    return args


def default_files(hostname: str, paste_dir: Path = PASTE_DIR, layer: str = "all",
                  security_dir: Path | None = None) -> list[Path]:
    """Tìm tệp của thiết bị theo thứ tự nền, base routing rồi security; lọc theo lớp cần nạp."""
    base = [paste_dir / f"{hostname}.txt", paste_dir / f"{hostname}_1_base_routing.txt"]
    security = [security_dir / f"{hostname}.cfg" if security_dir else paste_dir / f"{hostname}_2_security.txt"]
    order = {"all": base + security, "base": base, "security": security}[layer]
    return [path for path in order if path.exists()]


def load_lines(paths: list[Path]) -> tuple[list[str], list[str]]:
    """Đọc cấu hình, bỏ chú thích và lệnh phiên, tách dòng cần gõ tay ra riêng."""
    lines, manual = [], []
    for path in paths:
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.rstrip()
            stripped = line.strip()
            if stripped.startswith("!") and "NHAP TAY" in stripped.upper():
                manual.append(stripped.lstrip("! "))  # nhắc việc gõ tay (user/RSA/PSK/khóa), không đẩy
                continue
            if not stripped or stripped.startswith("!") or SESSION_LINES.match(stripped):
                continue
            if PLACEHOLDER.search(stripped):
                manual.append(stripped)
                continue
            lines.append(line)
    return lines, manual


def chunks(lines: list[str], size: int) -> list[list[str]]:
    """Chia cấu hình thành khối, chỉ cắt ở dòng toàn cục và không bao giờ mở khối bằng exit/end."""
    # Khối mở bằng `exit` làm netmiko rời chế độ cấu hình, `exit` kế tiếp đăng xuất phiên SSH
    # (lab 26/11: EDGE-RTR01/02 báo "Socket is closed" ở khối 2).
    result, current = [], []
    for line in lines:
        starts_block = not line[:1].isspace() and line.strip() not in ("exit", "end")
        if current and len(current) >= size and starts_block:
            result.append(current)
            current = []
        current.append(line)
    if current:
        result.append(current)
    return result


def expand_vlans(text: str) -> set[int]:
    """Đổi danh sách VLAN dạng 10,20,41-45 thành tập số để so sánh không phụ thuộc cách viết."""
    result = set()
    for part in text.split(","):
        if "-" in part:
            low, high = part.split("-", 1)
            result.update(range(int(low), int(high) + 1))
        elif part.isdigit():
            result.add(int(part))
    return result


def normalize(line: str) -> str:
    """Chuẩn hóa khoảng trắng, chữ hoa IPv6, tên cổng viết tắt và danh sách VLAN của một dòng."""
    line = " ".join(line.split()).lower()
    line = re.sub(r"^interface gi(?=\d)", "interface gigabitethernet", line)
    line = re.sub(r"^interface po(?=\d)", "interface port-channel", line)
    match = VLAN_LIST.match(line)
    if match:
        return f"{match[1]} {','.join(str(v) for v in sorted(expand_vlans(match[2])))}"
    return line


def expand_interfaces(parent: str) -> list[str]:
    """Đổi 'interface range gigabitethernet1/0 - 3' thành từng interface riêng như running-config."""
    match = re.fullmatch(r"interface range (\D+)(\d+)/(\d+) - (\d+)", parent)
    if not match:
        return [parent]
    name, slot, low, high = match[1], match[2], int(match[3]), int(match[4])
    return [f"interface {name}{slot}/{port}" for port in range(low, high + 1)]


def sections(config: str) -> dict[str, set[str]]:
    """Gom dòng con theo dòng cha toàn cục; dòng toàn cục nằm trong khóa rỗng."""
    result: dict[str, set[str]] = {"": set()}
    parent = ""
    for raw in config.splitlines():
        if not raw.strip() or raw.strip().startswith("!"):
            continue
        if raw[:1].isspace() and parent:
            result.setdefault(parent, set()).add(normalize(raw))
        else:
            parent = normalize(raw)
            result[""].add(parent)
            result.setdefault(parent, set())
    for children in result.values():
        # IOS tách danh sách allowed VLAN dài thành nhiều dòng 'add'; gộp lại trước khi so sánh.
        adds = {c for c in children if c.startswith("switchport trunk allowed vlan add ")}
        base = next((c for c in children if c.startswith("switchport trunk allowed vlan ") and c not in adds), None)
        if adds and base:
            vlans = expand_vlans(base.rsplit(" ", 1)[1])
            for line in adds:
                vlans |= expand_vlans(line.rsplit(" ", 1)[1])
            children -= adds | {base}
            children.add(f"switchport trunk allowed vlan {','.join(str(v) for v in sorted(vlans))}")
    return result


def key_expectations(lines: list[str]) -> list[tuple[str, str]]:
    """Lấy các cặp (cha, dòng) quan trọng cần có trong running-config sau khi nạp."""
    expected, parents = [], [""]
    for raw in lines:
        if raw[:1].isspace():
            child = normalize(raw)
            if parents[0].startswith("interface ") and KEY_SUBLINES.match(child):
                expected += [(parent, child) for parent in parents]
        else:
            parents = expand_interfaces(normalize(raw))
            if KEY_GLOBALS.match(parents[0]):
                expected.append(("", parents[0]))
    return list(dict.fromkeys(expected))


def find_drift(running: str, expected: list[tuple[str, str]]) -> list[str]:
    """Trả về các dòng quan trọng không xuất hiện trong running-config (dòng bị rớt hoặc bị từ chối)."""
    current = sections(running)
    missing = []
    for parent, child in expected:
        if parent == "" and child.startswith(("ip dhcp snooping vlan", "ip arp inspection vlan")):
            present = vlan_global_present(current[""], child)
        elif parent == "":
            present = child in current[""]
        else:
            present = child in current.get(parent, set())
        if not present:
            missing.append(f"{parent} -> {child}" if parent else child)
    return missing


def vlan_global_present(globals_: set[str], wanted: str) -> bool:
    """Kiểm tra mọi VLAN mong muốn có trong dòng snooping/DAI dù IOS gộp hay tách dòng."""
    prefix = wanted.rsplit(" ", 1)[0]
    have = set()
    for line in globals_:
        if line.startswith(prefix + " "):
            have |= expand_vlans(line.rsplit(" ", 1)[1])
    return expand_vlans(wanted.rsplit(" ", 1)[1]) <= have


def cli_errors(output: str) -> list[str]:
    """Ghép mỗi thông báo '% ...' của IOS với dòng lệnh gần nhất phía trên (dòng có dấu nhắc (config...)#)."""
    found, last_cmd = [], ""
    for line in output.splitlines():
        if re.search(r"\(config[^)]*\)#", line):
            last_cmd = line.split("#", 1)[1].strip()
        elif re.search(CLI_ERROR, line):
            found.append(f"{last_cmd or '?'} -> {line.strip()}")
    return found


def deploy_device(device: Device, creds, paths: list[Path], check_only: bool, dry_run: bool, save: bool,
                  chunk_size: int, timeout: int, continue_on_error: bool = False) -> DeployResult:
    """Sao lưu, đẩy cấu hình theo khối, đọc lại và chỉ lưu khi không còn dòng quan trọng bị thiếu."""
    lines, manual = load_lines(paths)
    result = DeployResult(device.hostname, Status.FAILED_OTHER, manual=manual)
    if not lines:
        result.detail = "no configuration lines found"
        return result
    expected = key_expectations(lines)
    if dry_run:
        for line in lines:
            LOGGER.info("%s PLAN %s", device.hostname, line)
        result.status, result.detail = Status.DRY_RUN, f"{len(lines)} lines planned, {len(manual)} manual"
        return result
    conn, stage = None, "connect"
    try:
        conn = connect(device, creds, timeout)
        stage = "before capture"
        capture_state(conn, device, "before-deploy")
        if not check_only:
            stage = "configuration"
            rejected = 0
            for block in chunks(lines, chunk_size):
                # Không truyền error_pattern cho netmiko: nó dừng ngay và chỉ báo ConfigInvalidException,
                # mất dấu dòng nào bị IOS từ chối. Tự đọc đầu ra để ghi đúng lệnh lỗi vào log.
                errors = cli_errors(conn.send_config_set(block, cmd_verify=False, read_timeout=timeout * 3))
                for item in errors:
                    LOGGER.error("%s REJECTED %s", device.hostname, item)
                if errors and not continue_on_error:
                    result.pushed += len(block)
                    raise RuntimeError(f"IOS rejected {len(errors)} line(s): {errors[0]}")
                rejected += len(errors)
                result.pushed += len(block)
            if rejected:
                LOGGER.warning("%s IOS rejected %d lines; see drift list", device.hostname, rejected)
        stage = "verification"
        result.drift = find_drift(checked_output(conn.send_command("show running-config")), expected)
        if result.drift:
            for item in result.drift:
                LOGGER.warning("%s DRIFT %s", device.hostname, item)
            result.detail = f"{len(result.drift)} key lines missing; not saved"
        elif check_only:
            result.status, result.detail = Status.OK, f"all {len(expected)} key lines present"
        else:
            if save:
                stage = "startup save"
                checked_output(conn.save_config())
            result.status = Status.OK
            result.detail = f"{result.pushed} lines pushed, {len(expected)} key lines verified" + ("" if save else ", not saved")
        if not check_only:
            capture_state(conn, device, "after-deploy")
    except NetmikoAuthenticationException:
        result.status, result.detail = Status.FAILED_AUTH, "SSH authentication failed"
    except (NetmikoTimeoutException, ReadTimeout):
        result.status, result.detail = Status.FAILED_TIMEOUT, f"{stage}: SSH timeout (a pushed line may have cut the management path)"
    except Exception as exc:
        result.status, result.detail = Status.FAILED_OTHER, f"{stage}: {type(exc).__name__}: {exc}; changes may be partial"
    finally:
        safe_disconnect(conn)
    for line in manual:
        LOGGER.info("%s MANUAL %s", device.hostname, line)
    log = LOGGER.info if result.status in (Status.OK, Status.DRY_RUN) else LOGGER.error
    log("%s %s %s", device.hostname, result.status.value, result.detail)
    return result


def main() -> int:
    """Chọn thiết bị và tệp, chạy tuần tự từng thiết bị và in bảng tổng kết."""
    args = parse_args()
    try:
        ensure_directories(BACKUP_DIR, LOG_DIR)
        setup_logging(LOG_FILE)
        devices = load_inventory(args.inventory)
        if not args.all:
            devices = select_devices(devices, [s.strip() for s in args.limit.split(",") if s.strip()], [])
        explicit = [Path(p.strip()) for p in args.files.split(",") if p.strip()]
        if explicit and len(devices) != 1:
            raise ValueError("--files needs exactly one device")
        if any(not p.is_file() for p in explicit):
            raise ValueError("file not found")
        if args.security_dir and not args.security_dir.is_dir():
            raise ValueError(f"security dir not found: {args.security_dir}")
        creds = None if args.dry_run else get_credentials()
    except (OSError, ValueError, TypeError, yaml.YAMLError, EOFError) as exc:
        LOGGER.error("INPUT %s", exc)
        return 2
    results = []
    for device in devices:
        paths = explicit or default_files(device.hostname, layer=args.layer, security_dir=args.security_dir)
        if not paths:
            # ISP/PC không có lớp security: bỏ qua thay vì báo lỗi khi chỉ nạp lớp TV3.
            status = Status.SKIPPED if args.layer == "security" else Status.FAILED_OTHER
            results.append(DeployResult(device.hostname, status, f"no {args.layer} file"))
            continue
        results.append(deploy_device(device, creds, paths, args.check_only, args.dry_run, not args.no_save, args.chunk, args.timeout,
                                      args.continue_on_error))
    print(f"{'HOSTNAME':20} {'STATUS':16} {'MANUAL':>6} DETAIL")
    for r in results:
        print(f"{r.hostname:20} {r.status.value:16} {len(r.manual):>6} {r.detail}")
    return int(any(r.status.value.startswith("FAILED") for r in results))


if __name__ == "__main__":
    raise SystemExit(main())
