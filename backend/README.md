# backend

SQLModel and Alembic on Python 3.15, managed with uv, and one process, the worker: scraping rounds
over the JSON API of three VTEX stores (Plaza Vea, Oechsle, Promart) and the promotions page of Real Plaza (httpx, with Playwright in the
optional `browser` service) and a Telegram bot (aiogram). It runs in Docker through the root
Makefile; the `backend-structure` and `migrations` skills say where things go.

## The worker

- Add a store: the `backend-structure` skill, "Adding a store". `STORES` lists the three above.
- Telegram: create a bot with @BotFather, put its token in `TELEGRAM_BOT_TOKEN` in the root `.env`,
  list the chats it may answer in `TELEGRAM_CHAT_IDS` (`[123456]`; an empty list answers nobody),
  then `make up`. Commands: `/start`, `/stop`, `/tiendas`, `/buscar <texto>`, `/categorias`,
  `/ofertas <categoría>`, `/excel [categoría]`, `/temas` and `/tema` (group admins).
- Logs: `docker compose logs -f worker` (one line per store and per round). The worker restarts by
  itself and its healthcheck follows the last finished round (`SCRAPE_ROUND_LIMIT_MINUTES`).
- After a code change: `docker compose restart worker`.

Editor autocompletion only (the app and the checks never use this copy):

```bash
cd backend
uv sync
```
