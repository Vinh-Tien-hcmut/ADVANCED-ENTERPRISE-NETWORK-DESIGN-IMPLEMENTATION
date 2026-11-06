# TVI reference design (agree on this BEFORE writing any configuration)

> Single source of truth for hostnames, addresses, routing policy, zones and QoS. `Diagrams/IP_Schema.xlsx`, `Automation/inventory.yaml`,
> the `.cfg` skeletons and the report all follow this file. If you change something here, change it everywhere.

## 1. Sites, naming and ASNs
Naming: `SITE-FUNCTION-TYPE##` (e.g. `HCMC-CORE-SW01`, `HANOI-RND-RTR01`, `DANANG-LOG-SW01`). **Rename if the instructor's similarity check worries you** - what matters is that every document uses the same names.

| Site | Site ID | AS (private, RFC 6996) | IPv4 supernet | IPv6 /48 |
|---|---|---|---|---|
| HCMC HQ | 1 | 65001 | 10.1.0.0/16 | 2001:db8:1::/48 |
| Hanoi R&D | 2 | 65002 | 10.2.0.0/16 | 2001:db8:2::/48 |
| Da Nang Logistics | 3 | 65003 | 10.3.0.0/16 | 2001:db8:3::/48 |
| ISP-A (broadband) | - | 64500 (documentation ASN, RFC 5398) | 203.0.113.0/24 (RFC 5737) | 2001:db8:a000::/48 |
| ISP-B (carrier WAN / MPLS service) | - | 64501 | 198.51.100.0/24 | 2001:db8:b000::/48 |

## 2. Devices
| Hostname | Role | Platform | Site | Management address | Reached via |
|---|---|---|---|---|---|
| HCMC-EDGE-RTR01 | edge-router | vIOS | HCMC HQ | 10.1.255.1 | Loopback0 |
| HCMC-EDGE-RTR02 | edge-router | vIOS | HCMC HQ | 10.1.255.2 | Loopback0 |
| HCMC-CORE-SW01 | core-switch | vIOS-L2 | HCMC HQ | 10.1.255.11 | Loopback0 |
| HCMC-CORE-SW02 | core-switch | vIOS-L2 | HCMC HQ | 10.1.255.12 | Loopback0 |
| HCMC-ACC-SW01 | access-switch | vIOS-L2 | HCMC HQ | 10.1.252.21 | SVI VLAN 99 |
| HCMC-ACC-SW02 | access-switch | vIOS-L2 | HCMC HQ | 10.1.252.22 | SVI VLAN 99 |
| HCMC-SRV01 | server | Linux | HCMC HQ | 10.1.160.10 | static (VLAN 90) |
| HCMC-AUTO01 | automation | Linux | HCMC HQ | 10.1.252.100 | static (VLAN 99) |
| HANOI-RND-RTR01 | branch-router | vIOS | Hanoi R&D Campus | 10.2.255.1 | Loopback0 |
| HANOI-RND-SW01 | branch-l3-switch | vIOS-L2 | Hanoi R&D Campus | 10.2.255.11 | Loopback0 |
| HANOI-RND-SW02 | branch-l3-switch | vIOS-L2 | Hanoi R&D Campus | 10.2.255.12 | Loopback0 |
| DANANG-LOG-RTR01 | branch-router | vIOS | Da Nang Logistics Hub | 10.3.255.1 | Loopback0 |
| DANANG-LOG-SW01 | branch-l3-switch | vIOS-L2 | Da Nang Logistics Hub | 10.3.255.11 | Loopback0 |
| ISPA-RTR01 | isp-sim | vIOS | ISP simulation | - | - |
| ISPB-RTR01 | isp-sim | vIOS | ISP simulation | - | - |

IOS nodes need about **10,240 MB** of RAM in total (see `LAB_BRINGUP.md`).

## 3. Links (generated from the design model)
| ID | Type | A (interface, address) | B (interface, address) | Network |
|---|---|---|---|---|
| H1 | routed | HCMC-EDGE-RTR01 Gi0/1 (10.1.254.1) | HCMC-CORE-SW01 Gi0/0 (10.1.254.2) | 10.1.254.0/30 |
| H2 | routed | HCMC-EDGE-RTR01 Gi0/2 (10.1.254.5) | HCMC-CORE-SW02 Gi0/0 (10.1.254.6) | 10.1.254.4/30 |
| H3 | routed | HCMC-EDGE-RTR02 Gi0/1 (10.1.254.9) | HCMC-CORE-SW01 Gi0/1 (10.1.254.10) | 10.1.254.8/30 |
| H4 | routed | HCMC-EDGE-RTR02 Gi0/2 (10.1.254.13) | HCMC-CORE-SW02 Gi0/1 (10.1.254.14) | 10.1.254.12/30 |
| H5 | routed | HCMC-EDGE-RTR01 Gi0/3 (10.1.254.17) | HCMC-EDGE-RTR02 Gi0/3 (10.1.254.18) | 10.1.254.16/30 |
| N1 | routed | HANOI-RND-RTR01 Gi0/2 (10.2.254.1) | HANOI-RND-SW01 Gi0/0 (10.2.254.2) | 10.2.254.0/30 |
| N2 | routed | HANOI-RND-RTR01 Gi0/3 (10.2.254.5) | HANOI-RND-SW02 Gi0/0 (10.2.254.6) | 10.2.254.4/30 |
| D1 | routed | DANANG-LOG-RTR01 Gi0/2 (10.3.254.1) | DANANG-LOG-SW01 Gi0/0 (10.3.254.2) | 10.3.254.0/30 |
| W1 | wan | HCMC-EDGE-RTR01 Gi0/0 (203.0.113.2) | ISPA-RTR01 Gi0/0 (203.0.113.1) | 203.0.113.0/30 |
| W2 | wan | HANOI-RND-RTR01 Gi0/0 (203.0.113.6) | ISPA-RTR01 Gi0/1 (203.0.113.5) | 203.0.113.4/30 |
| W3 | wan | DANANG-LOG-RTR01 Gi0/0 (203.0.113.10) | ISPA-RTR01 Gi0/2 (203.0.113.9) | 203.0.113.8/30 |
| W4 | wan | HCMC-EDGE-RTR02 Gi0/0 (198.51.100.2) | ISPB-RTR01 Gi0/0 (198.51.100.1) | 198.51.100.0/30 |
| W5 | wan | HANOI-RND-RTR01 Gi0/1 (198.51.100.6) | ISPB-RTR01 Gi0/1 (198.51.100.5) | 198.51.100.4/30 |
| W6 | wan | DANANG-LOG-RTR01 Gi0/1 (198.51.100.10) | ISPB-RTR01 Gi0/2 (198.51.100.9) | 198.51.100.8/30 |
| W7 | wan | ISPA-RTR01 Gi0/3 (192.0.2.253) | ISPB-RTR01 Gi0/3 (192.0.2.254) | 192.0.2.252/30 |
| X-HCM | VLAN 900 over Po1 | HCMC-CORE-SW01 (10.1.254.21) | HCMC-CORE-SW02 (10.1.254.22) | 10.1.254.20/30 |
| X-HAN | VLAN 900 over Po1 | HANOI-RND-SW01 (10.2.254.9) | HANOI-RND-SW02 (10.2.254.10) | 10.2.254.8/30 |
| T1 | tunnel (primary, via ISP-A) | HCMC-EDGE-RTR01 Tunnel1 (10.0.1.1) | HANOI-RND-RTR01 Tunnel1 (10.0.1.2) | 10.0.1.0/30 |
| T2 | tunnel (primary, via ISP-A) | HCMC-EDGE-RTR01 Tunnel2 (10.0.1.5) | DANANG-LOG-RTR01 Tunnel1 (10.0.1.6) | 10.0.1.4/30 |
| T3 | tunnel (backup, via ISP-B) | HCMC-EDGE-RTR02 Tunnel1 (10.0.1.9) | HANOI-RND-RTR01 Tunnel2 (10.0.1.10) | 10.0.1.8/30 |
| T4 | tunnel (backup, via ISP-B) | HCMC-EDGE-RTR02 Tunnel2 (10.0.1.13) | DANANG-LOG-RTR01 Tunnel2 (10.0.1.14) | 10.0.1.12/30 |
| T5 | tunnel (optional, via ISP-A) | HANOI-RND-RTR01 Tunnel3 (10.0.1.17) | DANANG-LOG-RTR01 Tunnel3 (10.0.1.18) | 10.0.1.16/30 |

Lab "public" addresses use RFC 5737 documentation space. The simulated Internet is `192.0.2.0/24` (ISP loopbacks `192.0.2.80` and `192.0.2.53`).

## 4. Address plan
Every site /16 uses the **same offsets** so one summary route per site is enough:

| Offset | Block | Purpose | VLAN(s) |
|---|---|---|---|
| x.x.0.0/18 | 4 x /20 | Corporate users | 10, 20, 30, 60 |
| x.x.64.0/18 | 8 x /21 | IoT / OT | 40-47 |
| x.x.128.0/20 | | Guest | 50 |
| x.x.144.0/20 | | Voice | 80 |
| x.x.160.0/20 | | Servers | 90 |
| x.x.176.0/20 | | Wireless infrastructure | 70 |
| x.x.192.0/18 | | Reserved (DMZ, cloud connect, growth) | - |
| x.x.252.0/24 | | Management | 99 |
| x.x.254.0/24 | | Routed /30 links | - |
| x.x.255.0/24 | | Loopbacks /32 | - |

Sizing rule: *smallest prefix whose usable hosts >= 1.25 x today's hosts*; every subnet sits at the start of its reserved block, so it can widen without renumbering. VLSM allocation, DHCP ranges and capacity checks are in `Diagrams/IP_Schema.xlsx`.

| Site | VLAN | Name | Zone | Subnet | Gateway / VIP | Hosts today | Util |
|---|---|---|---|---|---|---|---|
| HCMC | 10 | EXEC_FINANCE | CORP-SECURE | 10.1.0.0/22 | 10.1.0.1 | 750 | 73% |
| HCMC | 20 | RND_ENGINEERING | CORP | 10.1.16.0/23 | 10.1.16.1 | 400 | 78% |
| HCMC | 30 | LOGISTICS_OPS | CORP | 10.1.32.0/23 | 10.1.32.1 | 250 | 49% |
| HCMC | 60 | CORP_STAFF | CORP | 10.1.48.0/21 | 10.1.48.1 | 1,600 | 78% |
| HCMC | 40 | IOT_BUILDING | IOT | 10.1.64.0/21 | 10.1.64.1 | 1,500 | 73% |
| HCMC | 50 | GUEST | GUEST | 10.1.128.0/23 | 10.1.128.1 | 300 | 59% |
| HCMC | 80 | VOICE | VOICE | 10.1.144.0/21 | 10.1.144.1 | 1,200 | 59% |
| HCMC | 90 | SERVERS | SERVERS | 10.1.160.0/24 | 10.1.160.1 | 200 | 79% |
| HCMC | 70 | WLAN_INFRA | MGMT | 10.1.176.0/23 | 10.1.176.1 | 300 | 59% |
| HCMC | 99 | MANAGEMENT | MGMT | 10.1.252.0/25 | 10.1.252.1 | 60 | 48% |
| HANOI | 10 | EXEC_FINANCE | CORP-SECURE | 10.2.0.0/25 | 10.2.0.1 | 100 | 79% |
| HANOI | 20 | RND_ENGINEERING | CORP | 10.2.16.0/21 | 10.2.16.1 | 1,500 | 73% |
| HANOI | 30 | LOGISTICS_OPS | CORP | 10.2.32.0/25 | 10.2.32.1 | 50 | 40% |
| HANOI | 60 | CORP_STAFF | CORP | 10.2.48.0/22 | 10.2.48.1 | 600 | 59% |
| HANOI | 40 | IOT_LAB | IOT | 10.2.64.0/21 | 10.2.64.1 | 1,000 | 49% |
| HANOI | 50 | GUEST | GUEST | 10.2.128.0/24 | 10.2.128.1 | 200 | 79% |
| HANOI | 80 | VOICE | VOICE | 10.2.144.0/21 | 10.2.144.1 | 1,000 | 49% |
| HANOI | 90 | SERVERS | SERVERS | 10.2.160.0/22 | 10.2.160.1 | 500 | 49% |
| HANOI | 70 | WLAN_INFRA | MGMT | 10.2.176.0/24 | 10.2.176.1 | 200 | 79% |
| HANOI | 99 | MANAGEMENT | MGMT | 10.2.252.0/26 | 10.2.252.1 | 30 | 48% |
| DANANG | 10 | EXEC_FINANCE | CORP-SECURE | 10.3.0.0/27 | 10.3.0.1 | 20 | 67% |
| DANANG | 20 | RND_ENGINEERING | CORP | 10.3.16.0/26 | 10.3.16.1 | 30 | 48% |
| DANANG | 30 | LOGISTICS_OPS | CORP | 10.3.32.0/22 | 10.3.32.1 | 620 | 61% |
| DANANG | 60 | CORP_STAFF | CORP | 10.3.48.0/25 | 10.3.48.1 | 80 | 63% |
| DANANG | 40 | IOT_TRACKING | IOT | 10.3.64.0/21 | 10.3.64.1 | 1,500 | 73% |
| DANANG | 41 | IOT_AGV | IOT | 10.3.104.0/22 | 10.3.104.1 | 600 | 59% |
| DANANG | 42 | IOT_SCANNER | IOT | 10.3.72.0/21 | 10.3.72.1 | 1,400 | 68% |
| DANANG | 43 | IOT_SENSOR_A | IOT | 10.3.80.0/21 | 10.3.80.1 | 1,600 | 78% |
| DANANG | 44 | IOT_SENSOR_B | IOT | 10.3.88.0/21 | 10.3.88.1 | 1,500 | 73% |
| DANANG | 45 | IOT_CAMERA | IOT | 10.3.96.0/21 | 10.3.96.1 | 1,400 | 68% |
| DANANG | 50 | GUEST | GUEST | 10.3.128.0/25 | 10.3.128.1 | 80 | 63% |
| DANANG | 80 | VOICE | VOICE | 10.3.144.0/22 | 10.3.144.1 | 500 | 49% |
| DANANG | 90 | SERVERS | SERVERS | 10.3.160.0/26 | 10.3.160.1 | 40 | 65% |
| DANANG | 70 | WLAN_INFRA | MGMT | 10.3.176.0/24 | 10.3.176.1 | 150 | 59% |
| DANANG | 99 | MANAGEMENT | MGMT | 10.3.252.0/27 | 10.3.252.1 | 20 | 67% |

IPv6: `2001:db8:<site>:<vlan>::/64` (VLAN digits as hex), links `:fe::/64` split into /127 (RFC 6164), loopbacks `:ff::/64`.

## 5. Layer 2 and first hop
- Rapid PVST+. `CORE-SW01` = root primary and HSRP active (priority 110, preempt); `CORE-SW02` = root secondary and standby (100). Same at Hanoi (`SW01`/`SW02`).
- HSRP v2, group number = VLAN ID, VIP = first host of the subnet, `.2` = SW01, `.3` = SW02. Da Nang has one L3 switch (documented limitation).
- LACP `Po1` between the two switches of a site; VLAN 900 (`CORE_TRANSIT`) gives them an L3 adjacency. Native VLAN 998 on trunks, unused ports in VLAN 999 + shutdown.
- DHCP + DNS + NTP + syslog on `HCMC-SRV01` (10.1.160.10); every other SVI uses `ip helper-address` to it.

## 6. Routing
**Underlay (inside a site):** OSPFv2 + OSPFv3, process 1, area 0, point-to-point on /30 links, passive on user SVIs, reference bandwidth 100000, edges originate a default route (HQ: RTR01 metric 10, RTR02 metric 20).

**Overlay / WAN:** eBGP everywhere between different ASNs, iBGP between the two HQ edges.

| Session | Over | Local-pref | Accept | Advertise |
|---|---|---|---|---|
| Site <-> ISP-A | ISP-A link | 200 | default route only | nothing (no private prefixes, no transit) |
| Site <-> ISP-B | ISP-B link | 100 | default route only | nothing |
| HQ <-> branch (T1, T2) | IPsec/GRE via ISP-A | 200 | branch aggregate | own + other branch aggregate |
| HQ <-> branch (T3, T4) | IPsec/GRE via ISP-B | 100 | branch aggregate | same |
| Hanoi <-> Da Nang (T5, optional) | IPsec/GRE via ISP-A | 250 | peer branch aggregate only | own aggregate only |
| EDGE-RTR01 <-> EDGE-RTR02 | Loopback0 | - | everything (next-hop-self) | everything |

Timers: BGP keepalive 3 / hold 9 (đã chọn để failover nhanh trong demo; mặc định 60/180 quá chậm); OSPF hello 1 / dead 3 on p2p links (EVE-NG does not signal a down link to the peer, so protocol timers decide the failover time).

## 7. Zones and policy matrix (Step 7)
The table below is the initial design. Member 3's exact service exceptions, server
reply paths, same-business-VLAN inter-site access and implementation limitations
are specified in [SECURITY_POLICY.md](SECURITY_POLICY.md) and
`Automation/security_model.yaml`. IPv6 Internet is currently closed; HTTPS and
SNMP are disabled until separately deployed securely. Use that detailed policy
when evaluating the generated overlays.

| From \ To | CORP-SECURE (10) | CORP (20/30/60) | SERVERS (90) | VOICE (80) | IOT (40-45) | GUEST (50) | MGMT (99/70) | Internet |
|---|---|---|---|---|---|---|---|---|
| CORP-SECURE | permit | deny | permit | deny | deny | deny | deny | permit (NAT) |
| CORP | deny | permit (same VLAN only) | permit (apps) | deny | deny | deny | deny | permit (NAT) |
| SERVERS | deny | replies only | permit | deny | replies only | deny | deny | updates only |
| VOICE | deny | deny | voice platform only | permit | deny | deny | deny | deny |
| IOT | deny | deny | IoT platform ports | deny | same VLAN | deny | deny | deny (or vendor cloud) |
| GUEST | deny | deny | DHCP + DNS only | deny | deny | same VLAN | deny | **permit (NAT)** |
| MGMT (automation host) | - | - | permit | - | - | - | permit (SSH, HTTPS, SNMPv3) | permit |
| Internet | deny | deny | deny | deny | deny | deny | deny | - (stateful replies only) |

Rules: ACL order = specific permits first, then an explicit `deny ... log`. Management access to VTY only from `10.1.252.100`. IPv6 is protected by the same ACLs/ZBF (no NAT for IPv6).

## 8. QoS classes (Step 8)
| Class | DSCP | CoS | WAN treatment |
|---|---|---|---|
| Voice | EF (46) | 5 | strict priority (LLQ), policed <= 30% |
| Video | AF31 (26) | 4 | bandwidth guarantee (~20%) |
| Signalling | CS3 (24) | 3 | small guarantee (~5%) |
| Critical data | AF21 (18) | 2 | guarantee (~20%) |
| Network control | CS6 (48) | 6 | router self-traffic protected |
| Scavenger (guest/bulk) | CS1 (8) | 1 | <= 5% |
| Default | DF (0) | 0 | fair-queue |

Marking at the router LAN interfaces (trust boundary), shaping + queuing on every WAN/tunnel egress.

Member 3 implementation refinement: one hierarchical shaper on each **physical WAN
egress**, with `qos pre-classify` on GRE tunnels, avoiding double shaping. Only
voice/video are automatically marked; the other DSCP classes are reserved.
CoS remains a design mapping on the vIOS-L2 platform. See the runbook for exact
traffic signatures and the 10 Mbps lab bottleneck.

## 9. Automation inputs
`Automation/inventory.yaml` (hosts, IPs, device_type, port), `Automation/payload.yaml` (baseline + VLANs 10/20/30/99), credentials from `TVI_SSH_USER` / `TVI_SSH_PASS`.

## 10. Scope tiers (state this honestly in the report)
| Tier | What | Evidence |
|---|---|---|
| **A - required for the 10 steps** | VLAN/trunk/LACP/RSTP, HSRP, DHCP relay + DNS, OSPF, eBGP to ISPs, IPsec tunnels T1-T4 + eBGP, NAT/PAT, ACL isolation, DHCP snooping/DAI/port security, QoS with proof, automation script, end-to-end + failover tests | tested in the lab |
| **B - stretch** | OSPFv3 + IPv6 inter-site (MP-BGP), T5 branch-to-branch tunnel, ZBF on all edges, IP SLA/tracking, script thread pool + evidence collector | tested if time allows |
| **C - design-only** | Spine-leaf EVPN-VXLAN data-centre fabric, WLC/CAPWAP and Wi-Fi 6/7, ZTNA/SASE, SD-WAN controller | explained and justified, **never presented as tested** |

## 11. Simplifications you must mention
- vIOS/vIOS-L2 cannot run EVPN-VXLAN -> IPsec/GRE overlay instead; EVPN-VXLAN is documented as the data-centre design.
- ISP-B models an MPLS carrier service only as an eBGP adjacency (what a customer edge sees); no MPLS configuration.
- Da Nang has one L3 switch and one router (single points of failure, listed in Limitations).
- Lab "public" addressing and ASNs are documentation values; production needs an RIR/NIR (VNNIC) allocation.
