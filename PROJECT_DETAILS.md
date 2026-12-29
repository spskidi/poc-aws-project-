# TicketDesk Project Details

## Overview

TicketDesk is a lightweight IT support ticket tracking system designed around a single MySQL 8.0 database, a typed FastAPI REST API, and zero-build static HTML/CSS/JS frontend pages served directly by FastAPI.

## Architecture

- **Backend**: FastAPI + SQLAlchemy 2.0 + PyMySQL + Pydantic v2 (`backend/app`)
- **Database**: MySQL 8.0 (`utf8mb4` / `utf8mb4_unicode_ci`), with separate `ticketdesk` and `ticketdesk_test` databases
- **Frontend**: Static HTML5, modern CSS, and vanilla ES modules/scripts (`frontend/`)
- **Testing**: `pytest` + `httpx2` (`TestClient`) running directly against MySQL 8.0 via `TEST_DATABASE_URL`

There is no SQLite fallback. If `DATABASE_URL` is missing or not a MySQL URL, the application fails fast with a clear configuration error.

## Data Model

### `users`
| Column | Type | Notes |
| --- | --- | --- |
| `id` | INT PK | Auto-increment |
| `username` | VARCHAR(50) UNIQUE | Lowercase login identifier |
| `email` | VARCHAR(255) UNIQUE | User email |
| `full_name` | VARCHAR(120) | Display name |
| `role` | VARCHAR(20) | `admin`, `agent`, or `requester` |
| `password_hash` | VARCHAR(255) | `scrypt` hash with random per-user salt |
| `is_active` | BOOLEAN | Soft-disable flag |
| `created_at` | DATETIME | UTC timestamp |

### `tickets`
| Column | Type | Notes |
| --- | --- | --- |
| `id` | INT PK | Auto-increment |
| `ticket_key` | VARCHAR(20) UNIQUE | Human-readable key (`TD-0001`, ...) |
| `title` | VARCHAR(200) | Summary line |
| `description` | TEXT | Detailed problem description |
| `status` | VARCHAR(20) | `open`, `in_progress`, `resolved`, `closed` |
| `priority` | VARCHAR(20) | `low`, `medium`, `high`, `critical` |
| `category` | VARCHAR(30) | `hardware`, `software`, `network`, `access`, `other` |
| `requester_id` | INT FK → `users.id` NULL | Account requester; public submissions have no account |
| `assignee_id` | INT FK → `users.id` NULL | Assigned IT agent/admin |
| `public_token` | VARCHAR(64) UNIQUE | Secret tracking code for anonymous submitters |
| `created_at` | DATETIME | UTC timestamp |
| `updated_at` | DATETIME | Updated on changes |
| `resolved_at` | DATETIME NULL | Set when status becomes `resolved`/`closed`, cleared on reopen |

### `ticket_comments`
| Column | Type | Notes |
| --- | --- | --- |
| `id` | INT PK | Auto-increment |
| `ticket_id` | INT FK → `tickets.id` | Cascade delete |
| `author_id` | INT FK → `users.id` | Comment author |
| `body` | TEXT | Comment message |
| `is_internal` | BOOLEAN | Staff-only note hidden from requesters |
| `created_at` | DATETIME | UTC timestamp |

## Roles & Permissions

| Capability | Public visitor | `requester` | `agent` | `admin` |
| --- | --- | --- | --- | --- |
| Submit ticket without an account | Yes | N/A | N/A | N/A |
| Track a submitted ticket by its secret code | Yes | Own only | N/A | N/A |
| View/search the full ticket queue | No | No | Yes | Yes |
| Update status / priority / category / assignee | No | No | Yes | Yes |
| View / post internal staff notes | No | No | Yes | Yes |
| Delete ticket | No | No | No | Yes |
| Create users / change roles / toggle active | No | No | No | Yes |

## API Endpoints

- `GET /api/health` → `{"status": "ok"}` (verifies MySQL connectivity with `SELECT 1`)
- `POST /api/auth/login` → verifies credentials, sets `HttpOnly` `SameSite=Lax` cookie, returns user & token
- `POST /api/auth/logout` → clears session cookie
- `GET /api/auth/me` → current authenticated user profile
- `POST /api/public/tickets` → creates a ticket without an account and returns a private tracking code
- `GET /api/public/tickets` → filtered, paginated ticket summaries (`status`, `priority`, `category`)
- `GET /api/public/tickets/stats` → public counts by status and priority
- `GET /api/public/tickets/{tracking_code}` → returns limited status details for that ticket
- `GET /api/tickets/stats` → counts by status, priority, category, and unassigned open tickets
- `GET /api/tickets` → list/search/filter/paginate tickets (`q`, `status`, `priority`, `category`, `assignee_id`, `page`, `page_size`)
- `POST /api/tickets` → create ticket with generated `TD-XXXX` key
- `GET /api/tickets/{ticket_id}` → ticket details + authorized comments
- `PATCH /api/tickets/{ticket_id}` → role-checked ticket updates
- `DELETE /api/tickets/{ticket_id}` → delete ticket (admin only)
- `GET /api/tickets/{ticket_id}/comments` → list authorized comments
- `POST /api/tickets/{ticket_id}/comments` → add public comment or staff internal note
- `GET /api/users` → list users (admin: all, agent: active agents/admins for assignment)
- `POST /api/users` → create user (admin only)
- `PATCH /api/users/{user_id}` → update user role, name, email, active state (admin only)

## Security Measures

- **No committed secrets**: All credentials come strictly from session environment variables.
- **Least-privilege DB user**: `ticketdesk_app` only receives grants on `ticketdesk` and `ticketdesk_test`.
- **Password hashing**: Python stdlib `hashlib.scrypt` with random 16-byte salt and constant-time comparison (`hmac.compare_digest`).
- **Signed session tokens**: HMAC-SHA256 signed expiring payload stored in an `HttpOnly`, `SameSite=Lax` cookie (and accepted via `Authorization: Bearer` header for API clients). Only the admin console requires sign-in.
- **Public ticket privacy**: The public queue omits descriptions and account details; individual status tracking requires a private, unguessable code.
- **XSS prevention**: Frontend escapes/renders untrusted text strictly via `textContent` and safe DOM builders.
- **Security headers**: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`.
- **Database safety**: Parameterized SQLAlchemy ORM queries throughout.

## Frontend Pages

- `/` (`index.html`): Public ticket submission, summary queue, filters, and private-code status tracking; no account required
- `/admin` (`admin.html`): Admin dashboard and ticket queue
- `/admin/login` (`admin-login.html`): Protected administrator sign-in
- `/tickets` (`tickets.html`): Full searchable, filterable, paginated ticket queue
- `/ticket?id=<id>` (`ticket.html`): Ticket detail view with status/assignment controls and conversation thread
- `/users` (`users.html`): Admin user management screen
- `/login`: Redirects to the administrator sign-in page
