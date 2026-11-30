import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.routes.api import router
from backend.services.collector import Collector
from database.connection import connect
from database.repository import Repository


def create_app(path=None):
    @asynccontextmanager
    async def lifespan(app):
        engine, sessions = connect(path)
        repo = Repository(sessions)
        repo.recover()
        app.state.repo = repo
        app.state.collector = Collector(repo)
        app.state.discovery_lock = asyncio.Lock()
        try:
            yield
        finally:
            await app.state.collector.stop()
            engine.dispose()

    app = FastAPI(
        title="NetPulse",
        version="1.0.0",
        description="Local IPv4 monitoring and evidence-based fault diagnosis.",
        lifespan=lifespan,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def local_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if (
            request.method not in ("GET", "HEAD", "OPTIONS")
            and origin
            and origin != f"{request.url.scheme}://{request.headers.get('host')}"
        ):
            return JSONResponse(
                {"detail": "Control requests must originate from the local API or dashboard server"},
                status_code=403,
            )
        return await call_next(request)

    app.include_router(router)
    return app


app = create_app()
