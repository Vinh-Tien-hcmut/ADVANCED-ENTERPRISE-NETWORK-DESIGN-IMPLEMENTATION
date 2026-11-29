# Evidence folder

One sub-folder per Step. Every test has an **ID**; every evidence file starts with that ID.

**Naming convention:** `<ID>_<hostname>_<what>.<txt|png>` - e.g. `OS-01_HCMC-CORE-SW01_show-ip-ospf-neighbor.txt`.
Prefer text captures (copy from the terminal) plus a screenshot only when the picture adds something (GUI, ping graphs).
Every capture must show the **hostname prompt, the command and the output** (the grader cannot accept 'it works').

**Rules**
- Member 3 integration details and all current lab statuses are in
  [Member3_Verification.md](Member3_Verification.md). Lab results (17/11-29/11/2026): 62 tests, 59 PASS,
  OS-04/OS-06 PASS on routers only, SE-10 N-A (vIOS-L2 15.2(4.0.55)E has no OSPFv3 / RA Guard).
  Per-test status and file names: [EVIDENCE_CHECKLIST.md](EVIDENCE_CHECKLIST.md).
- `Verification_Matrix.xlsx` has *Actual result*, *Status*, *Tester*, *Date* filled from the lab runs.
- A claimed failover in the report must be reproducible in the live demo (otherwise up to 10 points are deducted).
- Mark in the report which features are **design-only** (EVPN-VXLAN, WLC/CAPWAP, ZTNA/SASE) - never present them as tested.

## Master test matrix

48 original tests listed below (+14 upgrade tests FH-06/07, OS-06..08, BG-09..12, SE-10..14 in the checklist and matrix); owners: M1 = Member 1, M2 = Member 2, M3 = Member 3.

### Step 3 - Layer 2 (VLAN, trunk, LACP, STP)  (`L2/`)

| ID | Test | Command / action | Expected result |
|---|---|---|---|
| L2-01 | VLAN database | `show vlan brief (every switch)` | VLANs 10,20,30,40-45*,50,60,70,80,90,99,998,999 present with the names of payload.yaml; VLAN 900 only on the two-switch sites |
| L2-02 | 802.1Q trunks | `show interfaces trunk (cores, access)` | Status 'trunking', native VLAN 998, allowed list = designed VLANs only |
| L2-03 | LACP EtherChannel | `show etherchannel summary; show lacp neighbor` | Po1 flags (SU); both members (P); LACP partner = peer switch |
| L2-04 | STP root enforced | `show spanning-tree vlan 10; show spanning-tree summary` | CORE-SW01 'This bridge is the root' with forced priority; CORE-SW02 second best; ACC uplink to SW02 = alternate/blocking |
| L2-05 | Uplink failover (RSTP) | `shutdown the ACC-SW01 root-port uplink while pinging` | Traffic resumes over the alternate uplink; record lost pings and seconds |
| L2-06 | Unused ports parked | `show interfaces status; show vlan brief` | Unused ports in VLAN 999 and administratively down |

### Step 4 - First-hop redundancy, DHCP, DNS  (`FHRP_DHCP/`)

| ID | Test | Command / action | Expected result |
|---|---|---|---|
| FH-01 | HSRP state and preemption | `show standby brief (CORE-SW01/02)` | SW01 Active (priority 110, preempt) / SW02 Standby (100) for every group; VIP = first host of the subnet |
| FH-02 | Gateway failover | `shutdown CORE-SW01 SVI/uplinks (or reload)` | SW02 becomes Active; loss <= hold time (aim < 10 s); SW01 preempts after recovery |
| FH-03 | DHCP at HQ | `PC-HQ-V10: ip dhcp; show ip` | Lease inside the VLAN 10 range, gateway = VIP, DNS = 10.1.160.10 |
| FH-04 | DHCP relay at branches | `PC-HAN-V20 and PC-DAD-V30: ip dhcp; server lease log` | Leases from the branch scopes served by HCMC-SRV01 across the WAN (giaddr = branch SVI) |
| FH-05 | DNS resolution | `nslookup/dig hcmc-core-sw01.tvi.lab @10.1.160.10` | Management address returned |

### Step 5 - Underlay routing (OSPF/OSPFv3)  (`OSPF/`)

| ID | Test | Command / action | Expected result |
|---|---|---|---|
| OS-01 | OSPF adjacencies | `show ip ospf neighbor (all L3 devices)` | All expected neighbours FULL (point-to-point: FULL/-) |
| OS-02 | Loopbacks reachable in each site | `show ip route ospf; ping every Loopback0 of the site` | All site loopbacks installed as O routes; ping 5/5 |
| OS-03 | Passive interfaces | `show ip protocols; show ip ospf interface brief` | User SVIs passive; adjacencies only on routed/transit links |
| OS-04 | OSPFv3 (IPv6) | `show ipv6 ospf neighbor (or show ospfv3 neighbor); show ipv6 route ospf` | IPv6 adjacency FULL; loopback /128 routes present |
| OS-05 | Default route origination | `show ip route 0.0.0.0 (core switches)` | Default via EDGE-RTR01 preferred (lower metric) and via EDGE-RTR02 as backup |

### Step 6 - Overlay routing and WAN edge (BGP, IPsec, NAT)  (`BGP_WAN/`)

| ID | Test | Command / action | Expected result |
|---|---|---|---|
| BG-01 | eBGP with ISPs | `show ip bgp summary (all routers)` | Neighbours Established; default route received from each ISP |
| BG-02 | iBGP between HQ edges | `show ip bgp summary (EDGE-RTR01/02)` | iBGP via Loopback0 Established; next-hop-self visible in 'show ip bgp' |
| BG-03 | IKE / IPsec SAs | `show crypto isakmp sa; show crypto ipsec sa` | SA active; encaps/decaps counters rise when traffic is sent |
| BG-04 | Tunnel interfaces | `show ip interface brief | include Tunnel; show interfaces Tunnel1` | up/up; correct source and destination |
| BG-05 | Site aggregates learned | `show ip bgp (HQ and branches)` | 10.1/16, 10.2/16, 10.3/16 present; best path ('>') via primary tunnels (local-pref 200) |
| BG-06 | End-to-end inter-site | `ping + traceroute between SAME business VLAN at different sites, or reach an explicitly permitted app` | Permitted flows succeed; cross-business-VLAN probes are negative isolation tests after M3 policy |
| BG-07 | No private leakage / no transit | `show ip bgp neighbors <ISP> advertised-routes` | No RFC 1918 and no ISP-learned route advertised to an ISP |
| BG-08 | NAT/PAT to the Internet | `ping 192.0.2.80 from a PC; show ip nat translations; show ip nat statistics` | Inside local 10.x translated to the WAN interface address; replies return via the same ISP |

### Step 7 - Security and hardening  (`Security/`)

| ID | Test | Command / action | Expected result |
|---|---|---|---|
| SE-01 | Guest isolation | `From PC-HQ-V50: ping 10.1.0.1, ping 10.1.160.10, ping 192.0.2.80; show access-lists` | Corporate/servers blocked (except DHCP/DNS), Internet allowed, ACL counters increase |
| SE-02 | IoT restricted | `From PC-DAD-V40 reach the permitted service, then try a corporate host` | Only permitted flows pass; denials logged |
| SE-03 | Management only from the automation host | `SSH from HCMC-AUTO01 to a device; SSH from PC-HQ-V10` | First succeeds, second refused; ACL counter increments |
| SE-04 | DHCP snooping | `show ip dhcp snooping; show ip dhcp snooping binding; rogue server test` | Rogue OFFER on an untrusted port dropped; binding table populated |
| SE-05 | Dynamic ARP Inspection | `send a forged ARP; show ip arp inspection statistics` | Dropped ARP counter > 0 |
| SE-06 | Port security | `third MAC on a port with maximum 2; show port-security interface <if>` | Violation counted; unknown MAC restricted without disabling existing MACs |
| SE-07 | SSHv2 only | `show ip ssh; telnet from AUTO01` | SSH version 2.0 only; Telnet refused |
| SE-08 | SNMP disabled or v3 only | `show snmp user; show running-config | include snmp` | Current implementation disables SNMP; if added, authPriv users only and no v1/v2c communities |
| SE-09 | Zone-based firewall | `unsolicited traffic from the 'Internet' side; show policy-map type inspect zone-pair sessions` | Outside->inside dropped; return traffic of inside-initiated sessions allowed |

### Step 8 - QoS  (`QoS/`)

| ID | Test | Command / action | Expected result |
|---|---|---|---|
| QS-01 | Marking at the trust boundary | `voice-like UDP from PC-HQ-V80; show policy-map interface <lan> input` | Packets matched by the VOICE class and marked EF |
| QS-02 | WAN policy attached | `show policy-map interface <wan> output` | Policy attached with all classes and counters |
| QS-03 | Congestion test | `bulk TCP/UDP load + EF-marked flow (ping with tos 184 / iperf3 -S 0xB8)` | EF: no drops, lowest delay/jitter; default class drops > 0 |
| QS-04 | DSCP preserved through IPsec | `show policy-map interface <physical wan> output while tunnel traffic runs` | EF still matched on the physical interface (outer-header DSCP copy) |

### Steps 9-10 - Automation proof, failover and end-to-end tests  (`Failover/`)

| ID | Test | Command / action | Expected result |
|---|---|---|---|
| AU-01 | Automation: all nodes up | `python3 auto_provision.py (mode all)` | Two backup files per device, log shows success, summary all OK/SKIPPED |
| AU-02 | Automation: idempotency | `run the script a second time` | Every compliant device reported SKIPPED; no configuration pushed |
| AU-03 | Automation: dead node | `run the script` | FAILED_TIMEOUT logged for that node; others finish; no crash |
| AU-04 | Automation: wrong password | `run the script` | FAILED_AUTH logged; no crash; no repeated lock-out |
| AU-05 | Automation: no secrets in the repository | `grep -rniE 'password|secret|psk' Automation/ Configurations/` | Only variable names or comments match; no clear-text credential value in .py/.yaml/.cfg |
| FO-01 | HQ core link failure | `shutdown CORE-SW01 Gi0/0 (to EDGE-RTR01)` | OSPF reconverges through the remaining links; measured outage recorded |
| FO-02 | Active gateway failure | `shutdown CORE-SW01 (uplinks/SVIs)` | HSRP/STP/OSPF converge; outage recorded; SW01 preempts after restoration |
| FO-03 | Primary WAN (ISP-A) failure at HQ | `shutdown EDGE-RTR01 Gi0/0` | T1/T2 down, BGP via T3/T4, Internet via ISP-B; convergence time recorded (< 3 min, target < 60 s) |
| FO-04 | Primary WAN failure at a branch | `shutdown HANOI-RND-RTR01 Gi0/0` | Traffic moves to ISP-B path; outage recorded |
| FO-05 | Restoration and fail-back | `no shutdown the failed link/node` | Documented behaviour (pre-emption, route flap, timers) |
| FO-06 | Day-in-the-life test | `Host boots: DHCP -> ARP (gateway VIP) -> DNS -> ping/traceroute to remote site and Internet` | Each step succeeds in order (Kurose-Ross s.6.7 walk-through) |

`*` Da Nang uses VLANs 40-45 for IoT; HQ and Hanoi use VLAN 40 only.
