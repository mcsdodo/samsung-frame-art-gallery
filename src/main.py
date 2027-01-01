import logging
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pathlib import Path

from src.api import images, tv, museums, collections
from src.services.thumbnails import initialize_thumbnails
from src.services.tv_client import TVClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize thumbnail cache on startup in background thread."""
    logger.info("Starting Samsung Frame Art Gallery...")
    executor = ThreadPoolExecutor(max_workers=1)
    executor.submit(initialize_thumbnails)

    # Initialize TV client from saved settings
    try:
        tv_client = TVClient.initialize_from_settings()
        if tv_client:
            logger.info(f"TV client initialized for {tv_client.ip}")
        else:
            logger.info("No TV configured, user will need to connect via UI")
    except Exception as e:
        logger.warning(f"Failed to initialize TV client from settings: {e}")
        logger.info("TV will need to be configured via the connection modal")

    yield
    executor.shutdown(wait=False)


app = FastAPI(title="Samsung Frame Art Gallery", lifespan=lifespan)

# API routes
app.include_router(images.router, prefix="/api/images", tags=["images"])
app.include_router(tv.router, prefix="/api/tv", tags=["tv"])
app.include_router(museums.router, prefix="/api/museums/{source}", tags=["museums"])
# For a page of the app that is still open after the update
app.include_router(museums.router, prefix="/api/met", include_in_schema=False)
app.include_router(collections.router, prefix="/api/collections", tags=["collections"])


@app.exception_handler(RequestValidationError)
async def wrong_request(request: Request, e: RequestValidationError):
    """Without the wrong values: JSON has no NaN, so the answer of FastAPI would fail."""
    return JSONResponse({"detail": [{k: error[k] for k in ("type", "loc", "msg")} for error in e.errors()]}, 422)


@app.get("/api/health")
async def health():
    """For the health check of the container. It does not call the TV."""
    return {"status": "ok"}


def spa_file(root: Path, path: str) -> Path:
    """The requested file of the build, or index.html. Files outside the build are never served."""
    index = root / "index.html"
    try:
        file_path = (root / path).resolve()
        if file_path.is_relative_to(root.resolve()) and file_path.is_file():
            return file_path
    except (OSError, ValueError):  # for example a name that is too long, or a null character
        pass
    return index


# Serve static frontend (Vue build output)
static_path = Path(__file__).parent.parent / "static"
if static_path.exists():
    app.mount("/assets", StaticFiles(directory=static_path / "assets"), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        return FileResponse(spa_file(static_path, full_path))
