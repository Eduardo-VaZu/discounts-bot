# CLAUDE.md

discounts-bot: separate projects in one repo, each with its own manifest and lockfile, run with
Docker Compose through `make`. No domain yet: add it following the skills.

- `backend/`: FastAPI plus a scraping worker with a Telegram bot (httpx, selectolax, Playwright, aiogram), with uv

## Commands

Every target runs in a container (`docker compose run`); the host needs only Docker and make.
Run `make` alone for the list.

```bash
make up / down / clean        # clean also deletes the database volume
make lint / typecheck         # what CI runs, with test-unit and test-int
make test-unit                # no database
make test-int                 # against <DB_NAME>_test, never the dev database
make migrate                  # apply pending migrations
make migration-generate name=AddFoo
make migration-check          # model and migrations agree, creates no file
make add-backend pkg=<name>   # dependencies: never install on the host (add-backend)
make lock                     # after editing a manifest by hand
```

## Which skill to read

- `ub-mode`: before any code change (feature, bug fix, refactor). The process: failing test first,
  root cause, refactor with proof, a short report.
- `backend-structure`: where a backend file goes, layers, naming, the checklist to add `Foo`.
- `migrations`: any change to a file the ORM maps.
- `docker`: Dockerfiles, `docker-compose.yml`, the Makefile.
- No `terraform` skill: this project has no infrastructure folder.
- BMad Method (`_bmad/`, its skills in `.claude/skills/`): PRD, architecture and stories. Its agents put code where the structure skills above say and work the way `ub-mode` says. `make bmad` installs its latest version.

## Skill roles

Each skill decides one thing; on a clash the owner of that topic wins.

- **Architect** (`backend-structure`, `migrations`, `docker`): where a file
  goes, its shape, names, which test suite.
- **Engineer** (`ub-mode`): the order of work and its proof, inside the architect's shape.
- **Scope**: the request. Build what was asked, never skip a test, a layer or a validation to make it smaller.

A feature: decide the scope and every place it touches → the structure skill says where each piece
goes → `ub-mode`: failing test, smallest code that passes, refactor, `make lint` / `typecheck` /
tests → the structure skill's review checklist → report in two or three lines.

## Hard rules

- **The schema changes only through migrations.** Generate, read the file, apply.
- **No escape hatches:** no `any`-style types, no comments that switch a check off.
- **Never read or print `.env`.** Change `.env.example` and tell the user to update `.env`.
- **Dependencies are installed in containers**, with `make add-<folder>` or `make lock`.
- **`.claude/settings*.json` and `.claude/hooks/` are edited by the user by hand.**
- **Comments in English, short, saying why.**
- **FastAPI plus a scraping worker with a Telegram bot (httpx, selectolax, Playwright, aiogram), with uv:** pyright runs in strict mode with `# type: ignore` disabled: validate untyped data with Pydantic instead of casting; never add `# noqa` or `# pyright: ignore`.
- **FastAPI plus a scraping worker with a Telegram bot (httpx, selectolax, Playwright, aiogram), with uv:** Every model is re-exported from `backend/src/persistency/models/__init__.py`, or Alembic does not see it and generates an empty migration.
- **FastAPI plus a scraping worker with a Telegram bot (httpx, selectolax, Playwright, aiogram), with uv:** A store is a `StoreScraper` in `backend/src/scraping/stores/`, listed in `STORES`: it returns `ScrapedProduct`s and never touches the database, the bot or another store.
- **FastAPI plus a scraping worker with a Telegram bot (httpx, selectolax, Playwright, aiogram), with uv:** Scrape politely: one store at a time, the shared HTTP client, the browser service only when plain HTTP cannot read the store.

## Environment

One `.env` at the root, read by compose. The apps never read it: compose passes each service
its variables. Changing it needs `make up` to recreate the containers.
