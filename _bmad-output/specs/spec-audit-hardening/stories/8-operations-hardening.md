# Story 8: Operations hardening

Covers CAP-8 of `../SPEC.md`. The worker runs on a laptop that suspends, reboots and gets Docker restarted, and the database holds every price history and every published offer. Verified in `docker-compose.yml` and the `Makefile`:

- The worker has no `restart` policy and no `init`: after a crash or a Docker restart it stays down until someone runs `make up`, and `docker stop` sends SIGTERM to a Python that is PID 1, where the kernel gives it no default action, so it waits the full 10 s and gets SIGKILL.
- The database publishes `"${DB_PORT:-5433}:5432"`, which binds every interface: on any network the laptop joins, anyone who reaches port 5433 and guesses the password reads the data.
- There is no backup, no restore, and `make clean` deletes the data volume with no question. The only copy of the data is that volume.
- CI never builds the `prod` and `migration` Docker targets, so a manifest or Dockerfile change that breaks them is found at deploy.
- The worker waits for the `browser` service (a 1 GB Playwright image that takes up to two minutes to become healthy) although no store uses it: the three VTEX stores read plain JSON.

## Behavior

- **Worker restarts by itself.** `restart: unless-stopped` and `init: true` on `worker`. `docker stop` ends it in well under 10 s (tini forwards SIGTERM and Python dies on it). A round cut that way loses nothing: since story 1 each offer is recorded as it is sent.
- **Database local only.** The port mapping becomes `"127.0.0.1:${DB_PORT:-5433}:5432"`. The containers reach it by service name, so nothing else changes; pgAdmin is already bound this way.
- **Backup and restore.**
  - `make backup` writes a compressed `pg_dump` of `<DB_NAME>` (custom format) to `backups/<file>.dump`; `file` defaults to `descuentos`. The dump is made inside the database container into a mounted `./backups` folder, so it works the same in `sh`, `cmd` and PowerShell (a `>` redirect in PowerShell 5 re-encodes binary).
  - `make restore file=<name>` loads `backups/<name>.dump` with `pg_restore --clean --if-exists --no-owner` into `<DB_NAME>`. It refuses to run without `file=`.
  - Neither touches the `_test` database. `backups/` goes in `.gitignore`.
- **`make clean` needs a yes.** It stops with a message that says it deletes the database volume, names `make backup`, and says to run `make clean confirm=yes`. Without `confirm=yes` nothing is removed.
- **CI builds the images.** A `make build-images` target runs `docker build --target prod` and `--target migration` on `backend/`; the CI job runs it after the existing steps.
- **The browser leaves the default stack.** The `browser` service gets `profiles: [browser]` and is removed from the worker's `depends_on`. `src/scraping/browser.py` and `BROWSER_WS_ENDPOINT` stay; a store that needs the browser starts it with `docker compose --profile browser up`.

## Data

No model, no migration. New files: `backups/` is created by the first `make backup` (the database service mounts it). Edited: `docker-compose.yml`, `Makefile`, `.gitignore`, `.github/workflows/ci.yml`, and the `docker` skill's doc line for the new targets if it lists them.

## Not changing

- The worker's healthcheck, the migrations service, pgAdmin, the `dev` target the stack runs on. The stack keeps running the `dev` image: switching it to `prod` is a separate decision.
- Unhealthy containers are not restarted: Docker reports `unhealthy` and acts on nothing. An auto-restart companion is not worth a new service for a one-user laptop.
- No scheduled backup. `make backup` is run by hand; a cron or a scheduled task is the owner's call.

## Verification, before it touches the running stack

The running stack carries the live bot token, so none of this starts a second worker with it. In a separate compose project (`-p audit8`, its own empty volume, `DB_PORT=5434`, `TELEGRAM_BOT_TOKEN` empty):

- `docker compose config` shows `restart`, `init`, the `127.0.0.1` binding, and no `depends_on: browser` for the worker.
- The worker of that project starts without the browser; `docker stop` takes under 10 s and the exit code is not 137.
- A `make backup` then `make restore` round trip into a freshly emptied database returns the same row counts for `product` and `sent_offer`.
- `make clean` without `confirm=yes` exits with the message and removes nothing; `make build-images` builds both targets.
- `make lint`, `make typecheck`, `make test-unit`, `make test-int` still pass (no code changes, so this only guards the files that moved).

## Open decisions, for your review

1. **Browser by profile, not deleted.** Putting the service behind a profile is two lines and reversible; deleting it with `browser.py`, the setting and the dependency is cleaner but is a removal the audit did not prove you want. I propose the profile.
2. **`confirm=yes` instead of a typed prompt.** A prompt that reads the keyboard does not exist in all three shells the Makefile promises to support. `make clean confirm=yes` is the portable form and still stops an accidental `make clean`.
3. **`make up` applies this story and every earlier one.** The worker still runs the image from before story 1: `make up` rebuilds it, restarts it (cutting the round in progress, which stories 1 and 5 make safe) and recreates the database container for the new port binding (a few seconds without a database). It also brings in the closed bot of story 6, so check that `TELEGRAM_CHAT_IDS` in the root env file lists the chats that must keep working; I never read that file.
4. **The `.claude` settings and hooks folders need no change** for this story; nothing here touches them.
