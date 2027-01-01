from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from starlette.routing import Route

from tms.core.body_limit import BodyLimitMiddleware, LargeBodies
from tms.core.config import Settings, get_settings
from tms.core.db import Database
from tms.core.errors import UnhandledErrorMiddleware, install_error_handlers
from tms.core.registry import feature_modules, import_models
from tms.features.case_transfer.routes import who_may_import
from tms.features.case_transfer.schemas import IMPORT_PATHS
from tms.mcp_server import McpEndpoint, create_mcp_server


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    import_models()
    database = Database(settings.database_url)
    mcp_server = create_mcp_server(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with mcp_server.session_manager.run():
            yield
        database.engine.dispose()

    app = FastAPI(
        title="BBM TMS",
        lifespan=lifespan,
        docs_url="/api/v1/docs",
        openapi_url="/api/v1/openapi.json",
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.database = database
    install_error_handlers(app)

    # The last one added is the outermost.
    app.add_middleware(
        BodyLimitMiddleware,
        max_bytes=settings.max_body_bytes,
        large=LargeBodies(
            path=IMPORT_PATHS,
            # JSON writes quotes and line breaks with an extra character.
            max_bytes=2 * settings.max_import_bytes,
            admit=who_may_import(database, settings),
        ),
    )
    app.add_middleware(UnhandledErrorMiddleware)
    app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.pages_origin_regex,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
        max_age=3600,
    )

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        """Answers as soon as the process is up. Used to wake it.

        It leaves the database alone: a monitor polling this would otherwise
        keep Neon awake and use up its free hours.
        """
        return {"status": "ok"}

    api = APIRouter(prefix="/api/v1")
    for module in feature_modules("routes"):
        api.include_router(module.router)
    app.include_router(api)
    app.router.routes.append(Route("/mcp", endpoint=McpEndpoint(mcp_server, database)))
    return app
