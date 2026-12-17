# descuentos: every target runs in a container, so the host needs only Docker and make.
# Windows: winget install ezwinports.make. Run `make` alone to list the targets.
# Recipes call docker compose and nothing else, so they work the same in cmd, PowerShell and sh.

# CI has no terminal, so compose must not ask for one.
RUN := docker compose run --rm $(if $(CI),-T)

.DEFAULT_GOAL := help
.PHONY: help up down clean backup restore build-images build logs ps test sh-backend lint typecheck test-unit test-int migrate migration-generate migration-check lock-backend add-backend lock bmad

help:
	$(info descuentos - targets:)
	$(info   make up                    build and start everything in the background)
	$(info   make down                  stop the containers, keep the data)
	$(info   make clean confirm=yes     stop and DELETE the database volume: make backup first)
	$(info   make backup                dump the database to backups/<file>.dump: file=name, default descuentos)
	$(info   make restore file=<name>   load backups/<name>.dump into the database, replacing it)
	$(info   make build-images          build the prod and migration images, as CI does)
	$(info   make build                 rebuild the images: after a manifest, Dockerfile or config change)
	$(info   make logs                  follow the logs of every service)
	$(info   make ps                    list the containers)
	$(info   make test                  unit and integration tests)
	$(info   make lint                      lint)
	$(info   make typecheck                 typecheck)
	$(info   make test-unit                 unit tests, no database)
	$(info   make test-int                  integration tests against <DB_NAME>_test)
	$(info   make migrate                   apply pending migrations)
	$(info   make migration-generate        diff the models against the database: make migration-generate name=AddFoo)
	$(info   make migration-check           fail if a model change has no migration)
	$(info   make lock-backend              write backend's lockfile from its manifest)
	$(info   make add-backend               add a dependency to backend: make add-backend pkg=<name>)
	$(info   make lock                      write every lockfile (a new project starts here))
	$(info   make bmad                      install the latest BMad Method: make bmad lang=Spanish [doc_lang=English])
	@exit 0

up:
	docker compose up -d --build --wait

down:
	docker compose down

# The data lives only in that volume: asking for it by name stops a stray `make clean`.
clean:
	$(if $(filter yes,$(confirm)),,$(error make clean DELETES the database volume. Run make backup first, then make clean confirm=yes))
	docker compose down -v --remove-orphans

backup:
	docker compose exec -T database sh /scripts/backup.sh $(or $(file),descuentos)

restore:
	$(if $(file),,$(error usage: make restore file=<name>, for backups/<name>.dump))
	docker compose exec -T database sh /scripts/restore.sh $(file)

build-images:
	docker build --target prod -t descuentos-backend:prod backend
	docker build --target migration -t descuentos-backend:migration backend

build:
	docker compose build

logs:
	docker compose logs -f

ps:
	docker compose ps

test: test-unit test-int

sh-backend:
	$(RUN) --no-deps --entrypoint sh backend

lint:
	$(RUN) --no-deps --entrypoint sh backend -c "ruff check . && ruff format --check ."

typecheck:
	$(RUN) --no-deps --entrypoint sh backend -c "pyright"

test-unit:
	$(RUN) --no-deps --entrypoint sh backend -c "pytest src"

test-int:
	$(RUN) --entrypoint sh backend -c "pytest tests/integration"

migrate:
	$(RUN) --entrypoint sh backend -c "alembic upgrade head"

migration-generate:
	$(if $(name),,$(error usage: make migration-generate name=<value>))
	$(RUN) --entrypoint sh backend -c "alembic upgrade head && alembic revision --autogenerate -m $(name)"

migration-check:
	$(RUN) --entrypoint sh backend -c "alembic upgrade head && alembic check"

lock-backend:
	$(RUN) --no-deps --build --entrypoint sh backend-tools -c "uv lock"

add-backend:
	$(if $(pkg),,$(error usage: make add-backend pkg=<name>))
	$(RUN) --no-deps --build --entrypoint sh backend-tools -c "uv add --no-sync $(pkg)"
	docker compose build backend

lock: lock-backend

# lang: the language BMAD talks to you in. doc_lang: the language of what it writes into the project.
# make bmad lang=Spanish chats in Spanish and keeps the project in English.
lang ?= English
doc_lang ?= English
bmad:
	$(RUN) --no-deps bmad npx --yes bmad-method@latest install --directory . --modules bmm --tools claude-code --user-name "$(or $(USER),$(USERNAME),dev)" --communication-language "$(lang)" --document-output-language "$(doc_lang)" --yes
