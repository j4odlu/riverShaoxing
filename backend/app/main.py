import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import sentry_sdk
from fastapi import FastAPI
from fastapi.routing import APIRoute
from starlette.middleware.cors import CORSMiddleware

from app.api.main import api_router
from app.core.config import settings

FRONTEND_DIR = Path(__file__).parent / "frontend"


def custom_generate_unique_id(route: APIRoute) -> str:
    return f"{route.tags[0]}-{route.name}"


if settings.SENTRY_DSN and settings.FASTAPI_ENV != "development":
    sentry_sdk.init(dsn=str(settings.SENTRY_DSN), enable_tracing=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from app.core.db import engine
    from app.modules.shipping.dispatch import run_scanner

    task = (
        asyncio.create_task(run_scanner(engine))
        if settings.BUSINESS_WORKER_ENABLED
        else None
    )
    try:
        yield
    finally:
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


def create_app() -> FastAPI:
    application = FastAPI(
        lifespan=lifespan,
        title=settings.PROJECT_NAME,
        openapi_url=f"{settings.API_V1_STR}/openapi.json"
        if settings.FASTAPI_ENV == "development" or settings.ENABLE_API_DOCS
        else None,
        docs_url="/docs"
        if settings.FASTAPI_ENV == "development" or settings.ENABLE_API_DOCS
        else None,
        redoc_url="/redoc"
        if settings.FASTAPI_ENV == "development" or settings.ENABLE_API_DOCS
        else None,
        generate_unique_id_function=custom_generate_unique_id,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.FRONTEND_HOST],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(api_router, prefix=settings.API_V1_STR)
    if settings.FASTAPI_ENV == "development":
        from app.api.routes import private

        application.include_router(private.router, prefix=settings.API_V1_STR)
    application.frontend("/", directory=FRONTEND_DIR)
    return application


app = create_app()
