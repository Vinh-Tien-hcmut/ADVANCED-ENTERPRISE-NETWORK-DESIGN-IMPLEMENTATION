# Evidence - Step 4 - First-hop redundancy, DHCP, DNS

Save files here using `<ID>_<hostname>_<what>.<txt|png>`.

| ID | Owner | Save these captures | Done |
|---|---|---|---|
| FH-01 | M1 | HSRP state and preemption: `show standby brief (CORE-SW01/02)` | [ ] |
| FH-02 | M1 | Gateway failover: `shutdown CORE-SW01 SVI/uplinks (or reload)` | [ ] |
| FH-03 | M1 | DHCP at HQ: `PC-HQ-V10: ip dhcp; show ip` | [ ] |
| FH-04 | M1 | DHCP relay at branches: `PC-HAN-V20 and PC-DAD-V30: ip dhcp; server lease log` | [ ] |
| FH-05 | M1 | DNS resolution: `nslookup/dig hcmc-core-sw01.tvi.lab @10.1.160.10` | [ ] |

Expected results and preconditions: see `../Verification_Matrix.xlsx` and `../README.md`.
