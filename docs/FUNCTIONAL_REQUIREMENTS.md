# Functional requirements

| ID | Requirement | Verified by |
|---|---|---|
| F-01 | Register, log in, log out, refresh, view profile | `tests/test_auth.py` |
| F-02 | Password reset by single-use expiring token | `tests/test_auth.py` |
| F-03 | Roles CUSTOMER, SUPPORT_AGENT, ADMIN enforced server-side | `tests/test_auth.py`, `tests/test_business.py` |
| F-04 | Customers see only their own orders, tickets, conversations | `tests/test_business.py` |
| F-05 | Tickets: create, queue, assign, status, internal notes | `tests/test_business.py` |
| F-06 | Upload PDF, DOCX, TXT, Markdown; status; duplicate detection; delete; re-index | `tests/test_rag.py` |
| F-07 | Tenant-filtered semantic retrieval with citations and a no-context fallback | `tests/test_rag.py` |
| F-08 | Agent with the seven required tools and conversation memory | `tests/test_agent.py` |
| F-09 | Streaming replies with tool activity | `tests/test_agent.py`, `frontend/e2e` |
| F-10 | Approval for refund, cancellation, account change; exactly-once execution | `tests/test_approvals.py` |
| F-11 | Human handoff and staff replies | `tests/test_agent.py` |
| F-12 | Analytics, agent activity, audit log, settings | `tests/test_admin.py` |
