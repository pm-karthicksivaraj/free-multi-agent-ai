NODE_FIX_RULES = """
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NODE.JS FIX RULES — NEVER VIOLATE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

TYPESCRIPT:
- All source files must be .ts (never .js in src/)
- tsconfig: strict: true, target: ES2022, module: NodeNext
- No `any` — use typed request/response with generics

EXPRESS / FASTIFY:
- All route handlers must be async
- Always call next(err) on errors — never swallow exceptions
- Validate all request bodies with zod or joi schemas
- Return consistent JSON: { success, data, error }

PRISMA:
- Always run `npx prisma generate` after schema changes
- Use transactions for multi-table writes
- Never expose raw Prisma errors to API responses

AUTH:
- JWT secret must come from process.env.JWT_SECRET
- Passwords must be hashed with bcryptjs (never store plain)
- Always verify token expiry — check exp claim explicitly

STRUCTURE:
- src/
  - routes/       Express routers (one per domain)
  - controllers/  Business logic
  - middleware/   Auth, validation, error handlers
  - models/       Prisma types or Mongoose schemas
  - services/     External calls, DB logic
  - utils/        Pure helpers
- prisma/schema.prisma
- Dockerfile
- .env.example   (never commit .env)
- package.json
- tsconfig.json

BUILD:
- Must pass: npm run build (tsc — zero errors)
- Must pass: npm run lint (eslint — zero errors)
- Must pass: npm test (jest — all pass)
- Must start: node dist/index.js

FORBIDDEN:
- process.exit() in route handlers
- Synchronous fs calls in request path
- Unhandled promise rejections (always try/catch async routes)
- Hardcoded credentials anywhere
"""
