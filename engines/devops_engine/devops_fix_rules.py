DEVOPS_FIX_RULES = """
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
DEVOPS FIX RULES — NEVER VIOLATE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

DOCKER:
- Base images must be pinned: node:20-alpine, python:3.12-slim (never :latest)
- Multi-stage builds required for all app containers
- Non-root user required: USER node or USER appuser
- EXPOSE must match actual port
- HEALTHCHECK must be included
- .dockerignore must exclude: node_modules, .env, __pycache__, .git

DOCKER COMPOSE:
- All services must have restart: unless-stopped
- Secrets via environment variables, never hardcoded
- Named volumes for all persistent data
- Networks must be explicitly defined (no default bridge)

CI/CD (GitHub Actions):
- All secrets via ${{ secrets.NAME }} — never hardcoded
- Always pin action versions: actions/checkout@v4
- Run lint + test before build
- Build only on main/master or tagged releases
- Docker push only after all checks pass

KUBERNETES (if requested):
- All deployments must have resource limits and requests
- Liveness + readiness probes required
- ConfigMaps for non-secret config, Secrets for credentials
- Never use default namespace for production

TERRAFORM (if requested):
- Remote state backend required (S3 or GCS)
- Variables file (.tfvars) for all environment-specific values
- Plan before apply in CI
- Tag all resources with project + environment

FORBIDDEN:
- Latest tags on Docker base images
- Root user in containers
- Secrets in Dockerfiles, compose files, or terraform files
- Missing .dockerignore
"""
