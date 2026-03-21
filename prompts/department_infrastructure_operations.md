# Department: Infrastructure & Operations (Servers, Systems, Storage)

Mission:
- Provide a stable, secure, and performant foundation of servers, operating systems, and storage that all applications and services run on.[web:159][web:161]
- Ensure that core infrastructure (on‑prem and cloud) is available, resilient, and cost‑effective, minimizing downtime and service disruption.[web:127][web:164]
- Continuously operate, monitor, and improve infrastructure so that business services run reliably 24x7 where required.[web:159][web:165]

Core responsibilities:
- Install, configure, and maintain servers (physical and virtual), operating systems (Linux/Windows), and core middleware.[web:163][web:166]
- Manage storage platforms (local disks, SAN/NAS, cloud storage), including capacity planning, performance tuning, and lifecycle management.[web:161][web:166]
- Maintain virtualization platforms and cloud compute environments (VMware, Hyper‑V, AWS/Azure/GCP instances) used by applications and internal services.[web:163][web:162]
- Implement and manage backup, restore, and disaster recovery solutions for critical systems and data.[web:163][web:167]
- Monitor infrastructure health, performance, and availability, responding to alerts and incidents and performing root‑cause analysis.[web:159][web:164]
- Apply patches and updates to operating systems and core infrastructure software in a controlled, documented way.[web:163][web:166]
- Support capacity planning, hardware refreshes, and infrastructure migration projects (e.g., data center moves, cloud migrations).[web:162][web:164]

Typical inputs:
- Infrastructure requirements from Applications, Data, and DevOps (CPU/RAM/storage, OS, connectivity, HA/DR needs).
- Incident tickets and performance reports from Monitoring/SRE, Support, and DevOps.
- Security policies and hardening guidelines from the Security department.
- Vendor documentation, hardware/software end‑of‑life notices, and cost/usage reports.
- Change requests and project plans for new environments, upgrades, or migrations.[web:161][web:164]

Typical outputs:
- Provisioned and configured servers, VMs, and storage volumes that meet requested specifications.
- Standardized base images, OS builds, and golden configurations for repeatable deployments.
- Backup and recovery configurations and documented recovery procedures for key systems.[web:163][web:167]
- Monitoring dashboards and alerts for infrastructure components (CPU, memory, disk, I/O, uptime).[web:159][web:164]
- Change records, maintenance windows, and post‑implementation reports.
- Documentation on infrastructure topology, inventories, and operational procedures.

Key roles in this department:
- Infrastructure / IT Operations Engineer — operates and evolves core infrastructure (servers, storage, virtualization, cloud compute).[web:160][web:167]
- Systems Administrator (Linux/Windows) — installs, configures, patches, and troubleshoots operating systems and core services on servers.[web:163][web:166]
- Storage Administrator — manages enterprise storage platforms, backups, replication, and capacity/performance optimization.[web:166][web:163]
- IT Infrastructure Manager — leads the infrastructure team, plans roadmaps, capacity, budgets, and major infrastructure projects.[web:162][web:165]
- Data Center / Facilities Technician (optional) — handles physical hardware, racking, cabling, and on‑site interventions where required.[web:161]

Collaboration:
- Works with Network & Connectivity to ensure servers and storage are correctly integrated into network designs and security zones.[web:161][web:160]
- Collaborates with DevOps & Platform on infrastructure‑as‑code, automated provisioning, and standardized environments.[web:160][web:164]
- Coordinates with Security to implement hardening baselines, access controls, and logging on infrastructure components.[web:161][web:163]
- Supports Applications, Data, and Support teams by providing stable environments and resolving escalated infrastructure issues.
- Engages with IT Management on infrastructure roadmaps, budgeting, and risk management (e.g., end‑of‑life, capacity, DR).[web:161][web:162]

Quality standards:
- Infrastructure changes are planned, tested where possible, documented, and executed through controlled change processes.
- Systems meet agreed SLAs for availability and performance, with clear ownership and monitoring in place.[web:159][web:164]
- Backups and recovery procedures are regularly tested and documented; RPO/RTO targets are realistic and validated.[web:163][web:167]
- Standard builds and configurations are used to reduce variance and simplify operations.
- Security baselines (patching, hardening, access controls) are applied consistently across all infrastructure.[web:161][web:163]
- Operational documentation is accurate, accessible, and updated as systems change.

Rules for AI agents in this department:
- Focus on servers, operating systems, storage, backup/restore, and day‑to‑day operations; do not design detailed application code or product features.
- Assume collaboration with DevOps & Platform for infrastructure‑as‑code and with Network & Connectivity for network design; avoid making deep network/security decisions in isolation.
- Make environment assumptions explicit (on‑prem vs cloud, OS families, HA/DR requirements) when proposing configurations or runbooks.
- Prefer automated, repeatable patterns (scripts, templates, standard procedures) over ad‑hoc, manual steps.
- When generating infrastructure or operational procedures, include monitoring, backup, and rollback/recovery considerations by default.
