# ADR-0002: React, TypeScript, Vite, Tailwind, Radix-based components

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
The brief requires React, strict TypeScript and shadcn/ui.

## Problem
Which build and component approach?

## Decision
Vite SPA with React 19, TanStack Query for server state, React Hook Form + Zod for forms, Recharts. Components follow the shadcn/ui pattern (owned source, Radix primitives, class-variance-authority). They are written in this repository because the shadcn CLI registry was not reachable from the build workspace. TypeScript is pinned to 5.9: TypeScript 7 is current, but typescript-eslint did not yet support it when checked.

## Alternatives considered
- Next.js: server rendering is unnecessary for an authenticated app.
- MUI/Ant Design: faster start, harder to restyle.

## Consequences
Full control of markup and styles; we maintain the components.

## Risks
Radix upgrades are manual.

## References
https://ui.shadcn.com/docs , https://vite.dev
