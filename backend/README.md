# backend

FastAPI, SQLModel and Alembic on Python 3.15, managed with uv, plus the worker: scraping rounds
(httpx, selectolax, Playwright in the `browser` service) and a Telegram bot (aiogram). It runs in
Docker through the root Makefile; the `backend-structure` and `migrations` skills say where things go.

## The worker

- Add a store: the `backend-structure` skill, "Adding a store". A new project scrapes none.
- Telegram: create a bot with @BotFather, put its token in `TELEGRAM_BOT_TOKEN` in the root `.env`,
  `make up`, send `/start` to the bot and put the chat id it answers in `TELEGRAM_CHAT_IDS`
  (`[123456]`), then `make up` again. Commands: `/start`, `/tiendas`, `/buscar <texto>`.
- Logs: `docker compose logs -f worker`. After a code change: `docker compose restart worker`.

Editor autocompletion only (the app and the checks never use this copy):

```bash
cd backend
uv sync
```
