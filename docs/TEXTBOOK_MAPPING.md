# Textbook mapping - Kurose & Ross, *Computer Networking: A Top-Down Approach*, 8th edition (Pearson, 2020/2021)

> The book's real title is *Computer Networking: A Top-Down Approach* (not "Computer Networks"). Section numbers below were checked against the
> 8th-edition table of contents. Other editions number sections differently (for example NAT and IPv6 move one number) - re-check with your copy
> before quoting. Quote ideas and cite sections in the report; do not copy text.

## How to use
For every technology in the report: (1) say what principle the textbook explains, (2) say how your design applies it, (3) cite RFC/vendor documents for what the book does not cover.

| Assignment topic | Textbook section (8th ed.) | Principle to cite | Where it shows up in this project |
|---|---|---|---|
| Multi-homed enterprise, dual ISP | 1.3.3 A Network of Networks | customer/provider ISPs, multi-homing, peering | ISP-A + ISP-B design, no-transit policy |
| Bottleneck and throughput | 1.4.4 Throughput | end-to-end throughput = bottleneck link | 10/40 Gbps core vs. WAN rate in the QoS test |
| Delay, loss, traceroute | 1.4.2-1.4.3 | queuing delay, packet loss, traceroute | QoS proof, failover measurements, `traceroute` evidence |
| Layered troubleshooting | 1.5 Protocol layers | encapsulation, layer separation | test order in Step 10 |
| Attacks | 1.6 Networks under attack | sniffing, spoofing, DoS | DHCP snooping, DAI, port security, anti-spoofing ACL |
| DNS service | 2.4 DNS | resolver, authoritative data, caching, records | centralised DNS on HCMC-SRV01 |
| UDP voice, TCP control | 3.3, 3.5, 3.7 | UDP has no congestion control; TCP AIMD | why voice needs scheduling; BGP/SSH over TCP |
| Queuing and scheduling | 4.2.4, 4.2.5 | FIFO, priority queuing, round robin, WFQ | LLQ + class queues on WAN interfaces |
| IPv4 header, ToS/DS field, TTL | 4.3.1 | DS bits, TTL | DSCP marking, traceroute |
| Subnets, CIDR, aggregation, DHCP, relay | 4.3.2 IPv4 addressing | CIDR, longest-prefix match, route aggregation, DHCP DISCOVER/OFFER/REQUEST/ACK, relay agent | VLSM plan, one /16 per site, DHCP relay to HQ |
| NAT/PAT | 4.3.3 NAT | translation table, port numbers | PAT on edge routers (route-map per ISP) |
| IPv6 and transition | 4.3.4 IPv6 | 128-bit addresses, dual-stack, tunneling | dual-stack plan, no IPv6 NAT |
| SDN idea (SD-WAN link) | 4.4, 5.5 | match-plus-action, logically centralised control | conceptual basis of SD-WAN, automation node as "managing entity" |
| Middleboxes | 4.5 | NAT boxes, firewalls, load balancers | edge firewall/NAT discussion |
| Link-state routing | 5.2.1, 5.3 OSPF | Dijkstra, flooding, area 0, costs, protocol 89, authentication | site underlay design |
| BGP | 5.4.1-5.4.6 | eBGP/iBGP, AS-PATH, NEXT-HOP, local-pref, hot-potato, routing policy of a multi-homed stub | WAN overlay and ISP policy table |
| ICMP | 5.6 | echo, TTL-exceeded | ping/traceroute evidence |
| Network management | 5.7.1-5.7.3 | managing entity/agent, SNMP, NETCONF/YANG | Netmiko automation vs. model-driven management |
| ARP, Ethernet, switches | 6.4.1-6.4.3 | ARP tables, MAC learning, forwarding/filtering | L2 behaviour, DAI, port security |
| VLANs | 6.4.4 | port-based VLANs, 802.1Q trunk | VLAN plan and trunks |
| MPLS (carrier service) | 6.5.1 | label switching, VPN use | how ISP-B is modelled |
| Data-centre networks | 6.6.1-6.6.2 | tiered/leaf-spine, rich interconnection | spine-leaf EVPN-VXLAN (design only) |
| Whole-path walk-through | 6.7 A day in the life of a web page request | DHCP -> ARP -> DNS -> TCP/HTTP | structure of the end-to-end test |
| Wi-Fi | 7.3 (7.3.1 architecture) | BSS, AP, association | wireless design (WLC/CAPWAP not in the book) |
| IPsec and VPNs | 8.7.1-8.7.5 | ESP, tunnel mode, SA, SPI, IKE | IPsec tunnels T1-T5 |
| Firewalls | 8.9.1 | stateless filters (ACL), stateful filters, application gateways | ACLs vs. zone-based firewall |
| Wireless security, 802.1X | 8.8 | WPA2/3, EAP/authentication server | dynamic VLAN design (RADIUS) |

## Not in the textbook (cite these instead)
| Topic | Source |
|---|---|
| HSRP / VRRP | RFC 2281 (HSRP), RFC 5798 (VRRPv3) |
| STP / RSTP, LACP | IEEE 802.1D-2004 (RSTP), IEEE 802.1AX |
| VXLAN / EVPN | RFC 7348, RFC 7432, RFC 8365 |
| DiffServ (DSCP, EF, AF) | RFC 2474, 2475, 3246, 2597, 4594 |
| CAPWAP | RFC 5415 |
| Zero Trust | NIST SP 800-207 |
| BGP operations/security | RFC 7454 |
| Anti-spoofing | RFC 2827 (BCP 38) |
| 802.1X dynamic VLAN | RFC 3580, RFC 2868 |
| Netmiko / Ansible | official documentation |
