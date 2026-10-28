# Evidence - Step 7 - Security and hardening

Save files here using `<ID>_<hostname>_<what>.<txt|png>`.

| ID | Owner | Save these captures | Done |
|---|---|---|---|
| SE-01 | M3 | Guest isolation: `From PC-HQ-V50: ping 10.1.0.1, ping 10.1.160.10, ping 192.0.2.80; show access-lists` | [ ] |
| SE-02 | M3 | IoT restricted: `From PC-DAD-V40 reach the permitted service, then try a corporate host` | [ ] |
| SE-03 | M3 | Management only from the automation host: `SSH from HCMC-AUTO01 to a device; SSH from PC-HQ-V10` | [ ] |
| SE-04 | M3 | DHCP snooping: `show ip dhcp snooping; show ip dhcp snooping binding; rogue server test` | [ ] |
| SE-05 | M3 | Dynamic ARP Inspection: `send a forged ARP; show ip arp inspection statistics` | [ ] |
| SE-06 | M3 | Port security: `third MAC on a port with maximum 2; show port-security interface <if>` | [ ] |
| SE-07 | M3 | SSHv2 only: `show ip ssh; telnet from AUTO01` | [ ] |
| SE-08 | M3 | SNMPv3 only: `show snmp user; show running-config | include snmp` | [ ] |
| SE-09 | M3 | Zone-based firewall: `unsolicited traffic from the 'Internet' side; show policy-map type inspect zone-pair sessions` | [ ] |

Expected results and preconditions: see `../Verification_Matrix.xlsx` and `../README.md`.
