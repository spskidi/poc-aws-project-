# TicketDesk

TicketDesk is an IT support ticket tracker built with a **FastAPI** backend (`backend/app`), **MySQL 8.0** as the only database, and static HTML/CSS/JS pages (`frontend/`).

See [PROJECT_DETAILS.md](PROJECT_DETAILS.md) for architecture, schema, API routes, roles, and security details.

## Prerequisites

- **Python 3.11+**
- **MySQL 8.0+** (running locally on port `3306`)

Verify on Windows PowerShell:

```powershell
python --version
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" --version
```

## 1. Create MySQL Databases and Application User

Connect to MySQL 8.0 as an administrator (e.g. `root`) and run:

```sql
CREATE DATABASE IF NOT EXISTS ticketdesk
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE DATABASE IF NOT EXISTS ticketdesk_test
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'ticketdesk_app'@'localhost'
  IDENTIFIED BY '<YOUR_DB_PASSWORD>';

GRANT ALL PRIVILEGES ON ticketdesk.* TO 'ticketdesk_app'@'localhost';
GRANT ALL PRIVILEGES ON ticketdesk_test.* TO 'ticketdesk_app'@'localhost';
FLUSH PRIVILEGES;
```

This creates `ticketdesk` and `ticketdesk_test` using `utf8mb4` and grants `ticketdesk_app` privileges **only** on those two databases.

## 2. Create the Python Virtual Environment and Install Dependencies

Never copy a `.venv` folder across machines. From the `backend` directory:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

## 3. Set Session Environment Variables

Set these as **session-only** environment variables. Do **not** commit or store passwords in repository files.

```powershell
$env:DATABASE_URL = "mysql+pymysql://ticketdesk_app:<URL_ENCODED_DB_PASSWORD>@localhost:3306/ticketdesk?charset=utf8mb4"
$env:TEST_DATABASE_URL = "mysql+pymysql://ticketdesk_app:<URL_ENCODED_DB_PASSWORD>@localhost:3306/ticketdesk_test?charset=utf8mb4"
$env:ADMIN_PASSWORD = "<YOUR_ADMIN_PASSWORD>"
```

Optional environment variables:

- `ADMIN_USERNAME` (default: `admin`)
- `ADMIN_EMAIL` (default: `admin@ticketdesk.local`)
- `SECRET_KEY` (random ephemeral key generated per process if unset; set a persistent random secret in production so sessions survive restarts)
- `SESSION_TTL_HOURS` (default: `12`)
- `COOKIE_SECURE` (default: `false`; set `true` when serving over HTTPS)

> **Tip:** If your database password contains special URL characters such as `@`, `:`, `/`, `?`, `#`, or `%`, URL-encode them in `DATABASE_URL` and `TEST_DATABASE_URL`.

## 4. Run the Test Suite

From `backend` (with `TEST_DATABASE_URL` and `ADMIN_PASSWORD` set):

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Expected result: **20 passed**.

## 5. Run the Server

From `backend` (with `DATABASE_URL` and `ADMIN_PASSWORD` set):

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
```
cd "C:\Users\surya prakash sah\Downloads\poc aws\backend"

# Install/update dependencies (the httpx2 fix is included)
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

# Enter your MySQL password when prompted
$dbPass = [uri]::EscapeDataString((Read-Host "MySQL password"))
$env:DATABASE_URL = "mysql+pymysql://ticketdesk_app:${dbPass}@localhost:3306/ticketdesk?charset=utf8mb4"
$env:TEST_DATABASE_URL = "mysql+pymysql://ticketdesk_app:${dbPass}@localhost:3306/ticketdesk_test?charset=utf8mb4"
$env:ADMIN_PASSWORD = Read-Host "Choose the admin login password"

# Run the tests
.\.venv\Scripts\python.exe -m pytest -q

# Start the app
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

```



Verify:

- Health check: `GET http://localhost:8000/api/health` returns `{"status":"ok"}`
- Web UI: `http://localhost:8000`
- Interactive API docs: `http://localhost:8000/docs`

Anyone can submit a ticket and browse the summary queue without an account. A private tracking code shows the latest status for an individual ticket. Administrators can sign in at `http://localhost:8000/admin/login` using `admin` (or your `ADMIN_USERNAME`) and the `ADMIN_PASSWORD` set in the current session.

## Project Structure

```text
ticketdesk/
├── README.md
├── PROJECT_DETAILS.md
├── .gitignore
├── backend/
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── models.py
│   │   ├── schemas.py
│   │   ├── security.py
│   │   └── routers/
│   │       ├── health.py
│   │       ├── auth.py
│   │       ├── users.py
│   │       └── tickets.py
│   └── tests/
│       ├── conftest.py
│       └── test_ticketdesk.py
└── frontend/
    ├── index.html
    ├── admin.html
    ├── admin-login.html
    ├── tickets.html
    ├── ticket.html
    ├── users.html
    └── assets/
        ├── styles.css
        ├── app.js
        ├── public.js
        ├── dashboard.js
        ├── tickets.js
        ├── ticket.js
        ├── users.js
        └── login.js
```
