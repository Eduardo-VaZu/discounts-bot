---
name: docker
description: How this project runs in Docker - the Dockerfiles, docker-compose.yml, the Makefile and the root .env. Use before creating or changing a Dockerfile, a compose service, a make target or an environment variable, and when a container behaves oddly (stale code, missing variable, old migrations).
---
# Docker

## Dockerfiles: multi-stage

Each service's Dockerfile has the same stages:

- `tools`: the runtime and the package manager, no project files. `make lock` and `make add-*`
  run here with the folder mounted, so a lockfile is written before any image needs one.
- `base`: the manifest and the lockfile.
- `dev`: every dependency, hot reload; compose mounts the source over it.
- `build`: the production build, when the stack compiles.
- `prod`: runtime dependencies only, no tests, not root.
- `migration` (backend): runs the migrations and exits.

Always a `.dockerignore`: dependencies, build output and `.env` never enter the build context.

## Compose

Start order, and each service's check. `make up` runs `up --wait`: it returns once every service is
healthy or done, and fails naming the one that is not.

```
database   healthcheck pg_isready
  ├─ pgadmin     healthcheck GET /misc/ping
  └─ migrations  one-shot, must exit 0
       └─ worker     healthcheck on its heartbeat file (see Scraper services)
```

- **Every long-running service has a healthcheck**, and depends on the services it calls with
  `condition: service_healthy` (`service_completed_successfully` for a one-shot). A bare
  `depends_on: [x]` only waits for x to start, not to work.
- A check uses what the image already has (`python`, `node`, `wget`), never an installed `curl`,
  and `127.0.0.1`, not `localhost`, which can resolve to `::1` while the server listens on IPv4.
- `database` has a healthcheck, and its init script creates `<DB_NAME>_test` beside the app
  database (only when the volume is empty: `make backup`, then `make clean confirm=yes` and
  `make up` to rerun it).
- `database` and `pgadmin` are bound to `127.0.0.1` only, keep it that way: they can open the
  database. `make backup` writes `backups/<file>.dump` (git-ignored) with `docker/database-tools`;
  `make restore file=<name>` loads it. `make clean` refuses without `confirm=yes`.
- `pgadmin` is the one that can open the database. Its server
  list comes from the inline `pgadmin-servers` config, read only on its first start with an empty
  volume: a change there needs `docker compose down` and removing the `pgadmin-data` volume.
- `migrations` is one-shot; the worker waits for `service_completed_successfully`.
- The source folders are mounted, so edits reload without a rebuild.
- One `.env` at the root. Required values are `${VAR:?message}`, optional ones `${VAR:-}`:
  a bare `${VAR}` that is missing becomes `""` and fails late, far from its cause.
- Host ports come from the `.env`; change them there, not in the compose file.
- `<service>-tools` services (profile `tools`) mount a whole folder and exist for `make lock`
  and `make add-*`.

## The Makefile is the interface

Every target is `docker compose run --rm <service> ...`: nothing of the stack is installed on the
host, and CI calls the same targets. A new command is a new target, written so it runs in `cmd`
too: no `test`, `if`, `awk` or `sed` in a recipe; use make's `$(if ...)` and `$(error ...)`.

## Traps

- **Only the mounted folders reload.** A manifest, a lockfile, a Dockerfile or a config file beside
  the source needs `make build` (or `make up`, which rebuilds).
- **Changing the `.env` does not reach a running container.** `make up` recreates what changed.
- **Without the source mount, `migrations` runs the migrations frozen in the image** and reports
  success while the schema stays behind.
- **File watching through Docker Desktop** (Windows and macOS) can miss changes: the dev servers
  here poll.
- **A dependency installed on the host is not in the image.** Use `make add-<folder> pkg=<name>`.
- **CRLF breaks shell scripts in a container.** `.gitattributes` keeps every file LF.

## Windows and macOS

No absolute paths, no host shell scripts: the Makefile calls `docker compose` and nothing else.

## Backend image: Python with uv

- `tools` copies `uv` from `ghcr.io/astral-sh/uv:0.13.9` into `python:3.15-slim`. The virtualenv is
  `/venv` (`UV_PROJECT_ENVIRONMENT`), outside `/app`, so the source mount never hides it, and
  `/venv/bin` is on `PATH`: commands run as `pytest`, `alembic`, `ruff`, not `uv run ...`.
- `dev` runs `uv sync --frozen --no-install-project` (all groups) and runs `python -m src.worker`, which
  does not reload: `docker compose restart worker` after a code change.
- `prod` syncs with `--no-dev`, drops every `tests/` folder and runs as a non-root user; `migration`
  is `prod` running `alembic upgrade head`.
- `make lock` runs `uv lock` and `make add-backend pkg=x` runs `uv add --no-sync x` in
  `backend-tools`, which mounts the whole `backend/`. Then `make build`.
- Compose mounts `backend/src` and `backend/tests`. `pyproject.toml` and `uv.lock` are in the image:
  a change there needs `make build`.
- The backend's URL for SQLAlchemy is `postgresql+psycopg://...`; compose builds it from the `.env`,
  so the password is never written in a URL in a file.

## Scraper services: worker and browser

```
migrations
  └─ worker    healthcheck: python -m src.healthcheck (heartbeat and last finished round)
browser        profile `browser`, off by default: no store uses it (the worker does not wait)
```

- `backend` is not a server: a service of the `tools` profile, the image `make lint`, `test-*` and
  `migrate` run in. `make up` never starts it.
- `worker` is the backend image running `python -m src.worker`: the scraping rounds and the
  Telegram bot. It has no port and no reload: after a code change, `docker compose restart worker`.
  It restarts by itself (`restart: unless-stopped`, `init: true`).
- `browser` (start it with `docker compose --profile browser up`) is
  `mcr.microsoft.com/playwright:v1.65.1-noble` running `playwright run-server`; the
  worker reaches it at `BROWSER_WS_ENDPOINT` (`ws://browser:3000/`). Its version and the Python
  `playwright` package's must match: move them together. The first start downloads the server
  with `npx`, so it needs the network.
- The worker's variables (`TELEGRAM_*`, `SCRAPE_INTERVAL_MINUTES`) come from the root `.env`. An
  empty `TELEGRAM_BOT_TOKEN` is valid: the worker runs without the bot.
