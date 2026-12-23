"""Application entry point:  python -m syntra.main"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import uvicorn
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import PlainTextResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .api.routes import ROUTES, on_bad_request
from .config import PROJECT_ROOT, Settings, load_settings
from .db.database import Database
from .db.seed import seed
from .llm.base import LLMProvider, factory
from .orchestrator.orchestrator import Orchestrator
from .services.history import recover_interrupted

FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"


def create_app(settings: Settings | None = None, provider: LLMProvider | None = None) -> Starlette:
    """`provider` is injectable so tests can run without network access."""
    settings = settings or load_settings()
    db = Database(settings.db_path)
    provider = provider or factory(settings)

    @asynccontextmanager
    async def lifespan(app):
        seed(db)                       # creates the schema and demo data on first run
        recover_interrupted(db)
        yield

    routes = list(ROUTES)
    if FRONTEND_DIST.is_dir():
        routes.append(Mount("/", app=StaticFiles(directory=FRONTEND_DIST, html=True)))
    else:
        routes.append(Route("/", lambda r: PlainTextResponse(
            "Frontend not built. In the frontend folder run: npm install && npm run build")))

    app = Starlette(
        routes=routes, lifespan=lifespan,
        # Rejecting unknown Host headers blocks DNS-rebinding attacks on the local server.
        middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", settings.host])],
        exception_handlers={ValueError: on_bad_request, LookupError: on_bad_request})
    app.state.settings = settings
    app.state.db = db
    app.state.orchestrator = Orchestrator(db, provider, settings) if provider else None
    app.state.background = set()
    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = load_settings()
    if not settings.llm_configured:
        logging.warning("ANTHROPIC_API_KEY is not set: data views work, agent commands are disabled.")
    print(f"\n  SYNTRA AI running at http://localhost:{settings.port}\n")
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="warning")


if __name__ == "__main__":
    main()
