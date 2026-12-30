# Frontend architecture

React 19, TypeScript (strict, `noUncheckedIndexedAccess`), Vite, Tailwind CSS 4, React Router, TanStack Query, Axios, React Hook Form + Zod, Recharts, Lucide. See ADR-0002.

```
frontend/src/
  lib/            api.ts (Axios client, CSRF header, refresh-and-retry, SSE reader), types.ts, utils.ts
  features/       auth.tsx (AuthProvider, useAuth)
  components/ui/  design system: Button, Input, Card, PageHeader, MetricCard, StatusBadge, DataTable,
                  Pager, LoadingSkeleton, ErrorState, EmptyState, ConfirmationDialog
  components/app/ Shell (sidebar + top bar), Chat (ChatMessage, ChatInput, SourceCitation),
                  Cards (TicketCard, ApprovalCard, FileUploader), QueryBoundary
  pages/          AuthPages, CustomerPages, TicketPages, StaffPages, AdminPages, Thread
  App.tsx         routes and role guards
```

## Behaviour
- **Session.** Tokens live in HttpOnly cookies the script cannot read. The client sends `X-CSRF-Token` (from a readable cookie) on writes. On a 401 it calls `/auth/refresh` once, shared across concurrent requests, then retries; if that fails the cache is cleared and the router sends the user to sign in.
- **Route guards** (`Protected`) only improve navigation. All authorization is enforced by the API.
- **Server state** is TanStack Query. Lists poll (`refetchInterval`) where another person can change them: messages (4 s), approvals (8 s), documents while processing (2 s).
- **Streaming.** `streamMessage` POSTs with `Accept: text/event-stream` and parses `accepted`, `status`, `token`, `message`, `error`, `done` events. `EventSource` cannot POST. The stored message replaces the streamed draft at the end, so what is shown always matches what is persisted.
- **Every data page** goes through `QueryBoundary` (skeleton → error with retry → content) and has an empty state. Tables scroll horizontally on small screens; the sidebar becomes a drawer below 1024 px.
- **Accessibility.** Labelled inputs, `role="alert"` for errors, `aria-live` message log, `aria-expanded` on citations, Radix dialog (focus trap, Escape), visible focus ring, reduced-motion support.
