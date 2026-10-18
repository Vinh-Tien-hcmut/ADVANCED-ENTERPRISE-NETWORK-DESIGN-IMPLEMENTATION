# Evidence - Step 3 - Layer 2 (VLAN, trunk, LACP, STP)

Save files here using `<ID>_<hostname>_<what>.<txt|png>`.

| ID | Owner | Save these captures | Done |
|---|---|---|---|
| L2-01 | M1 | VLAN database: `show vlan brief (every switch)` | [ ] |
| L2-02 | M1 | 802.1Q trunks: `show interfaces trunk (cores, access)` | [ ] |
| L2-03 | M1 | LACP EtherChannel: `show etherchannel summary; show lacp neighbor` | [ ] |
| L2-04 | M1 | STP root enforced: `show spanning-tree vlan 10; show spanning-tree summary` | [ ] |
| L2-05 | M1 | Uplink failover (RSTP): `shutdown the ACC-SW01 root-port uplink while pinging` | [ ] |
| L2-06 | M1 | Unused ports parked: `show interfaces status; show vlan brief` | [ ] |

Expected results and preconditions: see `../Verification_Matrix.xlsx` and `../README.md`.
