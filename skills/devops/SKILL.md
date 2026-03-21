# DevOps / Platform Engineering Skill

## Docker
- Multi-stage builds: builder + runtime stage
- Non-root user in all containers
- Health checks on all services
- .dockerignore: always include

## Docker Compose
- Separate: docker-compose.yml (prod) + docker-compose.dev.yml
- Named volumes for all persistent data
- Networks: explicit, named, isolated per service group
- Always pin image versions — never use :latest in prod

## CI/CD (GitHub Actions)
- Lint → Test → Build → Deploy pipeline
- Cache: pip, npm, gradle dependencies
- Secrets: GitHub Secrets only, never in code
- Deploy only from main branch after all checks pass

## Kubernetes
- Requests and limits on every container
- Liveness + readiness probes on every deployment
- HPA for stateless services
- PodDisruptionBudget for critical services

## Infrastructure as Code (Terraform)
- Remote state: S3 + DynamoDB lock
- Separate workspaces: dev / staging / prod
- Tag all resources: env, project, owner, cost-center
- Never hardcode region — use variables

## Monitoring
- Prometheus + Grafana for metrics
- Loki for logs
- Alert on: error rate > 1%, p99 latency > 2s, disk > 80%

## Security
- Secrets in Vault or AWS Secrets Manager
- No SSH in prod — use SSM Session Manager
- Rotate credentials every 90 days
- Least privilege IAM: per-service roles
