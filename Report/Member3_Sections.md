# Member 3 – Security, QoS, Automation and Verification

This chapter is report source for integration into the team's final PDF. Device
overlays and software are implemented in the repository; network behavior remains
unverified until the team runs the EVE-NG lab and records evidence. Replace the
results placeholders with measured outputs before submission.

## Security rationale and implementation

TVI's corporate applications, finance users, guests and large IoT estate have
different access needs. A compromised sensor must not inherit the permissions of
an administrator. The design therefore places enforcement at every Layer 3 user
gateway, including redundant gateways, and at each Internet edge.

The policy matrix is maintained in `docs/SECURITY_POLICY.md`. Guest users receive
DHCP and DNS service but cannot reach private corporate networks. IoT VLANs may
reach only the declared HTTPS/MQTT TLS endpoint plus infrastructure services.
Finance HTTPS is available to VLAN 10; ordinary corporate VLANs use a separate
application endpoint. Inter-site traffic within the same business VLAN remains
permitted. IPv4 and IPv6 ingress ACLs enforce equivalent application boundaries.

Kurose and Ross §8.9.1 explains why rule order and firewall placement matter.
Specific service permits precede private-network denials and an explicit logged
final deny. TCP established checks in an ACL are stateless flag checks; they do
not establish that the router observed a handshake. This distinction matters for
server reply rules. The edge uses stateful zone inspection for TCP, UDP and ICMP
Internet sessions, while unsolicited outside-to-inside sessions are dropped.

PAT follows §4.3.3: the edge maps inside address/port tuples to its WAN address.
Route-map interface matching selects the correct public interface under dual-ISP
routing, and private inter-site destinations are excluded from translation.
NAT is not treated as a replacement for packet filtering. Explicit self-zone
exceptions preserve ISP eBGP and IKE/ESP from known peers. Plain GRE is not exposed
on the underlay because GRE is transported inside IPsec.

DHCP snooping rejects rogue DHCP server replies at untrusted host ports. Dynamic
ARP Inspection checks ARP against learned DHCP bindings, addressing the lack of
authentication in basic ARP (§6.4.1). Static service/management VLANs are excluded
until validated static bindings or ARP ACLs are supplied. Host ports use sticky
MAC learning with a maximum of two addresses and restrict mode; the third MAC
generates a violation without disabling service to already authorized MACs.

Management uses SSHv2, local AAA and an IPv4/IPv6 VTY allowlist for HCMC-AUTO01.
Passwords and private material are provisioned outside Git. HTTP, HTTPS and SNMP
are disabled in this implementation. If telemetry is added, it must use SNMPv3
authPriv and a dedicated source restriction; no active SNMPv3 service is claimed.

## QoS rationale and implementation

Kurose and Ross §4.2.4–4.2.5 distinguishes queueing delay from transmission delay
and compares FIFO, priority scheduling and fair queueing. Increasing the core
capacity alone cannot remove queueing at a slower WAN bottleneck. TVI therefore
classifies latency-sensitive voice separately from video and bulk traffic.

The router marks modeled RTP-like UDP from Voice VLAN 80 as EF (46) and modeled
video from Engineering VLAN 20 as AF31 (26). Both address families have matching
criteria. Other LAN-originated traffic is reset to default DSCP, preventing a guest
from obtaining priority solely by setting its own IP header. Source/port matching
is a lab traffic classifier, not cryptographic proof of application identity.

A 10 Mbps parent shaper creates a reproducible bottleneck. Its child policy gives
voice a 30% low-latency queue and video a 20% bandwidth guarantee, with reserved
classes for signalling, critical data, control and bulk traffic. The remaining
class uses fair queueing. The priority allowance constrains voice under congestion
so other classes are not indefinitely starved. DSCP/CoS mapping follows RFC 3246
and RFC 2597; CoS 5/4 remains a design mapping because the lab switch image does
not provide the assumed hardware MLS QoS functions.

The physical WAN carries the shaper; GRE tunnels enable pre-classification without
an additional competing shaper. Encapsulation behavior must be checked by observing
outer ESP DSCP and physical egress counters. Compare an uncongested baseline with
simultaneous voice, video and bulk traffic, recording offered rate, throughput,
loss, jitter and class drops. Do not claim zero voice loss when voice itself
exceeds the configured priority allowance.

## Automation architecture and workflow

The Python application is a managing entity in the sense of §5.7.1: it interacts
with managed devices over authenticated SSH. Inventory records externalize device
names, management IP addresses, drivers, ports and roles. The desired baseline and
VLAN names are stored separately in a validated YAML payload. Credentials come
from environment variables or a hidden prompt and are excluded from logs/repr.

```mermaid
sequenceDiagram
    participant User as Operator
    participant App as Python manager
    participant IOS as Managed IOS device
    User->>App: Validated inventory + desired payload
    App->>IOS: SSH with known_hosts verification
    App->>IOS: show running-config / show ip interface brief
    App->>App: Private timestamped before backup
    App->>IOS: show vlan brief on switches only
    App->>App: Compute baseline and VLAN delta
    alt Dry-run or already compliant
        App->>App: DRY_RUN or SKIPPED; no config/save
    else Changes required
        App->>IOS: Send missing commands; reject IOS errors
        App->>IOS: Read back and verify desired state
        App->>IOS: Save startup only after verification
    end
    App->>App: After backup and per-device log/summary
    App->>IOS: Disconnect, including failure paths
```

The planner normalizes IOS domain/logging aliases, understands the omitted default
logging level and compares complete banner text. VLAN IDs and names are both
checked. A second run must produce an empty plan. Authentication, connection/read
timeout and other failures are isolated per device; failed credentials are not
retried repeatedly. Before/after captures contain both required show commands.
Failed changes are not automatically rolled back; their running configuration may
be partial, and the application attempts an additional failure capture.

CLI text parsing is sensitive to image-specific formatting and cannot offer an
atomic configuration transaction. NETCONF/YANG (§5.7.3) would provide structured
data and stronger configuration mechanisms where supported. The chosen Netmiko
approach remains practical for the group's vIOS images, with readback verification
and explicit limitations rather than assuming model-driven features exist.

## Challenges, evidence and limitations

The main integration risks are ACL rule order, forgotten reply paths, IPv6 bypass,
static-host DAI behavior and firewall rules that accidentally remove BGP/IPsec.
The implementation supplies explicit infrastructure replies and peer exceptions,
protects both SVI address families and separates static VLANs from dynamic binding
validation. The runbook requires console access and validation before startup save.

The master verification matrix covers L2, FHRP/DHCP, OSPF, BGP/IPsec, NAT, isolation,
hardening, QoS, automation and failover. Member 3's supplemental matrix adds test
preconditions, expected outcomes, actual/status placeholders and evidence paths.
Offline tests cover input rejection, idempotency, dry-run, backups, failed
verification, error isolation, secret-safe logs, strict host keys, policy boundaries
and a single-line docstring for every function. These are software checks only.

Actual network results: **NOT_RUN**. Insert image versions, console outputs,
packet captures and measured outage/jitter/loss before converting this chapter
into a final report. In particular, verify both redundant gateway paths, routing
restoration and dual-ISP PAT behavior instead of deriving performance from timers.

Known limits: same-VLAN traffic bypasses SVI ACLs; DAI does not secure IPv6 neighbor
discovery; reply ACLs are stateless; IPv6 Internet is explicitly blocked pending
validated ISP routing/firewall support; optional direct branch Tunnel3 is not
enabled. EVPN-VXLAN, WLC, ZTNA/SASE and a full SD-WAN controller remain design-only.
Da Nang redundancy and the rest of the team's routing/L2 deployment retain the
limitations recorded in the reference design. No lab-verified 99.99% availability
or physical 10/40 Gbps throughput is claimed from this virtual implementation.

## References

1. Kurose, J. F. and Ross, K. W., *Computer Networking: A Top-Down Approach*, 8th ed., §§4.2.4–4.2.5, 4.3.3, 5.7, 6.4.1 and 8.9.1, supplied course copy.
2. Cisco, [Zone-Based Policy Firewalls, IOS 15M&T](https://www.cisco.com/c/en/us/td/docs/ios-xml/ios/sec_data_zbf/configuration/15-mt/sec-data-zbf-15-mt-book/sec-zone-pol-fw.html).
3. Cisco, [Dynamic ARP Inspection](https://www.cisco.com/c/en/us/td/docs/switches/lan/catalyst9600/software/release/17-4/configuration_guide/sec/b_174_sec_9600_cg/configuring_dynamic_arp_inspection.pdf).
4. Netmiko, [API documentation](https://ktbyers.github.io/netmiko/docs/netmiko/).
5. RFC 3246 (EF), RFC 2597 (AF), RFC 3550 (interarrival jitter estimator).
