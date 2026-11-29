#!/usr/bin/env python3
"""Build a clean LMS submission package in dist/TVI_Project_GroupXX/ and .zip.

Usage:
    python Tools/build_submission_package.py [--group GroupXX]
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
import secret_scan  # noqa: E402

SITE_CFG_MAP = {
    "HQ_Startup_Configs": [
        "HCMC-EDGE-RTR01.cfg",
        "HCMC-EDGE-RTR02.cfg",
        "HCMC-CORE-SW01.cfg",
        "HCMC-CORE-SW02.cfg",
        "HCMC-ACC-SW01.cfg",
        "HCMC-ACC-SW02.cfg",
    ],
    "Hanoi_Startup_Configs": [
        "HANOI-RND-RTR01.cfg",
        "HANOI-RND-SW01.cfg",
        "HANOI-RND-SW02.cfg",
    ],
    "DaNang_Startup_Configs": [
        "DANANG-LOG-RTR01.cfg",
        "DANANG-LOG-SW01.cfg",
    ],
}

EVIDENCE_SUBDIRS = ("L2", "FHRP_DHCP", "OSPF", "BGP_WAN", "Security", "QoS", "Failover")


def copy_tree_clean(src: Path, dst: Path) -> None:
    shutil.copytree(
        src,
        dst,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", ".gitkeep", ".venv"),
        dirs_exist_ok=True,
    )


def copy_tracked(src: Path, dst: Path) -> None:
    """Chép các file Git đang theo dõi trong src (bỏ file local/ignored như backup thô)."""
    rel = src.relative_to(ROOT).as_posix()
    out = subprocess.run(["git", "ls-files", "-z", "--", rel], cwd=ROOT, capture_output=True, check=True).stdout
    for name in filter(None, out.decode("utf-8").split("\0")):
        path = ROOT / name
        if not path.is_file() or path.name == ".gitkeep" or "__pycache__" in path.parts:
            continue
        target = dst / path.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


def scan_package_secrets(pkg_dir: Path) -> list[str]:
    hits: list[str] = []
    for path in pkg_dir.rglob("*"):
        if not path.is_file() or path.suffix not in secret_scan.SUFFIXES:
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if line.lstrip().startswith(("!", "#")) or "<REDACTED>" in line:
                continue
            if any(rule.search(line) for rule in secret_scan.RULES):
                hits.append(f"{path.relative_to(pkg_dir)}:{lineno}: {line.strip()[:80]}")
    return hits


def build_package(group_name: str) -> tuple[Path, Path, bool]:
    pkg_name = f"TVI_Project_{group_name}"
    dist_dir = ROOT / "dist"
    pkg_dir = dist_dir / pkg_name
    zip_path = dist_dir / f"{pkg_name}.zip"

    if pkg_dir.exists():
        shutil.rmtree(pkg_dir)
    dist_dir.mkdir(parents=True, exist_ok=True)
    pkg_dir.mkdir(parents=True, exist_ok=True)

    # 1. README.md
    shutil.copy2(ROOT / "README.md", pkg_dir / "README.md")

    # 2. Report/
    report_dst = pkg_dir / "Report"
    report_dst.mkdir(parents=True, exist_ok=True)
    pdf_src = ROOT / "Report" / "TVI_Technical_Explanation_Report.pdf"
    has_pdf = pdf_src.is_file()
    if has_pdf:
        shutil.copy2(pdf_src, report_dst / "TVI_Technical_Explanation_Report.pdf")

    # 3. Configurations/ (lab-exported startup configs + SRV01 scripts + ISP sims; exclude Generated/overlays)
    cfg_src = ROOT / "Configurations"
    cfg_dst = pkg_dir / "Configurations"
    for site_folder, cfg_files in SITE_CFG_MAP.items():
        site_dst = cfg_dst / site_folder
        site_dst.mkdir(parents=True, exist_ok=True)
        for cfg_name in cfg_files:
            shutil.copy2(cfg_src / site_folder / cfg_name, site_dst / cfg_name)

    hq_src = cfg_src / "HQ_Startup_Configs"
    for extra in ("HCMC-SRV01_dhcp-dns.conf", "HCMC-SRV01_radius_ntp_setup.sh", "HCMC-SRV01_setup.sh"):
        shutil.copy2(hq_src / extra, cfg_dst / "HQ_Startup_Configs" / extra)

    copy_tree_clean(cfg_src / "ISP_Sim_Configs", cfg_dst / "ISP_Sim_Configs")

    # 4. Automation/ (scripts, inventory, payload, tests, backups mẫu đã che, log)
    # Chỉ lấy file Git theo dõi: backups/ thô chép từ AUTO01 và lab_overlays/ (có khóa thật) nằm ngoài Git.
    copy_tracked(ROOT / "Automation", pkg_dir / "Automation")

    # 5. Diagrams/
    copy_tree_clean(ROOT / "Diagrams", pkg_dir / "Diagrams")

    # 6. Evidence/
    ev_src = ROOT / "Evidence"
    ev_dst = pkg_dir / "Evidence"
    ev_dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ev_src / "Verification_Matrix.xlsx", ev_dst / "Verification_Matrix.xlsx")
    shutil.copy2(ev_src / "EVIDENCE_CHECKLIST.md", ev_dst / "EVIDENCE_CHECKLIST.md")
    for sub in EVIDENCE_SUBDIRS:
        copy_tree_clean(ev_src / sub, ev_dst / sub)

    # Scan for secrets inside the packaged tree
    hits = scan_package_secrets(pkg_dir)
    if hits:
        for h in hits:
            print("SECRET? " + h)
        raise SystemExit(f"Aborted: {len(hits)} secret hit(s) found in package!")

    # Zip cleanly
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in sorted(pkg_dir.rglob("*")):
            if item.is_file():
                zf.write(item, item.relative_to(dist_dir))
        if not has_pdf:
            zf.writestr(f"{pkg_name}/Report/", b"")

    return pkg_dir, zip_path, has_pdf


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", default="GroupXX", help="Suffix for TVI_Project_<group>")
    args = parser.parse_args()
    pkg_dir, zip_path, has_pdf = build_package(args.group)
    file_count = sum(1 for p in pkg_dir.rglob("*") if p.is_file())
    print(f"Built package: {pkg_dir} ({file_count} files)")
    print(f"Built archive: {zip_path} ({zip_path.stat().st_size:,} bytes)")
    if not has_pdf:
        print("WARNING: Report/TVI_Technical_Explanation_Report.pdf not found in repo; Report/ folder in package is awaiting the compiled PDF.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
