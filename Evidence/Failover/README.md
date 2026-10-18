# Evidence - Steps 9-10 - Automation proof, failover and end-to-end tests

Save files here using `<ID>_<hostname>_<what>.<txt|png>`.

| ID | Owner | Save these captures | Done |
|---|---|---|---|
| AU-01 | M3 | Automation: all nodes up: `python3 auto_provision.py (mode all)` | [ ] |
| AU-02 | M3 | Automation: idempotency: `run the script a second time` | [ ] |
| AU-03 | M3 | Automation: dead node: `run the script` | [ ] |
| AU-04 | M3 | Automation: wrong password: `run the script` | [ ] |
| AU-05 | M3 | Automation: no secrets in the repository: `grep -rniE 'password|secret|psk' Automation/ Configurations/` | [ ] |
| FO-01 | All | HQ core link failure: `shutdown CORE-SW01 Gi0/0 (to EDGE-RTR01)` | [ ] |
| FO-02 | All | Active gateway failure: `shutdown CORE-SW01 (uplinks/SVIs)` | [ ] |
| FO-03 | All | Primary WAN (ISP-A) failure at HQ: `shutdown EDGE-RTR01 Gi0/0` | [ ] |
| FO-04 | All | Primary WAN failure at a branch: `shutdown HANOI-RND-RTR01 Gi0/0` | [ ] |
| FO-05 | All | Restoration and fail-back: `no shutdown the failed link/node` | [ ] |
| FO-06 | All | Day-in-the-life test: `Host boots: DHCP -> ARP (gateway VIP) -> DNS -> ping/traceroute to remote site and Internet` | [ ] |

Expected results and preconditions: see `../Verification_Matrix.xlsx` and `../README.md`.
