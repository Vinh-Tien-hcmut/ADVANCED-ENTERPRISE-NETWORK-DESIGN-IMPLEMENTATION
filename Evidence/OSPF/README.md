# Evidence - Step 5 - Underlay routing (OSPF/OSPFv3)

Save files here using `<ID>_<hostname>_<what>.<txt|png>`.

| ID | Owner | Save these captures | Done |
|---|---|---|---|
| OS-01 | M2 | OSPF adjacencies: `show ip ospf neighbor (all L3 devices)` | [ ] |
| OS-02 | M2 | Loopbacks reachable in each site: `show ip route ospf; ping every Loopback0 of the site` | [ ] |
| OS-03 | M2 | Passive interfaces: `show ip protocols; show ip ospf interface brief` | [ ] |
| OS-04 | M2 | OSPFv3 (IPv6): `show ipv6 ospf neighbor (or show ospfv3 neighbor); show ipv6 route ospf` | [ ] |
| OS-05 | M2 | Default route origination: `show ip route 0.0.0.0 (core switches)` | [ ] |

Expected results and preconditions: see `../Verification_Matrix.xlsx` and `../README.md`.
