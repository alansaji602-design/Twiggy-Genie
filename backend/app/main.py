"""Twiggy backend: the REST API under /api and the MCP server at /mcp, in one app."""

import logging
from contextlib import asynccontextmanager

import anyio
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app import db
from app.api import accounts, genie, shop
from app.catalog import catalog
from app.config import settings
from app.domain.errors import AppError
from app.mcp_server import http_app, mcp

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
for noisy in ("httpx", "httpx2", "mcp"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
log = logging.getLogger("twiggy")

mcp_app = http_app()


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        await anyio.to_thread.run_sync(catalog)  # connect, create tables, seed, warm the cache
    except Exception:
        log.exception("Database is not ready. /api/health will report it.")
    async with mcp.session_manager.run():
        yield
    db.close()


app = FastAPI(title="Twiggy API", version="2.0.0", lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


@app.exception_handler(AppError)
async def business_error(_: Request, error: AppError) -> JSONResponse:
    return JSONResponse({"error": error.as_dict()}, status_code=error.status)


@app.exception_handler(RequestValidationError)
async def bad_input(_: Request, error: RequestValidationError) -> JSONResponse:
    first = error.errors()[0]
    where = ".".join(str(part) for part in first["loc"] if part != "body")
    message = f"{where}: {first['msg']}" if where else first["msg"]
    return JSONResponse({"error": {"code": "BAD_INPUT", "message": message, "next_step": ""}},
                        status_code=422)


@app.exception_handler(Exception)
async def unexpected(_: Request, error: Exception) -> JSONResponse:
    log.error("Unhandled error", exc_info=error)
    return JSONResponse({"error": {"code": "INTERNAL_ERROR", "message": "Something went wrong.",
                                   "next_step": "Try again in a moment."}}, status_code=500)


@app.get("/api/health", tags=["Health"])
def health() -> JSONResponse:
    try:
        with db.transaction() as conn:
            counts = conn.execute("SELECT (SELECT count(*) FROM restaurants) AS restaurants, "
                                  "(SELECT count(*) FROM dishes) AS dishes").fetchone()
    except Exception as error:
        log.error("Health check failed: %s", error)
        return JSONResponse({"status": "database unavailable"}, status_code=503)
    return JSONResponse({"status": "ok", **counts,
                         "models": [p.model for p in settings.llm_providers] or ["rules only"]})


app.include_router(accounts.router)
app.include_router(shop.router)
app.include_router(genie.router)


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"],
               include_in_schema=False)
def unknown_route(path: str):
    raise AppError("NOT_FOUND", f"There is no /api/{path}.", status=404)


app.mount("/", mcp_app)  # last, so it only sees paths the API did not claim
