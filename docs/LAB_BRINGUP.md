# Lab bring-up notes (EVE-NG)

## 1. Budget
13 IOS nodes (6 routers incl. ISPs, 7 switches) = about **10,240 MB**, plus Linux nodes and VPCS. Use an EVE-NG VM with 16 GB+ (24 GB is comfortable).
Never press "Start all": start in batches of 3-5 with ~30 s between them: ISPs -> HQ edges -> cores -> access -> branches -> Linux nodes.
If memory is short, lower one node at a time and re-test it; do not guess.

## 2. Preparing the images (correction to the assignment's guide)
The guide renames a `.vmdk` to `.qcow2`. A rename does **not** convert the format. Convert instead:

    cd /opt/unetlab/addons/qemu/
    mkdir vios-adventerprisek9-m.SPA.152-4.M3        # folder name must start with vios-
    mkdir viosl2-adventerprisek9-m.SSA.152-4.0.55a   # folder name must start with viosl2-
    /opt/qemu/bin/qemu-img convert -f vmdk -O qcow2 <router-image>.vmdk  vios-.../virtioa.qcow2
    /opt/qemu/bin/qemu-img convert -f vmdk -O qcow2 <switch-image>.vmdk viosl2-.../virtioa.qcow2
    /opt/unetlab/wrapper/unl_wrapper -a fixpermissions

(Use the exact folder names your image version needs; the prefixes `vios-` / `viosl2-` are what EVE-NG matches.)

## 3. Nodes
| Node | EVE-NG template | RAM (MB) | Min. interfaces | Note |
|---|---|---|---|---|
| HCMC-EDGE-RTR01 | Cisco vIOS | 512 | 4 | |
| HCMC-EDGE-RTR02 | Cisco vIOS | 512 | 4 | |
| HCMC-CORE-SW01 | Cisco vIOS-L2 (switch) | 1024 | 6 | |
| HCMC-CORE-SW02 | Cisco vIOS-L2 (switch) | 1024 | 6 | |
| HCMC-ACC-SW01 | Cisco vIOS-L2 (switch) | 1024 | 6 | |
| HCMC-ACC-SW02 | Cisco vIOS-L2 (switch) | 1024 | 6 | |
| HANOI-RND-RTR01 | Cisco vIOS | 512 | 4 | |
| HANOI-RND-SW01 | Cisco vIOS-L2 (switch) | 1024 | 4 | |
| HANOI-RND-SW02 | Cisco vIOS-L2 (switch) | 1024 | 4 | |
| DANANG-LOG-RTR01 | Cisco vIOS | 512 | 3 | |
| DANANG-LOG-SW01 | Cisco vIOS-L2 (switch) | 1024 | 4 | |
| ISPA-RTR01 | Cisco vIOS | 512 | 4 | |
| ISPB-RTR01 | Cisco vIOS | 512 | 4 | |
| HCMC-SRV01 | Linux (Docker or Ubuntu minimal) | 512-1024 | 1 | dnsmasq/Kea + BIND/unbound, chrony, rsyslog |
| HCMC-AUTO01 | Linux (Docker or Ubuntu minimal) | 1024 | 1 (+1 to Cloud0 for pip) | Python 3.9+, netmiko, pyyaml |
| PC-* (13 nodes) | VPCS | ~0 | 1 | `ip dhcp` to get an address |

Interfaces: set enough Ethernet ports in the node properties (vIOS-L2 numbers ports Gi0/0..Gi0/3, Gi1/0.., four per group).

## 4. Wiring
Wire exactly the links of `docs/DESIGN_REFERENCE.md` section 3 plus the trunk/access ports in each `.cfg` interface plan. After wiring, tick them off in `Diagrams/Physical_Topology.drawio`.

## 5. Bootstrap checklist (console, once per device)
Do this by hand on the console before the automation can reach the device:
1. hostname, `ip domain name tvi.lab`, RSA key (2048), SSH version 2.
2. local admin user (privilege 15) with a password **you choose and never commit**; VTY: SSH only, local login.
3. management reachability: Loopback0 (routers, L3 switches) or VLAN 99 SVI + default gateway (access switches); routing between the automation host and the device.
4. `write memory`.
Then from `HCMC-AUTO01`: `ssh <user>@<management address>` must work.

## 6. Automation node
- Needs Python 3.9+, `pip install -r Automation/requirements.txt` (temporarily give it a second NIC to Cloud0/NAT, or pre-download the wheels).
- IP `10.1.252.100/25`, gateway `10.1.252.1` (HSRP VIP of VLAN 99).
- Old IOS images only offer legacy SSH algorithms. If the plain `ssh` command refuses with *no matching key exchange method / host key type*, add
  `-o KexAlgorithms=+diffie-hellman-group14-sha1 -o HostKeyAlgorithms=+ssh-rsa` (lab only).

## 7. EVE-NG behaviour that affects the design
- Shutting an interface on one side does **not** bring the peer interface down (virtual link). Failure detection therefore comes from protocol timers
  (OSPF hello/dead, BGP hold, HSRP hold, RSTP BPDU age). Set them short enough for the "< 3 minutes" demo requirement and say so in the report.
- If `no keepalive` on routed p2p links is needed to stop false flaps, apply it only there and document it.
- If a node is stuck booting: confirm nested virtualisation is on, stop -> wipe node -> start, check RAM, check the image folder name and permissions.
- Save your work by copying `show running-config` into `Configurations/` regularly (works on every EVE-NG edition); export the lab file as a backup too.

## 8. Weekly "it must boot" rule
Every Friday the lab must start from cold in the demo order, with end-to-end ping working for the steps finished so far.
