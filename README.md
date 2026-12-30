# discounts-bot

A Telegram bot that tells you when prices drop. A worker scrapes the stores on a schedule, saves
the last price of every product and posts the price drops in a chat and the discounts in the topics
of a forum group, one message per offer as soon as its store is read.

- Stores: Plaza Vea, Oechsle and Promart, read through the JSON API of VTEX, the platform they run on; the mall promotions of Real Plaza, read from its plain HTML (no browser), and Tottus, read from the JSON inside its pages.
- Each offer links to the product and to a "🛒 Agregar" link that puts it in the buyer's cart.
- `backend/`: one worker process in Python with uv (httpx, Playwright, aiogram, SQLModel, Alembic) and PostgreSQL.

## What the bot does

| Command | What it does |
|---|---|
| `/categorias` | Pick a category and see its offers |
| `/ofertas <category>` | Offers of a category, for example `/ofertas bebidas` |
| `/excel` | The offers in an Excel sheet |
| `/buscar <text>` | Search a product, for example `/buscar televisor` |
| `/tiendas` | The stores it checks |
| `/temas`, `/tema` | The topics of a forum group and their rules (admins manage them) |
| `/start`, `/stop` | Start or stop the price-drop alerts |

A topic publishes up to 20 offers an hour, the biggest discounts of each batch first, and every hour
a report with how many it published and its 5 best. An offer that saves under S/ 3, a software
license or a vitamin or supplement is not published. Nor is a product the topic already shows from
another store, unless it is cheaper there, or from the same store at the same price (in Tottus,
only the variants of one article, since several articles may have one name).
`/tema base` creates the topics by rubro, one for the offers up to S/ 1 and one for those over S/ 1
and up to S/ 5, which are then in no other base topic; run again it brings their rules up to date.

A group with topics gets no price-drop alerts apart, since its topics already show those offers.
A chat that says `/stop` stays out until it says `/start`, also after a restart.

## Start

The host needs only **Docker** (Docker Desktop on Windows and macOS) and **make**
(Windows: `winget install ezwinports.make`). Every command runs in a container.

```bash
cp .env.example .env   # first time only, then fill in the values
make up                # database, pgAdmin, migrations and the worker
```

- pgAdmin: http://localhost:<PGADMIN_PORT> (5050 by default). Log in with `PGADMIN_EMAIL` and
  `PGADMIN_PASSWORD`; the database is already listed, and asks once for `DB_PASSWORD`.

`TELEGRAM_CHAT_IDS` in the root `.env` lists the chats the bot answers: with an empty list it
answers nobody. The database is published on `127.0.0.1` only.

A topic the bot can no longer write to (deleted or closed by hand, bot removed or without the
right to post) is paused; `/tema reanudar` brings it back.

Ports and credentials live in the root `.env`. After changing it, run `make up` again: a running
container keeps the values it started with. The worker does not reload on a code change:
run `docker compose restart worker`.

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
make backup                                    # dump the database to backups/descuentos.dump
make restore file=descuentos                   # load backups/descuentos.dump, replacing the data
make clean confirm=yes                         # stop and delete the database volume (backup first)
make build-images                              # build the prod and migration images, as CI does
```

Editor autocompletion needs the dependencies on the host too: each folder's README says how to
install them there. That copy is for the editor only; the app and the checks use the images.

## Adding a store

A store is a `StoreScraper` in `backend/src/scraping/stores/`, listed in `STORES`. It returns
`ScrapedProduct`s and never touches the database or the bot. Stores on VTEX share the same API,
so one scraper class can serve several of them. Scrape politely: stores are read at the same time,
but one request at a time to each, through the shared HTTP client.

## Docs for contributors

`CLAUDE.md` and the skills in `.claude/skills/` say where each file goes and how a change is made.
