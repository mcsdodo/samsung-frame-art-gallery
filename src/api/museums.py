import asyncio
import base64
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from src.services import tv_uploads
from src.services.image_processor import generate_preview, process_for_tv
from src.services.museums import MUSEUMS, Filters, Museum, MuseumBusyError, MuseumError
from src.services.preview_cache import get_preview_cache
from src.services.tv_client import get_tv_client, keys_on_tv, TVClient

_LOGGER = logging.getLogger(__name__)

# Mounted at /api/museums/{source}, and at the old address /api/met
router = APIRouter()

Page = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


def find_museum(request: Request) -> Museum:
    museum = MUSEUMS.get(request.path_params.get("source", "met"))
    if museum is None:
        raise HTTPException(status_code=404, detail="Unknown museum")
    return museum


AnyMuseum = Annotated[Museum, Depends(find_museum)]


def http_error(e: Exception) -> HTTPException:
    """The message of a museum for the user. 503: the museum is busy, 502: something else."""
    if not isinstance(e, MuseumError):
        _LOGGER.error("The answer of the museum is not valid", exc_info=e)
        e = "The app cannot read the answer of the museum"
    return HTTPException(status_code=503 if isinstance(e, MuseumBusyError) else 502, detail=str(e))


def require_tv_client() -> TVClient:
    """Get TV client or raise 503 if not configured."""
    client = get_tv_client()
    if client is None:
        raise HTTPException(status_code=503, detail="No TV configured")
    return client


@router.get("/departments")
async def get_departments(museum: AnyMuseum):
    """The departments for the filter. Empty if the museum does not have this filter."""
    try:
        return {"departments": await asyncio.to_thread(museum.departments)}
    except Exception as e:
        raise http_error(e)


@router.get("/search")
async def search(
    museum: AnyMuseum, q: str = "", department_id: int = None, medium: str = None, type: str = None,
    highlights: bool = False, page: Page = 1, page_size: PageSize = 48
):
    """Search artworks. All filters are optional. Without q: the start page of the museum."""
    filters = Filters(department_id=department_id, medium=medium, type=type, highlights=highlights)
    query = q.strip()
    try:
        result = await asyncio.to_thread(museum.search, "" if query == "*" else query, filters, page, page_size)
    except Exception as e:
        raise http_error(e)
    on_tv = keys_on_tv(museum.id)
    for obj in result["objects"]:
        obj["on_tv"] = str(obj["object_id"]) in on_tv
    return result


class PreviewRequest(BaseModel):
    object_ids: list[int]
    crop_percent: int = 0
    matte_percent: int = 10


class UploadRequest(PreviewRequest):
    display: bool = False


@router.post("/preview")
async def preview_artwork(museum: AnyMuseum, request: PreviewRequest):
    """Generate previews of the processed artworks. Skips the ones that fail, if not all fail."""
    cache = get_preview_cache()
    settings = (request.crop_percent, request.matte_percent)
    slots = asyncio.Semaphore(5)

    def load(object_id: int):
        artwork = museum.get(object_id)
        if artwork is None:
            return None
        # The museum id makes it different from the path of a local file
        key = f"{museum.id}:{object_id}"
        images = cache.get(key, *settings)
        if not images:
            images = generate_preview(museum.load_image(artwork, small=True), *settings)
            cache.set(key, *settings, *images)
        original, processed = (f"data:image/jpeg;base64,{base64.b64encode(i).decode()}" for i in images)
        return {
            "source": museum.id, "id": object_id, "name": artwork["title"],
            "original_url": original, "processed_url": processed
        }

    async def load_one(object_id: int):
        async with slots:
            return await asyncio.to_thread(load, object_id)

    results = await asyncio.gather(*map(load_one, request.object_ids), return_exceptions=True)
    previews = [r for r in results if isinstance(r, dict)]
    errors = [r for r in results if isinstance(r, MuseumError)]
    if errors and not previews:
        raise http_error(errors[0])
    return {"previews": previews}


@router.post("/upload")
async def upload_artwork(museum: AnyMuseum, request: UploadRequest):
    """Download artworks, process them, and upload them to the TV."""
    tv_client = require_tv_client()
    slots = asyncio.Semaphore(5)

    def failed(object_id: int, error, retry: bool = False) -> dict:
        # retry: the app can send it again by itself
        return {
            "source": museum.id, "object_id": object_id, "success": False, "error": str(error), "retry": retry
        }

    async def fetch_and_process(object_id: int) -> dict:
        async with slots:
            try:
                artwork = await asyncio.to_thread(museum.get, object_id)
                if not artwork:
                    return failed(object_id, "The museum does not have a free image of this artwork")
                image = await asyncio.to_thread(museum.load_image, artwork)
            except MuseumError as e:
                return failed(object_id, f"Could not load the image from the museum: {e}", retry=True)
            except Exception as e:
                return failed(object_id, e)
            try:
                data = await asyncio.to_thread(process_for_tv, image, request.crop_percent, request.matte_percent)
            except Exception as e:
                return failed(object_id, e)
            return {"object_id": object_id, "data": data, "title": artwork["title"]}

    items = await asyncio.gather(*map(fetch_and_process, request.object_ids))

    # Upload sequentially (TV may not handle parallel uploads well)
    results = []
    # Display the last image that is ready, also if a later one failed
    last_ready = max((i for i, item in enumerate(items) if "data" in item), default=-1)
    for i, item in enumerate(items):
        if "data" not in item:
            results.append(item)
            continue
        object_id, title = item["object_id"], item["title"]
        try:
            result = await asyncio.to_thread(
                tv_client.upload_artwork, item["data"], request.display and i == last_ready,
                tv_uploads.Origin(title, museum.id, str(object_id))
            )
            results.append({
                "source": museum.id, "object_id": object_id, "success": True,
                "content_id": result.get("content_id"), "title": title
            })
        except Exception as e:
            results.append(failed(object_id, e, getattr(e, "retry", False)))
    return {"results": results}
