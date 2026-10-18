# Automation package (Step 9)

Python 3 + Netmiko + PyYAML. `auto_provision.py` in this folder is a **skeleton**: functions, responsibilities and call flow are documented, the implementation is yours.

## Files
| File | Purpose |
|---|---|
| `inventory.yaml` | hosts, management IPs, device types, SSH ports (no credentials) |
| `payload.yaml` | desired state: baseline (domain, NTP, syslog, banner, AAA) and VLANs 10/20/30/99 (+ optional extended list) |
| `auto_provision.py` | the program (skeleton) |
| `requirements.txt` | Python dependencies |
| `backups/` | `<hostname>_<YYYYMMDD_HHMMSS>_backup.cfg` (before and after every change) |
| `logs/automation.log` | one line per success / error |

## Step-by-step
1. **Lab ready:** every device in `inventory.yaml` answers SSH from `HCMC-AUTO01` (see `../docs/LAB_BRINGUP.md`, section 5).
2. **Python environment** on the automation node:

       python3 -m venv .venv
       source .venv/bin/activate
       pip install -r requirements.txt

3. **Credentials** (never put them in a file; the script also prompts if a variable is missing):

       export TVI_SSH_USER=<your-lab-user>
       read -rs TVI_SSH_PASS && export TVI_SSH_PASS     # type the password, nothing is echoed

4. **Dry run** (plans only, pushes nothing, still captures state):

       python3 auto_provision.py --dry-run

5. **Real run** (before capture -> push only what is missing -> verify -> after capture):

       python3 auto_provision.py
       python3 auto_provision.py --limit HCMC-CORE-SW01            # one device
       python3 auto_provision.py --mode backup                     # state capture only

6. **Check the results:** `ls backups/`, `tail -n 30 logs/automation.log`, the summary table printed at the end.
7. **Run it a second time:** every compliant device must be reported `SKIPPED` (idempotency).

Exit codes: `0` all devices OK/SKIPPED, `1` at least one device failed, `2` bad inventory/payload.

## Troubleshooting
| Symptom | Likely cause / fix |
|---|---|
| `NetmikoTimeoutException` | wrong IP/port, no route from the automation node, VTY ACL blocks you, device still booting |
| `NetmikoAuthenticationException` | wrong user/password, AAA/login method mismatch |
| *no matching key exchange method* (plain `ssh`) | legacy IOS: `-o KexAlgorithms=+diffie-hellman-group14-sha1 -o HostKeyAlgorithms=+ssh-rsa` |
| host key changed warning | clear the old key: `ssh-keygen -R <ip>` |
| config accepted but VLAN names differ | the script must compare names, not only IDs (see `find_missing_vlans`) |

## Rubric (Step 9)
Execution success 50% - error handling and idempotency 30% - code quality and security 20% (no plaintext password anywhere).
Run `grep -rniE "password|secret" .` before submitting: only the environment-variable *names* may appear.
