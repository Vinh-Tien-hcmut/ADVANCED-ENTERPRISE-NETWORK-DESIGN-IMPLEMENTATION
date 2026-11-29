# TechViet Innovations (TVI) - Large Enterprise Network

Course major project (6 weeks): HCMC HQ - Hanoi R&D - Da Nang Logistics. Platform: EVE-NG with Cisco vIOS / vIOS-L2.
All Steps were built and tested on the EVE-NG lab (17/11-29/11/2026): 62 tests, 59 PASS,
OS-04/OS-06 PASS on routers only and SE-10 N-A because the vIOS-L2 15.2(4.0.55)E image has no OSPFv3 / IPv6 RA Guard
(see `Evidence/EVIDENCE_CHECKLIST.md` and `Evidence/Verification_Matrix.xlsx`).
`Configurations/<Site>_Startup_Configs/` holds the configs exported from the lab on 27/11
(HCMC-ACC-SW02 and HANOI-RND-SW01 re-exported 29/11 after a fix; secrets replaced by `<REDACTED>`); the generator design copies are in `Configurations/Generated/`.

Start Member 3 integration with [the runbook](docs/MEMBER3_RUNBOOK.md),
[security policy](docs/SECURITY_POLICY.md) and
[supplemental test matrix](Evidence/Member3_Verification.md).

## Folder map
| Path | What it is | Owner |
|---|---|---|
| `Report/` | final PDF (source: Overleaf zip) | all, editor Member 3 |
| `Configurations/<Site>_Startup_Configs/` | config exported from the EVE-NG lab on 27/11 (`show running-config` via `auto_provision.py --mode backup`, imported by `Tools/import_running_configs.py`, secrets `<REDACTED>`), one `.cfg` per device; HQ also has the SRV01 DHCP/DNS/RADIUS/NTP setup | M1 HQ/L2, M2 routing, M3 security |
| `Configurations/Generated/` | design configs produced by `Tools/generate_tv1_configs.py` + `Tools/build_fix_configs.py` from `IP_Schema.xlsx`; CI checks them and `Paste_Ready/` is the paste version | M1, M2 |
| `Configurations/ISP_Sim_Configs/`, `Member2_Overlays/` | two simulated ISP routers; generated routing overlays (PSK as placeholder) | M2 |
| `Diagrams/` | `Physical_Topology.drawio`, `Logical_Topology.drawio` (2 pages), `IP_Schema.xlsx` (VLSM, IPv6, links, capacity checks) | M1 |
| `Automation/` | working Netmiko baseline/VLAN provisioning, security renderer/model, UDP probe, tests, private backups/logs | M3 |
| `Configurations/Member3_Overlays/` | generated security/QoS/ZBF additions for 11 devices; apply after M1/M2 baseline | M3 |
| `Evidence/` | proof per Step + `Verification_Matrix.xlsx` (62 tests, filled with lab results) | all |
| `docs/` | `DESIGN_REFERENCE.md`, `TEXTBOOK_MAPPING.md`, `LAB_BRINGUP.md` (extras, not required by the brief) | all |

## Start here
1. Read `docs/DESIGN_REFERENCE.md` and agree on it (or change it everywhere).
2. Open `Diagrams/*.drawio` in diagrams.net and `Diagrams/IP_Schema.xlsx`; adapt names and numbers so your work is your own.
3. Follow `docs/LAB_BRINGUP.md` to build the lab, then work through the Steps in the order of the weekly plan.
4. Paste `Paste_Ready/` onto the lab, then export with `auto_provision.py --mode backup` and `Tools/import_running_configs.py`; keep `Evidence/Verification_Matrix.xlsx` up to date while you test.
5. Follow `Automation/README.md` to test/run the implemented automation and `docs/MEMBER3_RUNBOOK.md` to integrate the overlays.

## Weekly plan (from the brief)
| Week | Deliverable | Main owners |
|---|---|---|
| 1 | logical diagram + IP plan approved | M1 (M3 security zones, M2 WAN review) |
| 2 | L2 + FHRP + DHCP running | M1 |
| 3 | OSPF everywhere, internal reachability | M2 |
| 4 | BGP + IPsec + NAT + edge ACLs | M2, M3 |
| 5 | QoS + automation | M3 |
| 6 | final report, configs, 15-minute live demo | all |

## Before you submit
- Every item of the brief's pre-submission checklist is ticked and shown in `Evidence/`.
- Claims in the report == what the live demo shows (a failover that cannot be reproduced costs points).
- No secrets anywhere: scan with `grep -rniE "password|secret|psk" --include=*.py --include=*.yaml --include=*.cfg .` and review every hit (only variable names or comments may remain).
- Design-only items (EVPN-VXLAN, WLC/CAPWAP, ZTNA/SASE, SD-WAN controller) are labelled as such.
- Names, IP plan and scripts are your group's own - the brief announces automatic review of identical device naming and script hashes.

## Notes on the brief
- The brief's section *"Required Submission Content"* (client/server scripts, protocol specification, message/file-transfer sequence diagram) looks copied from a socket-programming assignment. This project follows the main requirements (Final Submission Requirements + Pre-Submission Checklist) and also provides a README with step-by-step run instructions, an automation sequence diagram and a one-page *Challenges and Solutions* in the report. Ask the instructor to confirm which list applies.
- The EVE-NG guide in the brief renames `.vmdk` to `.qcow2`; use `qemu-img convert` instead (see `docs/LAB_BRINGUP.md`).
