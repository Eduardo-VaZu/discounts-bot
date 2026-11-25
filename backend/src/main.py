"""Bootstrap only: builds the app from the routers and the edge mechanism."""

import logging

from fastapi import FastAPI

from src.config import get_settings
from src.routers.health_router import router as health_router
from src.routers.http import register_domain_error_handlers


def create_app() -> FastAPI:
    logging.basicConfig(level=get_settings().log_level.upper())
    app = FastAPI(title="descuentos")
    register_domain_error_handlers(app)
    app.include_router(health_router)
    return app


app = create_app()
