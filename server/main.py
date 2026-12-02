"""Okada Connect API — FastAPI application entry point."""
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

# Load .env from repo root (one level above server/) before reading settings.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

import config.db as db  # noqa: E402
from config import settings  # noqa: E402
from controllers.admin import router as admin_router  # noqa: E402
from controllers.auth import router as auth_router  # noqa: E402
from controllers.customers import router as customer_router  # noqa: E402
from controllers.riders import router as rider_router  # noqa: E402
from controllers.rides import router as rides_router  # noqa: E402
from controllers.users import UPLOAD_DIR  # noqa: E402
from controllers.users import router as users_router  # noqa: E402
from controllers.wallet import router as wallet_router  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("okada")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.validate()
    db.init_db(app)
    yield
    db.close_db()


app = FastAPI(
    title="Okada Connect API",
    lifespan=lifespan,
    docs_url=None if settings.IS_PRODUCTION else "/docs",
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    # Log the real error, never leak internals to the client.
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong. Please try again."})


app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")


@app.get("/api/health")
def health():
    database = "ok"
    try:
        with db.pool.connection() as conn:
            conn.execute("SELECT 1")
    except Exception:
        database = "unavailable"
    return {"status": "ok" if database == "ok" else "degraded", "database": database}


app.include_router(auth_router)
app.include_router(customer_router)
app.include_router(rider_router)
app.include_router(rides_router)
app.include_router(users_router)
app.include_router(wallet_router)
app.include_router(admin_router)


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=int(os.environ.get("PORT", 4000)), reload=False)
