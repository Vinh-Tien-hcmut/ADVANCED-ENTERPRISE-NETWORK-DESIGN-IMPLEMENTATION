# Evidence - Step 8 - QoS

Save files here using `<ID>_<hostname>_<what>.<txt|png>`.

| ID | Owner | Save these captures | Done |
|---|---|---|---|
| QS-01 | M3 | Marking at the trust boundary: `voice-like UDP from PC-HQ-V80; show policy-map interface <lan> input` | [ ] |
| QS-02 | M3 | WAN policy attached: `show policy-map interface <wan> output` | [ ] |
| QS-03 | M3 | Congestion test: `bulk TCP/UDP load + EF-marked flow (ping with tos 184 / iperf3 -S 0xB8)` | [ ] |
| QS-04 | M3 | DSCP preserved through IPsec: `show policy-map interface <physical wan> output while tunnel traffic runs` | [ ] |

Expected results and preconditions: see `../Verification_Matrix.xlsx` and `../README.md`.
