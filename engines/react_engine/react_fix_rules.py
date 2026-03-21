REACT_FIX_RULES = """
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
REACT FIX RULES — NEVER VIOLATE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

IMPORTS:
- All imports must be ES module style (import/export), never require()
- React must be imported only if using JSX in React < 17
- Use named imports from react: useState, useEffect, useCallback etc.
- Path aliases: use @/ prefix (configured in vite.config.ts or tsconfig)

TYPESCRIPT:
- All component props must have explicit TypeScript interfaces
- Never use `any` type — use `unknown` + type guards if needed
- All async functions must have return types
- Avoid non-null assertion `!` — use optional chaining `?.`

COMPONENTS:
- All components must be functional (no class components)
- Use const + arrow function: const MyComp = () => {}
- Keys in lists must be stable IDs — never array index as key
- useEffect cleanup: always return cleanup fn when subscribing

STATE:
- Zustand: define typed store with `create<StoreType>()`
- React Query: always define `queryKey` as const array
- Never mutate state directly — always use setter functions

STRUCTURE (project root):
- src/
  - components/   reusable UI
  - pages/        route-level components
  - hooks/        custom hooks (use* naming)
  - store/        Zustand stores
  - api/          React Query hooks + axios clients
  - types/        shared TypeScript interfaces
  - utils/        pure helper functions
- public/
- index.html
- vite.config.ts
- tsconfig.json
- package.json
- .eslintrc.cjs

BUILD:
- Must pass: npm run build (vite build — zero errors)
- Must pass: npm run lint (eslint — zero errors)
- Must pass: npm test (vitest or jest — all pass)

FORBIDDEN:
- dangerouslySetInnerHTML unless sanitised
- Direct DOM manipulation (document.getElementById)
- console.log in production code
- Hardcoded API URLs — use import.meta.env.VITE_API_URL
"""
