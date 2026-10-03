# Docker for BuyKaro — A Beginner's Guide

This guide explains, in simple words, how BuyKaro was put into Docker: every file, every line that matters, and every command we used.

---

## Table of Contents

1. [The Problem Docker Solves](#1-the-problem-docker-solves)
2. [The 5 Words You Must Know](#2-the-5-words-you-must-know)
3. [The Big Picture of BuyKaro in Docker](#3-the-big-picture-of-buykaro-in-docker)
4. [The Backend Dockerfile — Line by Line](#4-the-backend-dockerfile--line-by-line)
5. [The Frontend Dockerfile — Line by Line](#5-the-frontend-dockerfile--line-by-line)
6. [nginx.conf — The Frontend's Traffic Police](#6-nginxconf--the-frontends-traffic-police)
7. [.dockerignore — What NOT to Pack](#7-dockerignore--what-not-to-pack)
8. [docker-compose.yml — The Conductor](#8-docker-composeyml--the-conductor)
9. [The .env Files — Where Keys Live](#9-the-env-files--where-keys-live)
10. [What Happens When You Run `docker compose up`](#10-what-happens-when-you-run-docker-compose-up)
11. [Every Command We Used (and why)](#11-every-command-we-used-and-why)
12. [Pushing to Docker Hub & Sharing](#12-pushing-to-docker-hub--sharing)
13. [Daily Cheat Sheet](#13-daily-cheat-sheet)
14. [Common Problems & Fixes](#14-common-problems--fixes)

---

## 1. The Problem Docker Solves

Before Docker, running BuyKaro on a new computer meant:

- Install Python 3.13 (exact version!)
- Create a venv, `pip install` everything
- Install Node.js, `npm install`
- Install PostgreSQL, create the database
- Install Redis (on Windows we needed Memurai — remember the "Redis connection refused" error?)
- Open **4–5 terminals**: uvicorn, celery worker, celery beat, npm run dev...

If one thing is missing or a different version → **"it works on my machine"** problems.

**Docker's idea:** pack the app *together with everything it needs* (Python, libraries, settings) into a box. That box runs the same way on any computer that has Docker. No Python, Node, Postgres, or Redis installation needed on the computer itself.

---

## 2. The 5 Words You Must Know

| Word | Simple meaning | Real-life analogy |
|---|---|---|
| **Dockerfile** | A text file with step-by-step instructions to build an image | A **recipe** |
| **Image** | The finished, packed box made from the Dockerfile. Read-only. | A **frozen ready meal** |
| **Container** | A running copy of an image | The meal **heated and being eaten** |
| **Docker Compose** | A tool + YAML file that starts many containers together and connects them | The **restaurant manager** who tells every cook what to do |
| **Docker Hub** | An online store for images (like GitHub, but for images) | The **supermarket** where frozen meals are kept |

Two more useful words:

- **Volume** — a storage folder that lives *outside* the container, so data survives when the container is deleted. (Like a fridge — the meal is gone but the leftovers stay.)
- **Port mapping** — connecting a port on your computer to a port inside a container. `5173:80` means "when I open `localhost:5173` on my PC, send it to port `80` inside the container".

> **Key rule:** One image can create many containers. Our backend image is used to run **4** containers (API, migrations, celery worker, celery beat).

---

## 3. The Big Picture of BuyKaro in Docker

BuyKaro has these moving parts:

| Part | What it does | Where it comes from |
|---|---|---|
| **PostgreSQL** | Stores users, products, orders | Official image `postgres:17-alpine` (from Docker Hub — we don't build it) |
| **Redis** | Cache, chat pub/sub, Celery's message queue | Official image `redis:7-alpine` (we don't build it) |
| **migrate** | Runs `alembic upgrade head` once to create DB tables, then exits | **Our backend image** |
| **backend** | FastAPI — all the REST APIs + WebSocket chat | **Our backend image** |
| **celery-worker** | Sends emails, background chat/order tasks | **Our backend image** |
| **celery-beat** | A clock that triggers scheduled tasks (hourly unread recount) | **Our backend image** |
| **frontend** | The React app, served by nginx | **Our frontend image** |

So we only had to write **2 Dockerfiles** (backend + frontend). Postgres and Redis are ready-made.

```
                Your browser
                     │
          http://localhost:5173
                     │
              ┌──────▼──────┐
              │  frontend   │  nginx: serves React files
              │  (nginx)    │  and forwards /api → backend
              └──────┬──────┘
                     │ /api/...
              ┌──────▼──────┐        ┌───────────────┐
              │   backend   │───────►│   postgres    │
              │  (FastAPI)  │        └───────▲───────┘
              └──────┬──────┘                │
                     │                ┌──────┴──────┐
              ┌──────▼──────┐         │   migrate   │ (runs once)
              │    redis    │◄────┐   └─────────────┘
              └──────▲──────┘     │
                     │            │
            ┌────────┴──┐   ┌─────┴───────┐
            │celery-beat│   │celery-worker│
            └───────────┘   └─────────────┘
```

**Files we created:**

```
BuyKaro/
├── docker-compose.yml      ← the conductor (starts all 7 containers)
├── .env                    ← compose settings (your Docker Hub name, DB password...)  [secret, not in git]
├── .env.example            ← template of the above (safe to share)
├── .gitignore              ← tells git to ignore .env
├── backend/
│   ├── Dockerfile          ← recipe for the backend image
│   ├── .dockerignore       ← files NOT to put in the image
│   └── .env                ← app secrets (JWT, Google, Stripe...) [secret, not in git]
└── frontend/
    ├── Dockerfile          ← recipe for the frontend image
    ├── .dockerignore
    └── nginx.conf          ← web server config for the frontend container
```

---

## 4. The Backend Dockerfile — Line by Line

File: `backend/Dockerfile`

```dockerfile
FROM python:3.13-slim
```
**Start from a base image.** We don't build Linux + Python ourselves; we start from the official Python image. `3.13` matches the Python on your PC. `slim` = a smaller version without extra tools (smaller image = faster download).

```dockerfile
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
```
**Set environment variables** inside the image:
- `PYTHONDONTWRITEBYTECODE=1` → don't create `__pycache__` / `.pyc` files (useless in a container).
- `PYTHONUNBUFFERED=1` → print logs **immediately**. Without this, `docker compose logs` may show nothing for a while.
- `PIP_NO_CACHE_DIR=1` → pip doesn't keep downloaded files → smaller image.
- `PIP_DISABLE_PIP_VERSION_CHECK=1` → stops the "new pip version available" warning.

The `\` at the end of a line just means "continued on next line".

```dockerfile
WORKDIR /app
```
**Make `/app` the working folder** inside the container (creates it if missing). Like doing `cd /app`. All following commands run from here.

```dockerfile
COPY requirements.txt .
RUN pip install -r requirements.txt
```
**Copy only `requirements.txt` first, then install packages.**

Why not copy all the code first? Because of **layer caching** — the most important Docker trick:

- Every instruction (`FROM`, `COPY`, `RUN`...) creates a **layer**.
- When you rebuild, Docker reuses a layer if nothing it depends on changed.
- Your code changes often, but `requirements.txt` rarely changes.
- So by copying `requirements.txt` alone first, the slow `pip install` (≈100 seconds in our first build!) is **skipped** on future builds unless you add a new package.

```dockerfile
COPY . .
```
**Copy the rest of the backend code** (the `app/` folder, `alembic/`, `alembic.ini`...) into `/app`. The first `.` = current folder on your PC (`backend/`), the second `.` = current folder in the container (`/app`). Files listed in `.dockerignore` are skipped.

```dockerfile
RUN useradd --create-home --uid 1000 appuser && chown -R appuser /app
USER appuser
```
**Security:** by default, containers run as `root` (the all-powerful admin). If a hacker breaks into the app, they'd be root. So we create a normal user `appuser`, give it ownership of `/app`, and switch to it.

```dockerfile
EXPOSE 8000
```
**Documentation only** — says "this app listens on port 8000". It does **not** open the port to your PC. (That's done by `ports:` in docker-compose.)

```dockerfile
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
```
**The default command** that runs when the container starts. Same as what you typed manually before, with differences:
- `--host 0.0.0.0` → listen on all network interfaces. **Must** be `0.0.0.0` in Docker; `127.0.0.1` would only accept connections from inside the container itself, so nginx couldn't reach it.
- No `--reload` → reload is for development; in a container we want a stable server.
- `--proxy-headers --forwarded-allow-ips "*"` → trust the headers nginx sends (so the backend knows the real client IP and http/https).

> **One image, many jobs:** `CMD` is just the *default*. In docker-compose we override it — the same image runs `alembic upgrade head` for migrate, `celery ... worker` for the worker, and `celery ... beat` for beat.

---

## 5. The Frontend Dockerfile — Line by Line

File: `frontend/Dockerfile`

This one uses a **multi-stage build** — two stages in one file:

1. **Build stage:** use Node.js to turn React/TypeScript code into plain HTML/CSS/JS files (`dist/`).
2. **Runtime stage:** throw away Node.js completely, and just serve those files with nginx.

Why? Node + `node_modules` = hundreds of MB. The final built website is a few MB. Users only need the final files.

### Stage 1 — Build

```dockerfile
FROM node:22-alpine AS build
```
Start from Node.js 22 (same major version as your PC). `alpine` = a tiny Linux. `AS build` gives this stage a name so we can copy from it later.

```dockerfile
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
```
Same caching trick as the backend: copy the package list first, install, *then* copy code.
`npm ci` vs `npm install`: `ci` installs **exactly** the versions in `package-lock.json` (no surprises) and is faster. It's the standard for builds.

```dockerfile
COPY . .
```
Copy all frontend source code (`src/`, `index.html`, configs).

```dockerfile
ARG VITE_STRIPE_PUBLISHABLE_KEY=""
ENV VITE_STRIPE_PUBLISHABLE_KEY=$VITE_STRIPE_PUBLISHABLE_KEY \
    VITE_API_BASE_URL=""
```
- `ARG` = a value you pass **while building** (compose passes it from the root `.env`).
- Vite **bakes** `VITE_*` variables into the JavaScript files at build time. That's why the Stripe key must be given at build time, not when running.
- The Stripe *publishable* key (`pk_...`) is public by design — it's safe in the browser. Never put the *secret* key (`sk_...`) here.
- `VITE_API_BASE_URL=""` → the React app calls `/api/...` on the same address it was loaded from. nginx then forwards it to the backend (see next section).

```dockerfile
RUN npm run build
```
Runs `tsc && vite build` from your `package.json` → creates the `dist/` folder with the final website.

### Stage 2 — Runtime

```dockerfile
FROM nginx:1.27-alpine
```
A **new, fresh** stage starting from nginx (a very fast, tiny web server). Everything from stage 1 (Node, node_modules, source code) is left behind.

```dockerfile
COPY nginx.conf /etc/nginx/conf.d/default.conf
```
Replace nginx's default config with ours.

```dockerfile
COPY --from=build /app/dist /usr/share/nginx/html
```
**The magic line:** copy *only* the built `dist/` folder from the `build` stage into the folder nginx serves files from.

```dockerfile
EXPOSE 80
```
nginx listens on port 80 inside the container. (We don't need `CMD` — the nginx image already has a default command that starts nginx.)

---

## 6. nginx.conf — The Frontend's Traffic Police

File: `frontend/nginx.conf`

In development, **Vite's dev server** did two jobs: serve the React app, and forward `/api` calls to `localhost:8000` (look at the `proxy` part of `vite.config.ts`). In Docker there is no Vite dev server, so **nginx does both jobs**.

```nginx
server {
    listen 80;
    root /usr/share/nginx/html;
    index index.html;
```
Listen on port 80, serve files from the folder where we copied `dist/`.

```nginx
    location /api/ {
        proxy_pass http://backend:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        ...
        proxy_read_timeout 3600s;
    }
```
**Any request starting with `/api/` → forward to the backend.**
- `http://backend:8000` — notice the hostname is **`backend`**, not `localhost`! Inside Docker Compose, every service can reach the others **by their service name**. Docker runs a little DNS for this.
- The `Upgrade`/`Connection` lines allow **WebSockets** to pass through (your chat feature uses `/api/v1/ws/...`).
- `proxy_read_timeout 3600s` keeps chat WebSocket connections alive up to 1 hour of silence.

```nginx
    location = /health {
        proxy_pass http://backend:8000;
    }
```
Forward the health check to the backend too.

```nginx
    location /assets/ {
        expires 1y;
        add_header Cache-Control "public, immutable";
    }
```
Vite names built files like `index-a8f3c2.js` (with a hash). Since the name changes whenever content changes, browsers can cache them for a year → faster site.

```nginx
    location / {
        try_files $uri $uri/ /index.html;
    }
```
**SPA fallback** — very important for React Router. If you open `localhost:5173/products/42` directly, there is no file called `products/42` on disk. This line says "if the file doesn't exist, send `index.html`" — then React Router reads the URL and shows the right page. Without it you'd get a 404 on page refresh.

**Bonus benefit:** browser → nginx → backend all looks like **one address** (`localhost:5173`), so there are no CORS problems, and cookies work normally.

---

## 7. .dockerignore — What NOT to Pack

Files: `backend/.dockerignore`, `frontend/.dockerignore`

Works like `.gitignore`, but for `COPY . .` in the Dockerfile.

**Backend ignores:** `venv/`, `__pycache__/`, `.env`, logs...
**Frontend ignores:** `node_modules/`, `dist/`, `.env`, `.env.local`...

Why it matters:
1. **Security** — `.env` contains your secret keys. If it got copied into the image and you pushed to Docker Hub, **anyone could download your keys**. `.dockerignore` prevents this.
2. **Size & speed** — `venv/` and `node_modules/` are huge, and they're built for Windows anyway. The image installs its own Linux versions.
3. **Correctness** — a Windows `node_modules` would break inside a Linux container.

---

## 8. docker-compose.yml — The Conductor

File: `docker-compose.yml` (project root)

A Dockerfile builds **one** image. Compose answers: *which* containers to run, *in what order*, *with what settings*, and *how they connect*. Without Compose you'd type 7 long `docker run` commands by hand.

It's written in **YAML** — indentation (spaces) matters, like Python.

### 8.1 The shared backend settings (anchor)

```yaml
x-backend-common: &backend-common
  image: ${DOCKERHUB_USERNAME:-sirajkazim}/buykaro-backend:${TAG:-latest}
  env_file:
    - ./backend/.env
  environment:
    DATABASE_URL: postgresql+asyncpg://${POSTGRES_USER:-postgres}:${POSTGRES_PASSWORD:-postgres}@postgres:5432/${POSTGRES_DB:-buykaro}
    REDIS_URL: redis://redis:6379/0
    FRONTEND_URL: ${FRONTEND_URL:-http://localhost:5173}
  restart: unless-stopped
```

Four services (migrate, backend, celery-worker, celery-beat) need the **same** settings. Instead of copy-pasting 4 times:
- `x-backend-common` — any key starting with `x-` is ignored by Compose; it's just a place to store reusable stuff.
- `&backend-common` — a YAML **anchor** = "save this block under the name backend-common".
- Later, `<<: *backend-common` = "paste that block here".

Line by line:
- `image:` — the image name. `${DOCKERHUB_USERNAME:-sirajkazim}` means "use the `DOCKERHUB_USERNAME` value from `.env`; if not set, use `sirajkazim`". So the name becomes `sirajkazim/buykaro-backend:latest`. The format is always `username/repository:tag`.
- `env_file: ./backend/.env` — load all your app secrets (JWT, Google, Stripe, SMTP) into the container **when it starts**. They are never inside the image.
- `environment:` — set/override specific variables. Your `backend/.env` says `localhost:5432` for Postgres — but inside a container, `localhost` means *the container itself*, not your PC! So we override:
  - `DATABASE_URL` → host is `postgres` (the service name)
  - `REDIS_URL` → host is `redis` (the service name)
- `restart: unless-stopped` — if the container crashes (or your PC reboots and Docker Desktop starts), restart it automatically, unless you stopped it yourself.

### 8.2 postgres

```yaml
  postgres:
    image: postgres:17-alpine
    environment:
      POSTGRES_USER: ${POSTGRES_USER:-postgres}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-postgres}
      POSTGRES_DB: ${POSTGRES_DB:-buykaro}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5433:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER:-postgres} -d ${POSTGRES_DB:-buykaro}"]
      interval: 5s
      timeout: 5s
      retries: 10
```
- `image: postgres:17-alpine` — official image, no Dockerfile needed. Version 17 matches your local install.
- `environment:` — the official image reads these on first start and **creates the user and the `buykaro` database automatically**.
- `volumes: postgres_data:/var/lib/postgresql/data` — Postgres saves its data in `/var/lib/postgresql/data`. We store that folder in a named volume `postgres_data`, so **your data survives** `docker compose down` and even deleting the container.
- `ports: "5433:5432"` — format is `"YOUR_PC_PORT:CONTAINER_PORT"`. We use 5433 on your PC because your local Postgres already uses 5432. Now you can connect pgAdmin/DBeaver to `localhost:5433`. (Other containers still use `postgres:5432` internally.)
- `healthcheck:` — every 5 seconds, run `pg_isready` to ask "are you ready to accept connections?". A container being *started* ≠ the database being *ready* (Postgres needs a few seconds to boot). Other services wait for "healthy".

### 8.3 redis

```yaml
  redis:
    image: redis:7-alpine
    command: ["redis-server", "--appendonly", "yes"]
    volumes:
      - redis_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
```
- Official Redis 7 image — this **replaces Memurai**. No more "connection refused on 6379".
- `--appendonly yes` — save data to disk so it survives restarts.
- Healthcheck: `redis-cli ping` → Redis replies `PONG` when ready.
- No `ports:` → Redis is only reachable by other containers, not from your PC. Nothing outside needs it (more secure).

### 8.4 migrate

```yaml
  migrate:
    <<: *backend-common
    build: ./backend
    command: ["alembic", "upgrade", "head"]
    restart: "no"
    depends_on:
      postgres:
        condition: service_healthy
```
- `<<: *backend-common` — paste the shared settings (image, env, etc.).
- `build: ./backend` — "build the image from `backend/Dockerfile`". We put `build` on just this one service; since all 4 backend services share the same `image:` name, building once covers all of them.
- `command:` — overrides the Dockerfile's `CMD`. Instead of starting uvicorn, it creates/updates the DB tables.
- `restart: "no"` — it's a one-time job. When finished, it exits with code 0 (success) and should stay stopped.
- `depends_on ... service_healthy` — don't start until Postgres is truly ready.

### 8.5 backend

```yaml
  backend:
    <<: *backend-common
    depends_on:
      migrate:
        condition: service_completed_successfully
      redis:
        condition: service_healthy
    ports:
      - "8000:8000"
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]
```
- Uses the Dockerfile's default `CMD` (uvicorn).
- `depends_on`: wait until **migrations finished successfully** AND **Redis is healthy**. Your `main.py` connects to Redis at startup — this is exactly what crashed earlier when Redis wasn't running. Now the order is guaranteed.
- `ports: "8000:8000"` — exposed so `stripe listen --forward-to localhost:8000/...` and the API docs at `http://localhost:8000/docs` work from your PC.
- `healthcheck:` — calls your `/health` endpoint (which also pings Redis). `docker compose ps` shows `(healthy)` when it works.

### 8.6 celery-worker & celery-beat

```yaml
  celery-worker:
    <<: *backend-common
    command: ["celery", "-A", "app.workers.celery_app", "worker", "--loglevel=info", "-Q", "email"]

  celery-beat:
    <<: *backend-common
    command: ["celery", "-A", "app.workers.celery_app", "beat", "--loglevel=info", "--schedule", "/tmp/celerybeat-schedule"]
```
- Same backend image, different command.
- Worker: listens on the `email` queue (in `celery_app.py`, all tasks are routed to `email`).
- Beat: the scheduler. `--schedule /tmp/...` — beat writes a small state file; `/tmp` is always writable by our non-root `appuser`.
- Note: on Windows, `celery_app.py` forces the `solo` pool because of a Windows bug. Inside Docker it's **Linux**, so Celery uses its normal, faster `prefork` pool automatically.

### 8.7 frontend

```yaml
  frontend:
    image: ${DOCKERHUB_USERNAME:-sirajkazim}/buykaro-frontend:${TAG:-latest}
    build:
      context: ./frontend
      args:
        VITE_STRIPE_PUBLISHABLE_KEY: ${VITE_STRIPE_PUBLISHABLE_KEY:-}
    depends_on:
      - backend
    ports:
      - "5173:80"
```
- `build.context: ./frontend` — build from `frontend/Dockerfile`.
- `args:` — passes the Stripe publishable key from the root `.env` into the Dockerfile's `ARG`.
- `ports: "5173:80"` — open `localhost:5173` → nginx on port 80. We kept **5173** (same as `npm run dev`) so `FRONTEND_URL` and your **Google OAuth redirect URL** (`http://localhost:5173/api/v1/auth/google/callback`) didn't need any change in Google Cloud Console.

### 8.8 volumes

```yaml
volumes:
  postgres_data:
  redis_data:
```
Declares the named volumes. Docker stores them somewhere safe on your disk (managed by Docker Desktop). See them with `docker volume ls`.

---

## 9. The .env Files — Where Keys Live

There are **two** `.env` files with different jobs:

| File | Read by | Contains | In git? | In image? |
|---|---|---|---|---|
| `.env` (root) | **Docker Compose** itself (automatically, for `${...}` values) | Docker Hub username, tag, Postgres user/password, Stripe **publishable** key | ❌ No | ❌ No |
| `backend/.env` | The **backend containers** at runtime (via `env_file:`) | SECRET_KEY, Google client secret, Stripe **secret** key, SMTP password... | ❌ No | ❌ No |
| `.env.example` (root) | Humans | Template with empty/fake values | ✅ Yes | ❌ No |
| `backend/.env.example` | Humans | Template with empty/fake values | ✅ Yes | ❌ No |

**The golden rule:** images are public-ish (anyone can pull from Docker Hub). **Secrets go in at run time, never at build time.** This is why the images contain no keys and each person who runs BuyKaro supplies their own `backend/.env`.

---

## 10. What Happens When You Run `docker compose up`

Step by step, what you saw in the terminal:

```
1. Compose reads docker-compose.yml + root .env
2. Creates a private network "buykaro_default" (so services can find each other by name)
3. Creates volumes postgres_data, redis_data (only first time)
4. Starts postgres and redis              → waits until both are "healthy"
5. Starts migrate                         → runs alembic 001 → 006 → exits (0)
6. Starts backend + celery-worker         → (they waited for migrate to finish)
   Starts celery-beat                     → (waited only for redis)
7. Starts frontend                        → nginx is up on localhost:5173
```

Container names look like `buykaro-backend-1` = `<project folder>-<service>-<number>`.

---

## 11. Every Command We Used (and why)

### Starting Docker
```powershell
# Docker Desktop must be running (whale icon in the system tray).
# Check that the Docker engine is alive:
docker info
```

### Checking the compose file
```powershell
docker compose config --quiet
```
Validates `docker-compose.yml` (syntax, variables). No output = OK. Drop `--quiet` to see the final file with all `${...}` values filled in — great for debugging.

### Building the images
```powershell
docker compose build
```
Reads each `build:` section, runs the Dockerfiles, and names the images `sirajkazim/buykaro-backend:latest` and `sirajkazim/buykaro-frontend:latest`.
- First build: slow (~2 min — downloading Python, pip install, npm ci).
- Later builds: fast thanks to layer caching.
- Add `--progress=plain` to see the full detailed log.
- Add `--no-cache` to force a completely fresh build if something is weird.

### Starting everything
```powershell
docker compose up -d
```
- Creates and starts all containers in the right order.
- `-d` = **detached**: runs in the background and gives you your terminal back. Without `-d`, logs stream in your terminal and `Ctrl+C` stops everything.
- `docker compose up -d --build` = build first, then start (use after code changes).

### Seeing what's running
```powershell
docker compose ps        # running containers
docker compose ps -a     # also stopped ones (e.g. migrate, which exits on purpose)
```

### Reading logs
```powershell
docker compose logs migrate              # all logs of one service
docker compose logs backend --tail 10    # only the last 10 lines
docker compose logs -f backend           # follow live (Ctrl+C to stop watching)
docker compose logs -f                   # all services, live
```

### Testing it works
```powershell
Invoke-WebRequest http://localhost:5173/health -UseBasicParsing   # → {"status":"ok",...}
```
Or just open http://localhost:5173 in the browser, and http://localhost:8000/docs for the API docs.

### Stopping
```powershell
docker compose down       # stop & remove containers + network. DATA IS KEPT (volumes stay).
docker compose down -v    # ⚠ also deletes volumes = your database is wiped!
docker compose stop       # just pause containers (don't remove them)
```

### Getting inside a container
```powershell
docker compose exec backend sh                                  # open a shell inside the backend
docker compose exec postgres psql -U postgres -d buykaro         # open the database console
docker compose exec redis redis-cli                              # open the Redis console
```
Type `exit` to leave. Great for exploring and debugging.

### Images & cleanup
```powershell
docker images                         # list images on your PC
docker volume ls                      # list volumes
docker rmi <image-name>               # delete an image
docker system prune                   # delete unused stuff (stopped containers, dangling images)
```

---

## 12. Pushing to Docker Hub & Sharing

### Push (you, once per release)
Run from the project root (`D:\Portfolio Projects\BuyKaro`):
```powershell
docker compose build                 # make sure images are up to date
docker login -u sirajkazim           # use a Docker Hub access token as the password
docker compose push                  # uploads both images
```
Result on Docker Hub:
- `sirajkazim/buykaro-backend:latest`
- `sirajkazim/buykaro-frontend:latest`

Postgres and Redis are **not** pushed — they're already on Docker Hub as official images.

**Versions:** set `TAG=v1` in the root `.env`, then build + push again → creates `:v1` images. Good practice so people can stay on a known-good version.

### Why two images and not one big one?
Docker's rule is **one process per container**:
- Backend needs Python; frontend only needs nginx → separate small images instead of one heavy one.
- Change only React? Rebuild & push only the frontend.
- Need more email power? `docker compose up -d --scale celery-worker=3`.
- If the worker crashes, only it restarts; the website stays up.

### How someone else runs BuyKaro
They **don't** run backend and frontend separately — Compose does it all. They need 3 small files (easiest: clone your GitHub repo):

```powershell
git clone https://github.com/<you>/BuyKaro.git
cd BuyKaro
copy .env.example .env
copy backend\.env.example backend\.env      # fill in THEIR OWN keys
docker compose pull                          # download images (no building, no Python/Node needed)
docker compose up -d                         # start all 7 containers
```

`docker compose pull` vs `docker compose build`:
- **build** = cook the meal from the recipe (needs source code). *You* do this.
- **pull** = buy the frozen meal from the supermarket (Docker Hub). *Others* do this.

### Where do they get keys?
| Key | How |
|---|---|
| `SECRET_KEY`, `WEBHOOK_SECRET` | Any random string (`openssl rand -hex 32`) |
| `GOOGLE_CLIENT_ID/SECRET` | Their own Google Cloud OAuth app (or dummy text → app runs, Google login won't) |
| Stripe keys | Their own free Stripe **test** account |
| `SMTP_*` | Their own Gmail App Password (or blank → no emails) |
| `DATABASE_URL`, `REDIS_URL` | Nothing — Compose sets these automatically |

---

## 13. Daily Cheat Sheet

| I want to... | Command |
|---|---|
| Start BuyKaro | `docker compose up -d` |
| Stop BuyKaro (keep data) | `docker compose down` |
| Apply my code changes | `docker compose up -d --build` |
| Rebuild only frontend | `docker compose up -d --build frontend` |
| See what's running | `docker compose ps` |
| Watch backend logs | `docker compose logs -f backend` |
| Restart one service | `docker compose restart celery-worker` |
| Open a DB console | `docker compose exec postgres psql -U postgres -d buykaro` |
| Run migrations again | `docker compose run --rm migrate` |
| Push new version | `docker compose build` → `docker compose push` |
| Wipe everything incl. DB | `docker compose down -v` ⚠ |

---

## 14. Common Problems & Fixes

| Problem | Cause | Fix |
|---|---|---|
| `error during connect ... docker engine` | Docker Desktop isn't running | Open Docker Desktop, wait for the whale icon to be steady |
| `port is already allocated` (5173 or 8000) | `npm run dev` or local uvicorn is still running | Stop them (Ctrl+C in their terminals), or change the left side of `ports:` |
| Backend can't reach DB / Redis | Using `localhost` inside a container | Use service names `postgres` / `redis` (already done in compose) |
| `migrate` shows `Exited (1)` | Migration failed | `docker compose logs migrate` to read the error |
| Code changes don't show up | Image wasn't rebuilt | `docker compose up -d --build` |
| Stripe payment form says key missing | Stripe pk wasn't present at build time | Set `VITE_STRIPE_PUBLISHABLE_KEY` in root `.env`, then `docker compose up -d --build frontend` |
| Database is empty in Docker | Docker Postgres is a **new** database, separate from your local one | Copy data: `pg_dump -U postgres -d buykaro --data-only -f dump.sql` then `Get-Content dump.sql \| docker compose exec -T postgres psql -U postgres -d buykaro` |
| Backend logs full of SQL | `DEBUG=true` in `backend/.env` | Set `DEBUG=false`, then `docker compose up -d` |
| `docker compose push` → denied | Not logged in, or wrong username | `docker login -u sirajkazim`; check `DOCKERHUB_USERNAME` in root `.env` |

---

**Summary in one breath:** A **Dockerfile** is a recipe → `docker compose build` cooks it into an **image** → `docker compose up` runs images as **containers**, wired together by **docker-compose.yml** → `docker compose push` puts your images on **Docker Hub** → anyone with the compose file + their own `.env` runs `docker compose pull && docker compose up -d` and gets the whole BuyKaro stack.
