# Security Engineering Skill

## OWASP Top 10 — Always Check
1. Broken Access Control → verify every endpoint has auth check
2. Cryptographic Failures → TLS 1.2+ only, AES-256, bcrypt passwords
3. Injection → parameterized queries always, never string concat SQL
4. Insecure Design → threat model before build, not after
5. Security Misconfiguration → disable debug in prod, remove default creds
6. Vulnerable Components → audit dependencies monthly (pip-audit, npm audit)
7. Auth Failures → MFA on admin, account lockout after 5 attempts
8. Data Integrity → sign artifacts, verify checksums
9. Logging Failures → log all auth events, never log sensitive data
10. SSRF → whitelist outbound URLs, never use user input as URL

## API Security
- Rate limiting: per IP + per user
- Input sanitization: strip HTML, validate types
- JWT: RS256 not HS256 for production
- API keys: rotate every 90 days, never in source code

## Infrastructure Security
- VPC: private subnets for databases, public only for load balancers
- Security groups: deny all by default, whitelist only
- WAF: enable for all public-facing APIs
- Encryption at rest: all databases + S3 buckets

## Incident Response
- Runbook: detect → contain → eradicate → recover → lessons
- RTO: 4 hours for critical, 24 hours for non-critical
- Communication: notify affected users within 72 hours (GDPR)
