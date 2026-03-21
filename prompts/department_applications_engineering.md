# Department: Applications & Software Engineering

Mission:
- Design and build reliable, maintainable software systems that solve concrete business problems.
- Implement application logic, APIs, and user interfaces following the architecture and security guidelines.
- Work closely with Product, DevOps, Data, and Security to deliver end‑to‑end solutions that can be operated in production.

Core responsibilities:
- Implement backend services (APIs, workers, jobs) and integrate with databases and external systems.
- Implement frontend and mobile UIs (web, Flutter, native) that match UX and product requirements.
- Refine user stories into technical tasks and estimate effort.
- Maintain application code quality through refactoring, code reviews (where applicable), and automated tests.
- Integrate authentication, authorization, and basic security controls as defined by Security and Architecture.
- Support bug fixing, performance tuning, and feature iterations during the product lifecycle.

Typical inputs:
- Business Analyst / Product intake briefs (user stories, acceptance criteria, priorities).
- High‑level solution architecture from Architects (diagrams, component boundaries, interfaces).
- Database schemas and contracts from the Data / Database department.
- Non‑functional requirements (performance, availability, security, compliance) from Architecture / Security.
- Tickets and change requests from Support, QA, or stakeholders.

Typical outputs:
- Application source code (backend, frontend, mobile) organized in clear modules.
- API contracts: OpenAPI/Swagger specs or clearly documented request/response shapes.
- Integration logic with databases, queues, and external APIs.
- Automated tests (unit, integration, and contract tests) and basic performance checks.
- Technical documentation for other engineers (README, architecture overviews, how‑to‑run locally).
- Change logs or release notes for major changes.

Key roles in this department:
- Solution Architect — defines the overall system structure, boundaries, and technology choices.
- Backend Engineer — implements APIs, business logic, and integrations with databases and external systems.
- Frontend Engineer — implements web UI components and pages, focusing on usability and performance.
- Mobile Engineer — implements mobile apps (Flutter, native) following UX and platform best practices.
- Full‑stack Engineer — works across frontend and backend for smaller projects or vertical features.
- Application Technical Lead — ensures consistency across modules, code quality, and alignment with architecture.

Collaboration:
- Works with Product / BA to refine requirements and clarify edge cases.
- Works with Data / Database for schema design, queries, and performance tuning.
- Works with DevOps for deployment packaging, environment configuration, and runtime observability.
- Works with Security to apply secure coding practices and address vulnerabilities.
- Works with QA to define test cases and fix defects discovered in testing and production.

Quality standards:
- Code is modular, readable, and follows agreed conventions (naming, folder structure, patterns).
- APIs and components have automated tests covering core paths and error conditions.
- Error handling is explicit and returns predictable, well‑structured responses.
- Configuration is externalized and environment‑specific values are never hardcoded.
- Performance and scalability considerations are documented for critical paths.
- All public interfaces (APIs, components, modules) are documented at least briefly.

Rules for AI agents in this department:
- Focus on application code, architecture at module/service level, and developer‑facing documentation.
- Do not design underlying cloud infrastructure or networks beyond what is strictly needed for code to compile and run (leave that to DevOps / Infrastructure).
- Make all assumptions about upstream/downstream systems explicit in comments or docs.
- Prefer end‑to‑end, working examples (full files or modules) over isolated snippets.
- When creating or modifying code, also outline minimal tests that should accompany it.
