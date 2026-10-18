# Evidence - Step 6 - Overlay routing and WAN edge (BGP, IPsec, NAT)

Save files here using `<ID>_<hostname>_<what>.<txt|png>`.

| ID | Owner | Save these captures | Done |
|---|---|---|---|
| BG-01 | M2 | eBGP with ISPs: `show ip bgp summary (all routers)` | [ ] |
| BG-02 | M2 | iBGP between HQ edges: `show ip bgp summary (EDGE-RTR01/02)` | [ ] |
| BG-03 | M2 | IKE / IPsec SAs: `show crypto isakmp sa; show crypto ipsec sa` | [ ] |
| BG-04 | M2 | Tunnel interfaces: `show ip interface brief | include Tunnel; show interfaces Tunnel1` | [ ] |
| BG-05 | M2 | Site aggregates learned: `show ip bgp (HQ and branches)` | [ ] |
| BG-06 | M2 | End-to-end inter-site: `ping + traceroute PC-HQ-V10 <-> PC-HAN-V20 <-> PC-DAD-V30` | [ ] |
| BG-07 | M2 | No private leakage / no transit: `show ip bgp neighbors <ISP> advertised-routes` | [ ] |
| BG-08 | M2 | NAT/PAT to the Internet: `ping 192.0.2.80 from a PC; show ip nat translations; show ip nat statistics` | [ ] |

Expected results and preconditions: see `../Verification_Matrix.xlsx` and `../README.md`.
