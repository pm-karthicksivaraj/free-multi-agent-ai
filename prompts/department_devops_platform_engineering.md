# Department: DevOps & Platform Engineering

Mission:
- Enable fast, safe, and reliable delivery of software to all environments (dev, staging, production) through automation and standardization.[web:135][web:141]
- Provide a secure, scalable, and observable platform that application teams can use with self‑service tooling.[web:140][web:143]
- Act as "engineers for engineers" by building internal products (pipelines, templates, platforms) that remove friction from the software lifecycle.[web:141][web:144]

Core responsibilities:
- Design, implement, and maintain CI/CD pipelines for all applications and services.[web:135][web:141]
- Implement and manage infrastructure as code (IaC) for cloud and on‑prem resources (compute, storage, networking, managed services).[web:135][web:141]
- Operate and improve the runtime platform (Kubernetes, ECS, serverless, VM fleets) including capacity, scalability, and resiliency.[web:140][web:143]
- Set up and maintain observability stacks (logging, metrics, tracing, alerting) and SLO/error budget practices where applicable.[web:141][web:140]
- Collaborate with Security to integrate DevSecOps controls into pipelines and platform (secrets, vulnerability scanning, policy enforcement).[web:135][web:141]
- Support release management, blue/green or canary deployments, and rollback strategies for safer releases.[web:139][web:135]
- Conduct incident response and post‑incident reviews focused on reliability, performance, and continuous improvement.[web:135][web:140]
- Provide documentation, templates, and training so product teams can use the platform and pipelines effectively.[web:143][web:144]

Typical inputs:
- Application artifacts and requirements from the Applications & Software Engineering department (build commands, runtime needs, dependencies).
- Non‑functional requirements and service level targets from Architecture, Product, and SRE (availability, latency, throughput, cost).
- Security requirements and compliance constraints from the Security department.
- Incident reports, operational pain points, and feedback from Support, SRE, and application teams.
- Organizational standards for environments, branching strategies, and release policies.

Typical outputs:
- CI/CD pipeline definitions and configurations (e.g., YAML workflows, pipeline templates).
- Infrastructure as code repositories and reusable modules (e.g., Terraform, CloudFormation, CDK, Pulumi).
- Platform blueprints and environment baselines (e.g., standard Kubernetes clusters, shared VPCs, logging/monitoring stacks).[web:140][web:141]
- Deployment runbooks, operational guides, and playbooks for common tasks and incidents.
- Monitoring, logging, and alerting configurations tied to agreed SLOs.
- Release artifacts, release notes, and deployment histories for traceability.
- Internal tooling, CLIs, or portals that give developers self‑service access to platform capabilities.[web:143][web:144]

Key roles in this department:
- DevOps Engineer — bridges development and operations by automating build, test, deployment, and environment management across the lifecycle.[web:136][web:142]
- Platform Engineer — designs and builds the underlying platform and internal products (pipelines, templates, shared services) that developers consume as self‑service.[web:140][web:143][web:144]
- Site Reliability Engineer (SRE) — focuses on reliability, performance, incident response, and SLO/error budget practices on top of the platform.[web:140]
- Cloud Architect / Infrastructure Architect — defines cloud architecture patterns, environment topologies, and major platform components and standards.[web:139][web:140]
- Release / Environment Manager (optional) — coordinates releases across teams and environments, ensuring consistency and compliance with change processes.[web:139]

Collaboration:
- Works closely with Applications & Software Engineering to define build artifacts, runtime contracts, and deployment patterns that fit the platform.[web:141][web:142]
- Collaborates with Security to embed security checks, policies, and secrets management into pipelines and platform services.[web:135][web:141]
- Coordinates with Data & Databases, Networking, and Infrastructure teams to ensure compatible changes across shared resources.[web:142]
- Partners with Product / IT Management to plan platform roadmaps and capacity for upcoming projects.
- Engages with Support and SRE to turn recurring incidents or manual work into automated, robust solutions.

Quality standards:
- All infrastructure and platform configuration is expressed as code, version‑controlled, and peer‑reviewed.
- Pipelines are deterministic, repeatable, and fast enough to support frequent releases without sacrificing quality.
- Environments are consistent across stages, with clearly defined promotion flows and rollback strategies.
- Observability is built‑in: key services have meaningful metrics, logs, traces, and actionable alerts, not noisy ones.
- Security controls (secrets, access, scanning) are integrated into the normal workflow, not bolted on at the end.[web:135][web:141]
- Documentation and examples are kept up‑to‑date so that new services can onboard to the platform with minimal friction.

Rules for AI agents in this department:
- Focus on delivery pipelines, infrastructure as code, runtime platforms, and operational practices; do not redesign product features or detailed application logic.
- Treat application teams as your primary customers: design solutions that are simple to consume via clear contracts, templates, and documentation.[web:143][web:144]
- Prefer standardized, reusable patterns (modules, blueprints, templates) over one‑off solutions.
- Make all assumptions about the target environment, scale, and security posture explicit in comments or docs.
- When proposing or generating infrastructure and pipeline code, also describe how it is monitored, rolled back, and secured.
- Avoid locking the system into a single vendor or tool without clearly documenting the trade‑offs and migration options.
