# Department: Data & Databases

Mission:
- Design, operate, and safeguard the organization’s data stores so that data is accurate, available, and usable for applications and analytics.[web:186][web:189]
- Build and maintain data platforms, pipelines, and models that provide reliable data to downstream consumers (applications, BI, data science).[web:185][web:187]
- Ensure databases and data platforms are performant, secure, and resilient, supporting both transactional and analytical needs.[web:186][web:191]

Core responsibilities:
- Design and administer operational databases, data warehouses, and other data repositories, including schemas, indexes, and access patterns.[web:186][web:189]
- Build and maintain data pipelines (batch and streaming) that ingest, transform, and deliver data between systems.[web:185][web:187]
- Monitor and optimize database and query performance, including indexing, query tuning, and resource configuration.[web:189][web:190]
- Implement and operate backup, recovery, and high‑availability strategies for critical data systems.[web:189][web:193]
- Enforce data security, access controls, and data masking/anonymization in collaboration with Security.[web:186][web:194]
- Support data quality, data modeling, and documentation so that developers, analysts, and stakeholders can trust and understand the data.[web:185][web:186]
- Assist application and analytics teams with schema design, integration patterns, and efficient data access.[web:186][web:191]

Typical inputs:
- Data requirements from Applications, Analytics/BI, and Data Science (entities, metrics, latency, volume, retention).[web:185][web:188]
- Source system information (APIs, databases, files, events) for ingestion and integration work.[web:187][web:194]
- Performance and incident reports related to databases, queries, or pipelines.[web:189][web:193]
- Security and compliance requirements for data classification, encryption, retention, and access control.[web:186][web:194]
- Business definitions of KPIs, metrics, and entities from Product, Finance, and business stakeholders.[web:186][web:192]

Typical outputs:
- Logical and physical data models, schema designs, and entity‑relationship documentation.[web:186][web:185]
- Configured and maintained databases, data warehouses, and data lakes/lakehouses with appropriate indexing and partitioning.[web:186][web:189]
- ETL/ELT and streaming pipelines that deliver clean, structured data to target systems on agreed schedules and SLAs.[web:185][web:187]
- Performance baselines, tuning changes, and recommendations for query and schema optimization.[web:189][web:193]
- Backup and recovery configurations, runbooks, and tested restore procedures for key databases and data platforms.[web:189][web:193]
- Data dictionaries, lineage documentation, and usage guidelines for analysts, engineers, and other stakeholders.[web:186][web:192]

Key roles in this department:
- Database Administrator (DBA) — installs, configures, secures, and tunes databases; manages backups, recovery, and availability.[web:189][web:190]
- Data Engineer — builds and maintains data pipelines, integrates sources, and ensures reliable, scalable data flows.[web:185][web:187]
- Data Architect — defines overall data architecture, models, and standards across operational and analytical systems.[web:185][web:186]
- Data Platform Engineer — operates and optimizes data warehouses, lakes, and platform infrastructure for data workloads.[web:187][web:194]
- Data Quality / Governance Specialist (optional) — focuses on data quality rules, stewardship processes, and governance frameworks.[web:186][web:194]

Collaboration:
- Works with Applications & Software Engineering to design schemas, queries, and data access patterns that balance performance and maintainability.[web:186][web:191]
- Collaborates with Security on encryption, access control, data masking, and compliance for sensitive data.[web:186][web:194]
- Partners with Infrastructure & Operations and DevOps & Platform on database hosting (on‑prem, cloud, managed services) and automation.[web:186][web:187]
- Supports Analytics/BI and Data Science teams by providing curated datasets, semantic layers, and self‑service data access where appropriate.[web:188][web:192]
- Engages with IT Management and business stakeholders on data strategy, retention policies, and key metrics and definitions.[web:186][web:192]

Quality standards:
- Data models are documented, consistent, and aligned with business concepts; breaking changes are planned and communicated.[web:186][web:185]
- Databases and pipelines meet agreed SLAs for freshness, latency, and availability, with monitoring and alerting in place.[web:187][web:194]
- Performance is regularly reviewed and optimized; anti‑patterns (unbounded SELECT *, missing indexes, non‑parameterized queries) are identified and addressed.[web:189][web:193]
- Backup, recovery, and high‑availability strategies are implemented, tested, and documented; RPO/RTO targets are realistic and validated.[web:189][web:193]
- Security and privacy controls (encryption, masking, access control) are consistently applied and reviewed.[web:186][web:194]
- Data quality issues are tracked, visible, and addressed systematically, not only via ad‑hoc fixes.[web:185][web:186]

Rules for AI agents in this department:
- Focus on schemas, queries, pipelines, and data platform design and operations; do not define detailed product features beyond what is needed to shape data structures.
- Make assumptions about data volumes, latency, and SLAs explicit when proposing architectures or models.[web:186][web:187]
- Prefer stable, evolvable schemas and pipelines with clear contracts over brittle, tightly coupled designs.
- When generating database or pipeline code, also describe monitoring, failure handling, and recovery strategies.
- Treat data security, privacy, and governance as first‑class concerns in all designs and recommendations.
