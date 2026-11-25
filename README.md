# descuentos

- `backend/`: FastAPI plus a scraping worker with a Telegram bot (httpx, selectolax, Playwright, aiogram), with uv

## Start

The host needs only **Docker** (Docker Desktop on Windows and macOS) and **make**
(Windows: `winget install ezwinports.make`). Every command runs in a container.

```bash
make up        # database, pgAdmin, migrations and every app
```

- Backend: http://localhost:8000/health
- pgAdmin: http://localhost:<PGADMIN_PORT> (5050 by default). Log in with `PGADMIN_EMAIL` and
  `PGADMIN_PASSWORD`; the database is already listed, and asks once for `DB_PASSWORD`.

Ports and credentials live in the root `.env` (copy `.env.example` on a fresh clone). After
changing it, run `make up` again: a running container keeps the values it started with.

## Commands

Run `make` alone for the full list.

```bash
make lint / typecheck / test-unit / test-int   # what CI runs
make migrate                                   # apply pending migrations
make migration-generate name=AddFoo            # diff the models against the database
make migration-check                           # fail if a model change has no migration
make add-backend pkg=<name>                    # add a dependency (add-backend)
make lock                                      # rewrite the lockfiles after editing a manifest
make build                                     # rebuild after a manifest, Dockerfile or config change
make clean                                     # stop and delete the database volume
```

Editor autocompletion needs the dependencies on the host too: each folder's README says how to
install them there. That copy is for the editor only; the app and the checks use the images.

No infrastructure yet: `/project` adds it with `--terraform` on a new project.
