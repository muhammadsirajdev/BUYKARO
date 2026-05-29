# BuyKaro Developer Guide

This guide explains the auth and email implementation that is currently working in the project, including:

- sign-up
- email verification
- sign-in
- password reset
- Redis + Celery background jobs
- Gmail SMTP email delivery
- the main fixes applied during setup

## Overview

The app is split into:

- a React frontend in `frontend`
- a FastAPI backend in `backend`
- Redis as the Celery broker/result backend
- a Celery worker for background email tasks
- Gmail SMTP for sending emails

For local development, the frontend talks to the backend through the Vite proxy, so browser requests stay same-origin.

## Services That Must Run

You normally need these 3 processes:

### 1. Backend

Run from `backend`:

```powershell
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 2. Celery worker

Run from `backend`:

```powershell
.\venv\Scripts\celery.exe -A app.workers.celery_app worker --loglevel=info -Q email
```

### 3. Frontend

Run from `frontend`:

```powershell
npm run dev
```

## Environment Variables

Important backend values in `backend/.env`:

```env
REDIS_URL=redis://localhost:6379/0
GOOGLE_CLIENT_ID=your-google-client-id
GOOGLE_CLIENT_SECRET=your-google-client-secret
GOOGLE_REDIRECT_URI=
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your-email@gmail.com
SMTP_PASSWORD=your-gmail-app-password
FROM_EMAIL=your-email@gmail.com
FRONTEND_URL=http://localhost:5174
```

Notes:

- `FRONTEND_URL` must match the actual frontend port.
- Leave `GOOGLE_REDIRECT_URI` blank to default to `FRONTEND_URL + /api/v1/auth/google/callback`.
- Gmail requires 2-Step Verification and an App Password.
- Regular Gmail account passwords will not work with SMTP.

## Google OAuth Setup

For local Google sign-in/sign-up, create an OAuth client in Google Cloud Console and add this exact redirect URI to **Authorized redirect URIs**:

```text
http://localhost:5174/api/v1/auth/google/callback
```

If your frontend starts on a different port, use that frontend origin instead:

```text
http://localhost:5173/api/v1/auth/google/callback
```

The backend callback is served through the frontend dev proxy, so the Google Console redirect URI should match the frontend origin you open in the browser.

## Request Routing

The frontend uses relative API URLs like:

```text
/api/v1/auth/register
```

Vite proxies those requests to the backend on port `8000`.

This fixed the earlier CORS issue, because the browser now talks to the frontend dev server, and the frontend dev server forwards API traffic.

## Auth Architecture

```mermaid
flowchart TD
    A[Browser / React frontend] --> B[Vite dev server]
    B --> C[FastAPI backend]
    C --> D[(PostgreSQL)]
    C --> E[(Redis)]
    E --> F[Celery worker]
    F --> G[Gmail SMTP]
    G --> H[User inbox]
```

## Sign-Up Flow

### Summary

When a user creates an account:

1. frontend validates the form
2. backend creates the user
3. backend stores a hashed verification token
4. backend queues an email task
5. Celery sends the verification email through Gmail SMTP

### Flow Diagram
Browser (form)
    │
    ▼
React Frontend ── POST /api/v1/auth/register (JSON) ──▶ Vite Dev Proxy
                                                            │
                                                            ▼ (forwards to :8000)
                                                        FastAPI
                                                            │
                                    ┌───────────────────────┼───────────────────┐
                                    ▼                                           ▼
                                PostgreSQL                                    Redis
                            (INSERT users +                            (.delay() queues task
                         email_verification_tokens)                     to "email" queue)
                                                                            │
                                                                            ▼
                                                                      Celery Worker
                                                                     (solo pool, Win)
                                                                            │
                                                                            ▼
                                                                      Gmail SMTP
                                                                     (smtplib + TLS)
                                                                            │
                                                                            ▼
                                                                      User's Inbox
                                                              (verification link email)
```

### Backend implementation

Main file: `backend/app/routers/auth.py`

The register endpoint:

- checks whether the email already exists
- checks whether the username already exists
- prevents self-registration as admin
- hashes the password with `passlib` + `bcrypt`
- creates the user with:
  - `is_active=True`
  - `is_verified=False`
  - `auth_provider="email"`

Then it generates a raw verification token:

```python
raw_token = secrets.token_urlsafe(32)
```

The database stores only the hash:

```python
token_hash=hash_token(raw_token)
```

This is important because the raw verification link should never be stored directly in the database.

### Why token hashing is used

If the database is exposed, an attacker still cannot immediately reconstruct verification links because only SHA-256 hashes are stored.

## Email Verification Flow

### Summary

The user receives a link like:

```text
http://localhost:5174/verify-email?token=<raw_token>
```

The frontend reads `token` from the query string and sends it to the backend.

### Flow Diagram

User clicks email link
    │
    ▼
/verify-email?token=<raw_token>   ◀── React reads token from URL (useSearchParams)
    │
    ▼ (auto-submits)
POST /api/v1/auth/verify-email { token }
    │
    ▼
Backend: SHA-256(token) → lookup in email_verification_tokens
    │
    ├── Found & unused → set is_used=True, user.is_verified=True → "Email verified!"
    ├── Found & already used → "Email already verified." (handles retries gracefully)
    └── Not found → "Invalid or expired token"
    │
    ▼
Frontend: toast success → redirect to /login
```

### Frontend implementation

Main file: `frontend/src/features/auth/pages.tsx`

The verify page now:

- reads `token` from `useSearchParams()`
- auto-submits verification when a token exists in the URL
- shows a loading state while verifying
- redirects to `/login` on success

### Backend implementation

Main file: `backend/app/routers/auth.py`

The verify endpoint:

- hashes the incoming token using the same helper as sign-up
- looks for a matching record in `email_verification_tokens`
- checks expiry
- checks if the token was already used
- marks:
  - `record.is_used = True`
  - `user.is_verified = True`

### Important fix applied

Earlier, the token looked invalid even when verification actually worked.

Root cause:

- duplicate verification requests were being sent
- the first request succeeded
- the second request saw `is_used=True`
- the UI showed an error

Fix:

- frontend verify page was updated to handle auto-verification better
- backend now returns:

```text
Email already verified. You can log in.
```

instead of treating already-used tokens as an error

## Sign-In Flow

### Summary

Sign-in issues a JWT access token and a refresh token.

### Flow Diagram

Browser (email + password)
    │
    ▼
React Frontend ── POST /api/v1/auth/token (form-urlencoded) ──▶ Vite Proxy
                                                                     │
                                                                     ▼
                                                                 FastAPI
                                                                     │
                                              ┌──────────────────────┤
                                              ▼                      ▼
                                          PostgreSQL             JWT Creation
                                     (lookup user,          (access: 30min HS256,
                                      verify bcrypt,         refresh: 7 days random)
                                      store refresh hash)
                                                                     │
                                                                     ▼
                                                              Zustand auth-store
                                                           (persist to localStorage,
                                                            decode JWT for role)
                                                                     │
                                                                     ▼
                                                              Role-based redirect
                                                          consumer → /app
                                                          seller   → /seller
                                                          admin    → /admin

### Backend rules during login

Main file: `backend/app/routers/auth.py`

The backend:

1. loads the user by email
2. rejects inactive users
3. checks account lockout
4. verifies the password hash
5. rejects login if `is_verified=False`
6. creates:
   - access token
   - refresh token
7. stores the refresh token hash in PostgreSQL

### Access token

Created in `backend/app/services/auth_service.py`.

The access token includes:

- `sub` = user id
- `role`
- `type = access`
- `exp`

### Frontend session handling

Main files:

- `frontend/src/lib/api/auth.ts`
- `frontend/src/store/auth-store.ts`
- `frontend/src/lib/api/client.ts`

The frontend:

- sends login as form-urlencoded
- stores tokens in Zustand
- decodes the access token to determine role
- persists session state in local storage
- redirects based on role

Role redirects:

- consumer -> `/app`
- seller -> `/seller`
- admin -> `/admin`

## Password Reset Flow

### Summary

Password reset uses a 6-digit OTP.

### Flow Diagram

```mermaid
POST /forgot-password { email }
    │
    ▼
Generate 6-digit OTP → SHA-256 hash stored with 10min expiry
    │
    ▼
Celery task → Gmail SMTP → OTP delivered to inbox

POST /reset-password { email, otp, new_password }
    │
    ▼
Verify OTP hash → update password → revoke ALL refresh tokens

### Backend behavior

The OTP:

- is hashed before storage
- expires after 10 minutes

When reset succeeds:

- password is replaced with a newly hashed password
- all refresh tokens for that user are revoked

## Redis and Celery

## Why Redis is used

Redis is used as:

- Celery broker
- Celery result backend

It stores queued jobs so the backend can return immediately without waiting for email delivery.

## Why Celery is used

Email sending is slower and more failure-prone than normal DB writes.

If email were sent directly inside the HTTP request:

- sign-up would be slower
- SMTP failures would directly block the API response
- retries would be harder to manage

With Celery:

- backend queues a job
- backend returns response immediately
- worker processes the email in the background
- retries are automatic

## Celery Worker Configuration

Main file: `backend/app/workers/celery_app.py`

Current config includes:

- Redis broker
- Redis backend
- JSON task serialization
- startup retry enabled
- `email` queue routing
- Windows-specific pool override

Important lines:

```python
task_routes={
    "app.workers.email_tasks.*": {"queue": "email"},
}
```

This means all email tasks go to the `email` queue.

## Windows-specific Celery fix

Problem encountered:

```text
PermissionError: [WinError 5] Access is denied
```

Cause:

- Celery's default `prefork` pool uses `billiard`
- on Windows it can crash with process and semaphore issues

Fix applied:

```python
if sys.platform == "win32":
    celery_app.conf.update(worker_pool="solo")
```

This makes the worker stable on Windows.

## SMTP Email Sending

Main file: `backend/app/workers/email_tasks.py`

The old email implementation used SendGrid.

It was replaced with Python's built-in `smtplib`.

### How it works

1. Build the email using `MIMEMultipart` and `MIMEText`
2. Connect to SMTP server
3. Call `starttls()`
4. Log in with:
   - `SMTP_USERNAME`
   - `SMTP_PASSWORD`
5. Send the email

### Why this change was made

- easier local setup
- no SendGrid dependency
- works well with Gmail App Password

## Fallback behavior in development

If SMTP is not configured, the backend prints the verification URL or OTP to the console.

This is useful for local development before email delivery is fully configured.

## Main Problems Fixed

### 1. CORS issue

Problem:

- browser blocked frontend requests to backend

Fix:

- switched frontend to relative URLs
- used Vite proxy for `/api`

### 2. Register endpoint 500 error

Problem:

- `passlib` with `bcrypt 5.x` caused hashing failure

Fix:

- pinned `bcrypt` to `4.0.1`

### 3. PostgreSQL connection string issue

Problem:

- `asyncpg` rejected managed DB URL params like `sslmode`

Fix:

- normalized DB URL before SQLAlchemy/Alembic usage

### 4. Celery worker crashing

Problem:

- Windows process pool issue

Fix:

- forced `solo` worker pool on Windows

### 5. Ghost Celery workers

Problem:

- stale workers kept responding and consuming tasks unpredictably

Fix:

- killed stale `celery.exe` processes
- restarted a single clean worker

### 6. Verification token looked expired

Problem:

- duplicate requests caused race conditions

Fix:

- frontend verify flow improved
- backend handles already-used token gracefully

### 7. Email delivery not working initially

Problem:

- no SMTP provider configured
- Celery worker not running
- Redis not confirmed

Fix:

- replaced SendGrid with Gmail SMTP
- verified Redis connection
- ran a working Celery worker
- confirmed task success in worker logs

## Important Source Files

### Backend

- `backend/app/routers/auth.py`
  - register
  - verify email
  - login
  - refresh
  - logout
  - forgot password
  - reset password

- `backend/app/workers/celery_app.py`
  - Celery app creation
  - queue routing
  - Windows worker fix

- `backend/app/workers/email_tasks.py`
  - verification email task
  - password reset OTP task
  - SMTP sending

- `backend/app/core/config.py`
  - environment settings

- `backend/app/services/auth_service.py`
  - SHA-256 token hashing
  - JWT creation
  - refresh token helpers

### Frontend

- `frontend/src/features/auth/pages.tsx`
  - login page
  - register page
  - verify email page
  - forgot password page
  - reset password page

- `frontend/src/lib/api/auth.ts`
  - auth API wrappers

- `frontend/src/lib/api/client.ts`
  - Axios client
  - auth interceptors
  - refresh flow

- `frontend/src/store/auth-store.ts`
  - local session persistence
  - role extraction

## Operational Checklist

If auth or email stops working, check in this order:

1. Is backend running on port `8000`?
2. Is frontend running on the expected port?
3. Does `FRONTEND_URL` match that port?
4. Is Redis running?
5. Is Celery worker running?
6. Is Celery using the `solo` pool on Windows?
7. Are SMTP credentials present?
8. Is the Gmail App Password correct?
9. Is the user clicking the newest email, not an older verification link?

## Final Summary

The final working design is:

- frontend sends auth requests through Vite proxy
- FastAPI handles auth and DB writes
- verification and reset emails are queued into Redis
- Celery processes them in the background
- Gmail SMTP sends the actual messages
- verification tokens are stored hashed
- login is blocked until verification succeeds

This gives you:

- a smooth user experience
- safer token handling
- production-style async email processing
- a Windows-compatible local development setup
