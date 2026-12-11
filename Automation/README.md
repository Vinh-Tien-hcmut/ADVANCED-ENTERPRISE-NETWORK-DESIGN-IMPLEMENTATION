# Automation package (Step 9)

Python 3.10+ + Netmiko + PyYAML. `auto_provision.py` is implemented with input
validation, verified SSH host keys, before/after backups, delta planning,
readback verification and per-device failure isolation. Every function has a
single-line docstring. See [the integration runbook](../docs/MEMBER3_RUNBOOK.md)
for prerequisites, rollback and limitations.

## Files
| File | Purpose |
|---|---|
| `inventory.yaml` | hosts, management IPs, device types, SSH ports (no credentials) |
| `payload.yaml` | desired state: baseline (domain, NTP, syslog, banner, AAA) and VLANs 10/20/30/99 (+ optional extended list) |
| `auto_provision.py` | baseline/VLAN provisioning, backup, dry-run, evidence collection |
| `security_model.yaml`, `render_security.py` | non-secret security model and generator for per-device overlays |
| `traffic_probe.py` | pure UDP sender/receiver (+ `--dscp`, `report` mode for loss/jitter per flow) |
| `deploy_config.py` | push `Paste_Ready/<host>*.txt` over SSH in chunks, read back running-config, report dropped key lines, save only when nothing drifted |
| `evidence_plan.yaml`, `collect_evidence.py` | show-only evidence plan and collector writing `Evidence/<folder>/<ID>_<HOST>_<cmd>.txt` with secrets redacted |
| `tests/test_auto_provision.py` | offline behavioral and policy checks using unittest |
| `tests/test_tv3_upgrades.py` | deploy drift detection, evidence plan safety, RADIUS/NTP/CoPP/anti-spoof/IPv6 FHS rendering, probe report |
| `requirements.txt` | Python dependencies |
| `backups/` | `<hostname>_<YYYYMMDD_HHMMSS>_backup.cfg` (before and after every change) |
| `logs/automation.log` | one line per success / error |

## Step-by-step
1. **Lab ready:** every device in `inventory.yaml` answers SSH from `HCMC-AUTO01` (see `../docs/LAB_BRINGUP.md`, section 5).
2. **Python environment** on the automation node:

       python3 -m venv .venv
       source .venv/bin/activate
       pip install -r requirements.txt

3. **SSH host keys:** connect manually from the automation host and verify each
   fingerprint against its device console before accepting it into `~/.ssh/known_hosts`.
   The script uses strict checking; an unknown/changed key fails instead of being accepted silently.

4. **Credentials** (never put them in a file; the script also prompts if a variable is missing):

       export TVI_SSH_USER=<your-lab-user>
       read -rs TVI_SSH_PASS && export TVI_SSH_PASS     # type the password, nothing is echoed

5. **Dry run** (plans only, pushes nothing, still captures state):

       python3 auto_provision.py --dry-run

6. **Real run** (before capture -> push only what is missing -> verify -> save startup -> after capture):

       python3 auto_provision.py
       python3 auto_provision.py --limit HCMC-CORE-SW01            # one device
       python3 auto_provision.py --mode backup                     # state capture only

7. **Check the results:** `ls backups/`, `tail -n 30 logs/automation.log`, the summary table printed at the end.
8. **Run it a second time:** every compliant device must be reported `SKIPPED` (idempotency).

## Deploy over SSH instead of console paste (FIX_NOTES #16)

```bash
export TVI_SSH_USER=<user>; read -rs TVI_SSH_PASS; export TVI_SSH_PASS   # never put passwords in files
python deploy_config.py --limit HANOI-RND-SW01 --dry-run          # show chunks + lines to type by hand
python deploy_config.py --limit HANOI-RND-SW01                    # push, read back, save if no drift
python deploy_config.py --all --check-only                        # only compare running-config with Paste_Ready
python deploy_config.py --limit HANOI-RND-SW02 --continue-on-error  # old vIOS-L2: skip rejected IPv6 FHS lines
```

Lines marked `! NHAP TAY` or holding `<PLACEHOLDER>` (PSK, RADIUS/NTP key, user
secret) are never pushed; the script prints them so they can be typed on the
device. A dropped `switchport access vlan`, `channel-group` or `allowed vlan`
line shows up as `DRIFT interface ... -> ...` and blocks `write memory`.

## Evidence collection

```bash
python collect_evidence.py --list                     # every (ID, host, command)
python collect_evidence.py --ids SE-10,SE-11,SE-12    # one SSH session per host
python collect_evidence.py --limit DANANG-LOG-RTR01 --overwrite
```

Only `show`/`ping`/`traceroute` commands are accepted by the plan loader; the
collector refuses to overwrite existing evidence unless `--overwrite` is given.

## Upgrade flags

`security_model.yaml -> features` turns on `ipv6_fhs`, `copp`, `wan_antispoof`,
`ntp_auth`, `radius`. Setting all of them to `false` and running
`python render_security.py` regenerates the 18/11 overlays exactly.

## Local verification and rendering

```bash
python3 -m unittest discover -s tests -v
python3 render_security.py
python3 render_security.py --check
python3 auto_provision.py --collect-evidence --limit HCMC-CORE-SW01
```

Tests mock the SSH device; they do not prove EVE-NG behavior. The renderer writes
11 overlays in `../Configurations/Member3_Overlays/`. It does not push them and
does not replace routing/L2 work. `--check` detects stale generated files.
`--collect-evidence` writes private show captures under `../Evidence/raw/`;
unsupported show commands fail explicitly. Review/redact and assign test IDs before submission.

Both `provision` and `all` modes capture before/after; backup mode captures once.
Dry-run still needs SSH and credentials. On partial failure, configuration may remain
in running-config; automatic rollback is not provided. Failed verification never
triggers startup save. UTC microseconds plus a random suffix distinguish captures
even when the operating-system clock repeats a timestamp.
Backups/logs/raw evidence are Git-ignored; do not force-add them with secrets.

Exit codes: `0` all devices OK/SKIPPED, `1` at least one device failed, `2` bad inventory/payload.

## Troubleshooting
| Symptom | Likely cause / fix |
|---|---|
| `NetmikoTimeoutException` | wrong IP/port, no route from the automation node, VTY ACL blocks you, device still booting |
| `NetmikoAuthenticationException` | wrong user/password, AAA/login method mismatch |
| *no matching key exchange method* (plain `ssh`) | legacy IOS: `-o KexAlgorithms=+diffie-hellman-group14-sha1 -o HostKeyAlgorithms=+ssh-rsa` |
| host key changed warning, or `FAILED_OTHER connect: SSH host key not trusted` | node regenerated its RSA key after a lab rebuild: `ssh-keygen -R <ip>`, then `ssh` once and check the fingerprint on the console |
| `FAILED_AUTH` only on switches right after a RADIUS change | login waits ~30 s on RADIUS first: rerun with `--timeout 60` |
| config accepted but VLAN names differ | the script must compare names, not only IDs (see `find_missing_vlans`) |

## Rubric (Step 9)
Execution success 50% - error handling and idempotency 30% - code quality and security 20% (no plaintext password anywhere).
Run `grep -rniE "password|secret" .` before submitting: only the environment-variable *names* may appear.
