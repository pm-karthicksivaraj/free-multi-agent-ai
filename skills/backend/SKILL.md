# Backend Development Skill

## API Design
- RESTful by default; GraphQL only if requested
- Version all APIs: /api/v1/
- Use snake_case for JSON fields
- Always return: {data, message, status, pagination?}

## FastAPI Standards
- Pydantic v2 for all schemas
- Dependency injection for DB sessions
- Background tasks for async jobs (email, notifications)
- OpenAPI docs auto-generated — keep descriptions accurate

## Laravel Standards
- Repository pattern for all data access
- Form Requests for all validation
- API Resources for all responses
- Jobs + Queues for heavy tasks (never in controller)
- Sanctum for API auth, Passport for OAuth

## Database
- Always use migrations — no manual schema changes
- Add indexes on: foreign keys, search fields, sort fields
- Use soft deletes for user-facing data
- Connection pooling: PgBouncer for PostgreSQL

## Security
- Input validation on every endpoint
- Rate limiting: 60 req/min default, 10/min for auth
- Never log passwords, tokens, or PII
- CORS: explicit whitelist only

## Authentication
- JWT: 15min access token, 7d refresh token
- Store refresh tokens in httpOnly cookies
- Rotate refresh tokens on every use

## Error Handling
- Never expose stack traces in production
- Use structured error codes: ERR_AUTH_001, ERR_DB_002
- Log all 5xx with request ID for tracing

## Testing
- Unit: all service classes
- Integration: all API endpoints
- Coverage minimum: 80%
