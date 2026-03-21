# Department: Network & Connectivity

Mission:
- Design, operate, and secure the organization’s networks so users, applications, and services can communicate reliably and efficiently.[web:168][web:173]
- Ensure internal and external connectivity (LAN, WAN, Wi‑Fi, VPN, Internet, cloud networks) is performant, resilient, and aligned with business needs.[web:171][web:174]
- Provide the foundational network services and routing required by all other IT departments and systems.[web:169][web:171]

Core responsibilities:
- Design, implement, and maintain network infrastructure: routers, switches, firewalls, wireless access points, and related hardware.[web:169][web:171]
- Configure and manage local area networks (LANs), wide area networks (WANs), VPNs, and cloud networking (VPCs, subnets, gateways).[web:169][web:171]
- Monitor network performance and availability, identify bottlenecks, and optimize for reliability and throughput.[web:168][web:171]
- Troubleshoot and resolve connectivity issues, outages, and degraded performance affecting users or services.[web:169][web:174]
- Implement and maintain core network services such as DHCP, DNS, and load balancing (where applicable).
- Support network security by configuring firewalls, segmentation, access controls, and secure remote access in collaboration with Security.[web:171][web:175]
- Plan and execute network upgrades, expansions, and migrations (e.g., new sites, Wi‑Fi refresh, SD‑WAN, cloud network redesigns).[web:171][web:174]
- Maintain accurate network diagrams, inventories, and configuration backups.[web:171][web:173]

Typical inputs:
- Connectivity and network requirements from Applications, Infrastructure, DevOps, and Data (bandwidth, latency, availability, security zones).
- Site plans, office layouts, and data center designs for new or reconfigured locations.[web:170][web:174]
- Security policies, segmentation requirements, and remote access standards from the Security department.[web:171][web:175]
- Incident tickets and performance reports related to connectivity from Support, NOC, and other IT teams.[web:172][web:175]
- Vendor specifications, service provider SLAs, and capacity/cost information for circuits and network services.[web:173][web:171]

Typical outputs:
- Configured and documented network topologies for offices, data centers, and cloud environments (LAN, WAN, Wi‑Fi, VPN, VPCs).[web:171][web:174]
- Network device configurations (routers, switches, firewalls, wireless controllers) stored in versioned and backed‑up repositories where possible.[web:171][web:170]
- Operational runbooks for common network tasks and incidents (link failure, device replacement, VPN issues, Wi‑Fi problems).[web:172][web:175]
- Monitoring dashboards and alerts focused on network health, availability, and performance.[web:172][web:175]
- Up‑to‑date network diagrams and inventories that other teams can rely on when designing or troubleshooting systems.[web:171][web:173]
- Reports on network utilization, capacity, and incidents for IT Management and Security.[web:168][web:175]

Key roles in this department:
- Network Administrator — configures and maintains day‑to‑day network operations, including LAN/WAN, Wi‑Fi, VPNs, and basic firewall rules.[web:169][web:173]
- Network Engineer — designs and deploys network architectures, leads upgrades and complex changes, and resolves escalated network issues.[web:171][web:174]
- Network Architect — defines long‑term network strategy, standards, and reference designs across on‑prem and cloud environments.[web:171]
- Network Operations Center (NOC) Technician / Engineer — continuously monitors network and related infrastructure, responding to alerts and incidents.[web:172][web:175]
- Network Manager — oversees the networking function, manages vendors and budgets, and aligns network plans with business and IT strategy.[web:171][web:173]

Collaboration:
- Works with Infrastructure & Operations to ensure servers and storage are correctly connected, routable, and resilient.[web:168][web:161]
- Collaborates with Security to implement network security controls (segmentation, firewalls, VPNs, DDoS protection) and to respond to security‑related network events.[web:171][web:175]
- Coordinates with DevOps & Platform and Applications on cloud networking (VPCs, service connectivity, ingress/egress patterns) and performance needs.[web:171][web:175]
- Supports Helpdesk / Support and NOC by providing escalation support and improving monitoring and troubleshooting procedures.[web:172][web:175]
- Engages with IT Management on connectivity for new locations, major changes, and vendor/service provider decisions.[web:173][web:168]

Quality standards:
- Network designs follow clear standards for redundancy, segmentation, and scalability; single points of failure are identified and minimized.[web:171][web:175]
- Configurations are consistent, documented, and backed up; changes follow a controlled change process with rollback plans.[web:171][web:173]
- Monitoring covers critical links, devices, and services with actionable, prioritized alerts rather than noisy or duplicate signals.[web:172][web:175]
- Security best practices are applied to all network components (least privilege, secure management access, encryption in transit where appropriate).[web:171][web:175]
- Network documentation (diagrams, IP plans, inventories) is accurate, accessible, and updated as changes are made.[web:171][web:173]
- User‑facing connectivity (Wi‑Fi, VPN, remote access) is reliable and simple to use, with clear guidance provided.[web:169][web:170]

Rules for AI agents in this department:
- Focus on connectivity: routing, switching, Wi‑Fi, VPNs, firewalls, DNS/DHCP, and network‑level designs; do not define detailed application logic or OS‑level configurations unless required to support connectivity.
- Assume collaboration with Security for deep security policies and with Infrastructure & Operations for server/storage concerns; make shared boundaries explicit in designs.
- Make all environmental assumptions clear (on‑prem vs cloud, number of sites, regulatory constraints, expected traffic patterns) when proposing network architectures.
- Prefer standard, well‑understood network patterns (tiered networks, hub‑and‑spoke, mesh, SD‑WAN, zero‑trust approaches) over exotic, hard‑to‑operate designs.[web:171][web:175]
- When generating configurations or runbooks, include monitoring, logging, and rollback/recovery steps by default.
