#!/usr/bin/env python3
"""Cấu hình nền và VLAN cho TVI qua SSH có xác minh và hỗ trợ chạy lặp."""
from __future__ import annotations

import argparse
import getpass
import ipaddress
import logging
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

import yaml
from netmiko import ConnectHandler
from netmiko.exceptions import NetmikoAuthenticationException, NetmikoTimeoutException, ReadTimeout

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_INVENTORY = BASE_DIR / "inventory.yaml"
DEFAULT_PAYLOAD = BASE_DIR / "payload.yaml"
BACKUP_DIR, LOG_DIR = BASE_DIR / "backups", BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "automation.log"
ENV_USER, ENV_PASS, ENV_ENABLE = "TVI_SSH_USER", "TVI_SSH_PASS", "TVI_SSH_ENABLE"
STATE_COMMANDS = ("show running-config", "show ip interface brief")
CLI_ERROR = r"(?im)^\s*%\s*(?:Invalid|Incomplete|Ambiguous|Error|Failed|Failure|Access denied|Authorization failed|Unrecognized|Unknown command|Command rejected)"
LOGGER = logging.getLogger("tvi")
# netmiko gói lỗi khóa máy chủ SSH (known_hosts) thành NetmikoTimeoutException; nhận diện qua thông điệp paramiko.
HOST_KEY_ERROR = re.compile(r"not found in known_hosts|Host key for server .* does not match")


class Status(str, Enum):
    OK = "OK"
    SKIPPED = "SKIPPED"
    DRY_RUN = "DRY_RUN"
    FAILED_AUTH = "FAILED_AUTH"
    FAILED_TIMEOUT = "FAILED_TIMEOUT"
    FAILED_OTHER = "FAILED_OTHER"


@dataclass
class Device:
    hostname: str
    ip: str
    device_type: str = "cisco_ios"
    port: int = 22
    site: str = ""
    role: str = ""


@dataclass
class Vlan:
    id: int
    name: str


@dataclass
class Payload:
    domain_name: str = ""
    ntp_servers: list[str] = field(default_factory=list)
    syslog_host: str = ""
    syslog_level: str = "informational"
    banner_motd: str = ""
    aaa_new_model: bool = True
    vlans: list[Vlan] = field(default_factory=list)
    vlans_extended: list[Vlan] = field(default_factory=list)
    roles_with_vlans: list[str] = field(default_factory=list)


@dataclass
class Credentials:
    username: str
    password: str = field(repr=False)
    enable_secret: str | None = field(default=None, repr=False)


@dataclass
class ChangePlan:
    missing_baseline_lines: list[str] = field(default_factory=list)
    missing_vlan_lines: list[str] = field(default_factory=list)

    def is_empty(self) -> bool:
        """Kiểm tra thiết bị hiện tại đã đáp ứng trạng thái mong muốn hay chưa."""
        return not (self.missing_baseline_lines or self.missing_vlan_lines)


@dataclass
class DeviceResult:
    hostname: str
    status: Status
    detail: str = ""
    backups: list[Path] = field(default_factory=list)


def parse_args() -> argparse.Namespace:
    """Phân tích tùy chọn phạm vi thiết bị, sao lưu, chạy thử và kết nối."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    parser.add_argument("--payload", type=Path, default=DEFAULT_PAYLOAD)
    parser.add_argument("--mode", choices=("backup", "provision", "all"), default="all")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", default="")
    parser.add_argument("--role", default="")
    parser.add_argument("--include-extended-vlans", action="store_true")
    parser.add_argument("--collect-evidence", action="store_true")
    parser.add_argument("--timeout", type=int, default=10)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--log-level", choices=("DEBUG", "INFO", "WARNING", "ERROR"), default="INFO")
    args = parser.parse_args()
    if args.timeout < 1 or not 1 <= args.workers <= 32:
        parser.error("timeout must be positive and workers must be 1..32")
    return args


def ensure_directories(*dirs: Path) -> None:
    """Tạo thư mục đầu ra riêng tư và giữ nguyên quyền của thư mục đã có."""
    for directory in dirs:
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)


def setup_logging(log_file: Path, level: str = "INFO") -> logging.Logger:
    """Ghi sự kiện ra tệp và màn hình, không ghi nội dung gỡ lỗi SSH."""
    ensure_directories(log_file.parent)
    for handler in LOGGER.handlers[:]:
        handler.close()
        LOGGER.removeHandler(handler)
    LOGGER.setLevel(level)
    LOGGER.propagate = False
    for handler in (logging.FileHandler(log_file, encoding="utf-8"), logging.StreamHandler()):
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        LOGGER.addHandler(handler)
    return LOGGER


def read_mapping(path: Path) -> dict:
    """Đọc ánh xạ YAML và từ chối tài liệu rỗng hoặc sai kiểu."""
    with path.open(encoding="utf-8") as stream:
        value = yaml.safe_load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"{path.name}: expected a YAML mapping")
    return value


def load_inventory(path: Path) -> list[Device]:
    """Đọc danh sách thiết bị bên ngoài và kiểm tra trước khi kết nối."""
    rows = read_mapping(path).get("devices")
    if not isinstance(rows, list) or not rows:
        raise ValueError("devices must be a nonempty list")
    devices = []
    for row in rows:
        if not isinstance(row, dict) or set(row) - set(Device.__dataclass_fields__):
            raise ValueError("invalid inventory keys; keep credentials in environment variables")
        try:
            devices.append(Device(**row))
        except TypeError as exc:
            raise ValueError("device requires hostname and ip") from exc
    validate_inventory(devices)
    return devices


def validate_inventory(devices: list[Device]) -> None:
    """Từ chối tên không an toàn, đích trùng, IP sai và trình điều khiển không hỗ trợ."""
    names, endpoints = set(), set()
    for device in devices:
        if not isinstance(device.hostname, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,62}", device.hostname):
            raise ValueError("hostname must be a safe device name")
        if not isinstance(device.ip, str):
            raise ValueError("management IP must be a numeric address string")
        address = str(ipaddress.ip_address(device.ip))
        if type(device.port) is not int or not 1 <= device.port <= 65535:
            raise ValueError("invalid SSH port")
        if device.device_type != "cisco_ios":
            raise ValueError("only cisco_ios is supported")
        if not isinstance(device.site, str) or not isinstance(device.role, str):
            raise ValueError("site and role must be strings")
        endpoint = (address, device.port)
        if device.hostname.casefold() in names or endpoint in endpoints:
            raise ValueError("duplicate hostname or SSH endpoint")
        names.add(device.hostname.casefold())
        endpoints.add(endpoint)


def cli_text(value: object, label: str, pattern: str) -> str:
    """Kiểm tra giá trị CLI theo mẫu cho phép để ngăn chèn lệnh."""
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError(f"invalid {label}")
    return value


def parse_vlans(rows: object) -> list[Vlan]:
    """Kiểm tra mã và tên VLAN, loại trừ các VLAN dành riêng."""
    if not isinstance(rows, list):
        raise ValueError("VLANs must be a list")
    result = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"id", "name"}:
            raise ValueError("VLAN entry requires id and name only")
        vid = row["id"]
        if type(vid) is not int or not 1 <= vid <= 4094 or 1002 <= vid <= 1005:
            raise ValueError("invalid VLAN id")
        result.append(Vlan(vid, cli_text(row["name"], "VLAN name", r"[A-Za-z0-9_-]{1,32}")))
    return result


def load_payload(path: Path) -> Payload:
    """Kiểm tra cấu hình nền, VLAN và vai trò trước khi thay đổi qua SSH."""
    data = read_mapping(path)
    baseline = data.get("baseline", {})
    if not isinstance(baseline, dict):
        raise ValueError("baseline must be a mapping")
    if set(data) - {'baseline', 'vlans', 'vlans_extended', 'roles_with_vlans'} or set(baseline) - {'domain_name', 'ntp_servers', 'syslog', 'banner_motd', 'aaa'}:
        raise ValueError("unknown payload keys")
    aaa, syslog = baseline.get("aaa", {}), baseline.get("syslog", {})
    if not isinstance(aaa, dict) or not isinstance(syslog, dict):
        raise ValueError("aaa and syslog must be mappings")
    if set(aaa) - {'new_model', 'login_method'} or set(syslog) - {'host', 'level'}:
        raise ValueError("unknown AAA or syslog keys")
    if type(aaa.get("new_model", True)) is not bool or aaa.get("login_method", "local") != "local":
        raise ValueError("AAA supports only boolean new_model and local login")
    ntp = baseline.get("ntp_servers", [])
    if not isinstance(ntp, list):
        raise ValueError("ntp_servers must be a list")
    for address in ntp + [syslog.get("host", "")]:
        if not isinstance(address, str):
            raise ValueError("service addresses must be IPv4 strings")
        if address:
            ipaddress.IPv4Address(address)
    level = str(syslog.get("level", "informational"))
    if level not in ("emergencies", "alerts", "critical", "errors", "warnings", "notifications", "informational", "debugging"):
        raise ValueError("invalid syslog level")
    banner = baseline.get("banner_motd", "")
    if not isinstance(banner, str) or any(ord(c) < 32 or ord(c) > 126 or c == "^" for c in banner):
        raise ValueError("banner must be printable ASCII without caret")
    roles = data.get("roles_with_vlans", [])
    if not isinstance(roles, list) or any(not isinstance(role, str) for role in roles):
        raise ValueError("roles_with_vlans must be a string list")
    standard, extended = parse_vlans(data.get("vlans", [])), parse_vlans(data.get("vlans_extended", []))
    ids = [v.id for v in standard + extended]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate VLAN ids across payload lists")
    domain = baseline.get("domain_name", "")
    if domain:
        cli_text(domain, "domain name", r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}")
    return Payload(domain, ntp, syslog.get("host", ""), level, banner, aaa.get("new_model", True), standard, extended, roles)


def select_devices(devices: list[Device], limit: list[str], roles: list[str]) -> list[Device]:
    """Lọc chính xác theo tên và vai trò, từ chối phạm vi rỗng hoặc không tồn tại."""
    if set(limit) - {d.hostname for d in devices} or set(roles) - {d.role for d in devices}:
        raise ValueError("unknown hostname or role filter")
    selected = [d for d in devices if (not limit or d.hostname in limit) and (not roles or d.role in roles)]
    if not selected:
        raise ValueError("no device matches the requested scope")
    return selected


def get_credentials() -> Credentials:
    """Đọc thông tin đăng nhập từ biến môi trường hoặc lời nhắc ẩn."""
    username = os.getenv(ENV_USER) or input("SSH username: ").strip()
    password = os.getenv(ENV_PASS) or getpass.getpass("SSH password: ")
    if not username or not password:
        raise ValueError("SSH username and password are required")
    return Credentials(username, password, os.getenv(ENV_ENABLE) or None)


def connect(device: Device, creds: Credentials, timeout: int = 10):
    """Mở SSH xác minh bằng known_hosts và vào chế độ đặc quyền khi cần."""
    conn = ConnectHandler(device_type=device.device_type, host=device.ip, port=device.port,
                          username=creds.username, password=creds.password, secret=creds.enable_secret or "",
                          conn_timeout=timeout, auth_timeout=timeout, banner_timeout=timeout,
                          timeout=timeout, ssh_strict=True, system_host_keys=True,
                          allow_agent=False, use_keys=False,
                          # show running-config có ACL dài trên vIOS tải nặng vượt mặc định 10 s của netmiko.
                          read_timeout_override=max(timeout, 30))
    try:
        if not conn.check_enable_mode():
            conn.enable()
        return conn
    except Exception:
        safe_disconnect(conn)
        raise


def safe_disconnect(conn) -> None:
    """Đóng SSH mà không để lỗi dọn dẹp che mất kết quả thiết bị."""
    if conn is not None:
        try:
            conn.disconnect()
        except Exception:
            LOGGER.warning("SSH cleanup failed; connection may already be closed")


def checked_output(output: str) -> str:
    """Từ chối thông báo lỗi IOS thay vì coi đó là trạng thái hợp lệ."""
    if re.search(CLI_ERROR, output):
        raise RuntimeError("IOS rejected a command; inspect through the console")
    return output


def collect_outputs(conn, commands: tuple[str, ...] = STATE_COMMANDS) -> dict[str, str]:
    """Thu thập và kiểm tra đầu ra của từng lệnh show được yêu cầu."""
    return {command: checked_output(conn.send_command(command)) for command in commands}


_ISSUED_BACKUPS: set[Path] = set()
_BACKUP_LOCK = threading.Lock()  # --workers > 1: kiểm tra-rồi-thêm tên tệp phải nguyên tử.


def build_backup_path(hostname: str, backup_dir: Path = BACKUP_DIR) -> Path:
    """Tạo tên <hostname>_<YYYYMMDD_HHMMSS>_backup.cfg theo đề; trùng trong cùng giây thì thêm _2, _3."""
    cli_text(hostname, "hostname", r"[A-Za-z0-9][A-Za-z0-9_-]{0,62}")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    path, n = backup_dir / f"{hostname}_{stamp}_backup.cfg", 1
    with _BACKUP_LOCK:
        while path in _ISSUED_BACKUPS or path.exists():
            n += 1
            path = backup_dir / f"{hostname}_{stamp}_{n}_backup.cfg"
        _ISSUED_BACKUPS.add(path)
    return path


def save_backup(path: Path, hostname: str, stage: str, outputs: dict[str, str]) -> None:
    """Tạo riêng tệp sao lưu cục bộ và không ghi nội dung vào nhật ký."""
    ensure_directories(path.parent)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(f"! Host: {hostname}; stage: {stage}; time: {datetime.now(timezone.utc).isoformat()}\n")
        for command, output in outputs.items():
            stream.write(f"\n! COMMAND: {command}\n{output}\n")


def capture_state(conn, device: Device, stage: str) -> Path:
    """Lưu cấu hình đang chạy và trạng thái cổng với nhãn trước hoặc sau."""
    path = build_backup_path(device.hostname)
    save_backup(path, device.hostname, stage, collect_outputs(conn))
    return path


def build_baseline_lines(device: Device, payload: Payload) -> list[str]:
    """Chuyển cấu hình nền đã kiểm tra thành lệnh cấu hình toàn cục IOS."""
    lines = [f"ip domain name {payload.domain_name}"] if payload.domain_name else []
    if payload.aaa_new_model:
        lines += ["aaa new-model", "aaa authentication login default local"]
    lines += [f"ntp server {host}" for host in payload.ntp_servers]
    if payload.syslog_host:
        lines += [f"logging host {payload.syslog_host}", f"logging trap {payload.syslog_level}"]
    if payload.banner_motd:
        lines.append(f"banner motd ^{payload.banner_motd}^")
    return lines


def build_vlan_lines(device: Device, payload: Payload, include_extended: bool = False) -> list[Vlan]:
    """Chọn VLAN chuẩn và mở rộng cho các vai trò chuyển mạch được hỗ trợ."""
    return payload.vlans + (payload.vlans_extended if include_extended else []) if device.role in payload.roles_with_vlans else []


def get_vlan_state(conn) -> dict[int, str]:
    """Đọc mã và tên VLAN chính xác từ đầu ra show vlan brief đã kiểm tra."""
    output = checked_output(conn.send_command("show vlan brief"))
    return {int(m[1]): m[2] for m in re.finditer(r"(?m)^\s*(\d+)\s+(\S+)\s+(?:active|act/unsup|suspend|shutdown)\b", output)}


def normalize_line(line: str) -> str:
    """Chuẩn hóa cách viết lệnh tên miền và nhật ký IOS, giữ nguyên giá trị."""
    line = " ".join(line.split())
    line = re.sub(r"^ip domain-name ", "ip domain name ", line)
    line = re.sub(r"^logging (\d+\.\d+\.\d+\.\d+)$", r"logging host \1", line)
    # Lớp bảo mật đã nâng cấp (RADIUS trước, local dự phòng; NTP có khóa MD5) vẫn đáp ứng nền "local" và "ntp server",
    # nên không được coi là drift; nếu không script sẽ ghi đè RADIUS và gỡ khóa NTP.
    line = re.sub(r"^aaa authentication login default (?:\S+ )*local$", "aaa authentication login default local", line)
    line = re.sub(r"^ntp server (\d+\.\d+\.\d+\.\d+)(?: key \d+| prefer| source \S+)*$", r"ntp server \1", line)
    levels = ("emergencies", "alerts", "critical", "errors", "warnings", "notifications", "informational", "debugging")
    match = re.fullmatch(r"logging trap ([0-7])", line)
    return f"logging trap {levels[int(match[1])]}" if match else line


def find_missing_lines(running_config: str, desired: list[str]) -> list[str]:
    """So sánh lệnh toàn cục và toàn bộ thông báo MOTD theo dấu phân cách IOS."""
    global_lines = {normalize_line(s) for s in running_config.splitlines() if s and not s[0].isspace()}
    match = re.search(r"(?m)^banner motd (\^C|[^\s])([\s\S]*?)\1", running_config)
    banner = match[2].strip("\r\n") if match else None
    missing = []
    for line in desired:
        if line.startswith("banner motd ^"):
            exists = banner == line[len("banner motd ^"):-1]
        else:
            exists = normalize_line(line) in global_lines
            if line == "logging trap informational" and not any(s.startswith("logging trap ") for s in global_lines):
                exists = True  # IOS không hiển thị giá trị mặc định này trong show running-config.
        if not exists:
            missing.append(line)
    return missing


def find_missing_vlans(current: dict[int, str], desired: list[Vlan]) -> list[Vlan]:
    """Trả về VLAN còn thiếu hoặc khác tên, có phân biệt chữ hoa thường."""
    return [v for v in desired if current.get(v.id) != v.name]


def plan_changes(conn, device: Device, payload: Payload, running_config: str, include_extended: bool = False) -> ChangePlan:
    """Lập danh sách thay đổi tối thiểu mà chưa sửa thiết bị."""
    desired = build_vlan_lines(device, payload, include_extended)
    missing = find_missing_vlans(get_vlan_state(conn), desired) if desired else []
    commands = [line for v in missing for line in (f"vlan {v.id}", f"name {v.name}", "exit")]
    return ChangePlan(find_missing_lines(running_config, build_baseline_lines(device, payload)), commands)


def apply_changes(conn, plan: ChangePlan) -> str:
    """Áp dụng lệnh đã kiểm tra nhưng chưa lưu thay đổi chưa xác minh."""
    if plan.is_empty():
        return ""
    return checked_output(conn.send_config_set(plan.missing_baseline_lines + plan.missing_vlan_lines, error_pattern=CLI_ERROR))


def verify_changes(conn, device: Device, payload: Payload, include_extended: bool = False) -> bool:
    """Đọc lại cấu hình nền và VLAN, yêu cầu không còn thay đổi cần áp dụng."""
    return plan_changes(conn, device, payload, checked_output(conn.send_command("show running-config")), include_extended).is_empty()


def process_device(device: Device, creds: Credentials, payload: Payload, mode: str, dry_run: bool,
                   timeout: int, include_extended: bool = False, evidence: bool = False) -> DeviceResult:
    """Sao lưu, lập kế hoạch, áp dụng, xác minh và lưu từng thiết bị, cô lập lỗi SSH."""
    conn = None
    stage = "connect"
    attempted_change = False
    result = DeviceResult(device.hostname, Status.FAILED_OTHER)
    try:
        conn = connect(device, creds, timeout)
        stage = "before capture"
        result.backups.append(capture_state(conn, device, "before"))
        if mode == "backup":
            result.status, result.detail = Status.OK, "backup captured"
        else:
            stage = "planning"
            plan = plan_changes(conn, device, payload, checked_output(conn.send_command("show running-config")), include_extended)
            if plan.is_empty():
                result.status, result.detail = Status.SKIPPED, "already compliant"
            elif dry_run:
                result.status, result.detail = Status.DRY_RUN, "planned changes; no commands pushed"
                for command in plan.missing_baseline_lines + plan.missing_vlan_lines:
                    LOGGER.info("%s PLAN %s", device.hostname, command)
            else:
                stage = "configuration"
                attempted_change = True
                apply_changes(conn, plan)
                stage = "verification"
                if not verify_changes(conn, device, payload, include_extended):
                    raise RuntimeError("verification failed; running changes remain unsaved")
                stage = "startup save"
                checked_output(conn.save_config())
                result.status, result.detail = Status.OK, "changes verified and saved"
            stage = "after capture"
            result.backups.append(capture_state(conn, device, "after"))
        if evidence:
            collect_evidence(conn, device, BASE_DIR.parent / "Evidence" / "raw")
        LOGGER.info("%s %s %s", device.hostname, result.status.value, result.detail)
    except NetmikoAuthenticationException:
        result.status, result.detail = Status.FAILED_AUTH, "SSH authentication failed"
    except (NetmikoTimeoutException, ReadTimeout) as exc:
        if HOST_KEY_ERROR.search(str(exc)):
            result.status = Status.FAILED_OTHER
            result.detail = "connect: SSH host key not trusted; refresh known_hosts (ssh-keygen -R <ip>, then ssh once)"
        else:
            result.status, result.detail = Status.FAILED_TIMEOUT, "SSH connect/read timeout"
    except Exception as exc:
        result.status, result.detail = Status.FAILED_OTHER, f"{stage}: {type(exc).__name__}; inspect locally; changes may be partial"
    finally:
        if result.status.value.startswith("FAILED"):
            LOGGER.error("%s %s %s", device.hostname, result.status.value, result.detail)
            if conn is not None and attempted_change and len(result.backups) == 1:
                try:
                    result.backups.append(capture_state(conn, device, "after-failure"))
                except Exception:
                    LOGGER.warning("%s after-failure capture unavailable", device.hostname)
        safe_disconnect(conn)
    return result


def run_all(devices: list[Device], creds: Credentials, payload: Payload, mode: str, dry_run: bool,
            timeout: int, workers: int = 1, include_extended: bool = False, evidence: bool = False) -> list[DeviceResult]:
    """Xử lý các thiết bị với số luồng giới hạn và giữ thứ tự kết quả."""
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(process_device, d, creds, payload, mode, dry_run, timeout, include_extended, evidence) for d in devices]
        return [future.result() for future in futures]


def print_summary(results: list[DeviceResult]) -> int:
    """In kết quả từng thiết bị và trả mã lỗi nếu có thiết bị thất bại."""
    print(f"{'HOSTNAME':24} {'STATUS':16} DETAIL")
    for result in results:
        print(f"{result.hostname:24} {result.status.value:16} {result.detail}")
    failed = sum(r.status.value.startswith("FAILED") for r in results)
    LOGGER.info("SUMMARY devices=%d failed=%d", len(results), failed)
    return int(failed > 0)


def collect_evidence(conn, device: Device, evidence_dir: Path) -> list[Path]:
    """Thu thập đầu ra theo vai trò mà không khẳng định kiểm thử đã đạt."""
    commands = ["show ip ssh", "show access-lists", "show ipv6 access-list", "show ip route"]
    if "switch" in device.role:
        commands += ["show vlan brief", "show ip dhcp snooping", "show ip dhcp snooping binding", "show ip arp inspection statistics", "show port-security", "show spanning-tree summary"]
    if "router" in device.role:
        commands += ["show ip bgp summary", "show crypto ipsec sa", "show ip nat translations", "show policy-map interface", "show policy-map type inspect zone-pair sessions"]
    paths = []
    for command in commands:
        path = build_backup_path(device.hostname, evidence_dir)
        save_backup(path, device.hostname, "evidence", collect_outputs(conn, (command,)))
        paths.append(path)
    return paths


def main() -> int:
    """Kiểm tra đầu vào, lấy thông tin đăng nhập, thực thi và trả mã thoát."""
    args = parse_args()
    try:
        ensure_directories(BACKUP_DIR, LOG_DIR)
        setup_logging(LOG_FILE, args.log_level)
        devices = load_inventory(args.inventory)
        payload = load_payload(args.payload) if args.mode != "backup" else Payload()
        devices = select_devices(devices, [s.strip() for s in args.limit.split(",") if s.strip()], [s.strip() for s in args.role.split(",") if s.strip()])
        creds = get_credentials()
    except (OSError, ValueError, TypeError, yaml.YAMLError, EOFError):
        LOGGER.error("INPUT invalid or unreadable inventory/payload/credentials/output directory")
        return 2
    return print_summary(run_all(devices, creds, payload, args.mode, args.dry_run, args.timeout, args.workers, args.include_extended_vlans, args.collect_evidence))


if __name__ == "__main__":
    raise SystemExit(main())
