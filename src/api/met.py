from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
import asyncio
import base64

from src.services.met_client import get_met_client
from src.services.tv_client import get_tv_client, TVClient
from src.services.image_processor import generate_preview, process_for_tv
from src.services.preview_cache import get_preview_cache

router = APIRouter()


def require_tv_client() -> TVClient:
    """Get TV client or raise 503 if not configured."""
    client = get_tv_client()
    if client is None:
        raise HTTPException(status_code=503, detail="No TV configured")
    return client


@router.get("/departments")
async def get_departments():
    """Get list of museum departments."""
    client = get_met_client()
    departments = await asyncio.to_thread(client.get_departments)
    return {"departments": departments}


@router.get("/highlights")
async def get_highlights(page: int = Query(1, ge=1), page_size: int = Query(24, ge=1, le=500), medium: str = None):
    """Get highlighted artworks, paginated."""
    client = get_met_client()
    return await client.get_highlights_async(page, page_size, medium)


@router.get("/medium/{medium}")
async def get_by_medium(medium: str, page: int = Query(1, ge=1), page_size: int = Query(24, ge=1, le=500), highlights: bool = False, department_id: int = None):
    """Get artworks by medium (e.g., Paintings, Sculpture), paginated."""
    client = get_met_client()
    return await client.get_by_medium_async(medium, page, page_size, highlights, department_id)


@router.get("/objects")
async def get_objects(department_id: int, page: int = Query(1, ge=1), page_size: int = Query(24, ge=1, le=500), highlights: bool = False):
    """Get artworks by department, paginated."""
    client = get_met_client()
    return await client.get_by_department_async(department_id, page, page_size, highlights)


@router.get("/search")
async def search_objects(q: str, department_id: int = None, medium: str = None, highlights: bool = False, page: int = Query(1, ge=1), page_size: int = Query(24, ge=1, le=500)):
    """Search artworks by keyword, optionally filtered by department, medium, or highlights."""
    client = get_met_client()
    return await client.search_async(q, department_id, medium, highlights, page, page_size)


@router.get("/object/{object_id}")
async def get_object(object_id: int):
    """Get single object details."""
    client = get_met_client()
    obj = await asyncio.to_thread(client.get_object, object_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Object not found")
    return obj


class MetPreviewRequest(BaseModel):
    object_ids: list[int]
    crop_percent: int = Field(0, ge=0, le=49)
    matte_percent: int = Field(10, ge=0)
    reframe_enabled: bool = False
    reframe_offsets: dict[str, dict] = {}  # str(object_id) -> {"x": 0.5, "y": 0.5, "zoom": 1.0}
    even_matte: bool = False


class MetUploadRequest(BaseModel):
    object_ids: list[int]
    crop_percent: int = Field(0, ge=0, le=49)
    matte_percent: int = Field(10, ge=0)
    display: bool = False
    reframe_enabled: bool = False
    reframe_offsets: dict[str, dict] = {}  # str(object_id) -> {"x": 0.5, "y": 0.5, "zoom": 1.0}
    even_matte: bool = False


MAX_CONCURRENT_DOWNLOADS = 4


@router.post("/preview")
async def preview_met_artwork(request: MetPreviewRequest):
    """Generate preview of processed Met artwork (cropped + matted)."""
    met_client = get_met_client()
    cache = get_preview_cache()
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_DOWNLOADS)

    async def process_single_preview(object_id: int):
        async with semaphore:
            try:
                # Use met:{object_id} as cache key to distinguish from local files
                cache_key = f"met:{object_id}"
                offset = request.reframe_offsets.get(str(object_id), {"x": 0.5, "y": 0.5, "zoom": 1.0})
                offset_x = offset.get("x", 0.5)
                offset_y = offset.get("y", 0.5)
                zoom = offset.get("zoom", 1.0)

                # Check cache first
                cached = cache.get(
                    cache_key, request.crop_percent, request.matte_percent,
                    request.reframe_enabled, offset_x, offset_y,
                    zoom, request.even_matte
                )
                if cached:
                    original, processed = cached
                    # Still need object details for the name
                    obj = await asyncio.to_thread(met_client.get_object, object_id)
                    name = obj.get("title", "Untitled") if obj else "Untitled"
                else:
                    obj = await asyncio.to_thread(met_client.get_object, object_id)
                    if not obj:
                        return None

                    # Use small image for preview (faster download), full image for upload
                    image_url = obj.get("primaryImageSmall") or obj.get("primaryImage")
                    if not image_url:
                        return None

                    image_data = await asyncio.to_thread(met_client.fetch_image, image_url)
                    original, processed = await asyncio.to_thread(
                        generate_preview,
                        image_data,
                        request.crop_percent,
                        request.matte_percent,
                        request.reframe_enabled,
                        offset_x,
                        offset_y,
                        zoom,
                        request.even_matte
                    )
                    # Store in cache
                    cache.set(
                        cache_key, request.crop_percent, request.matte_percent,
                        original, processed,
                        request.reframe_enabled, offset_x, offset_y,
                        zoom, request.even_matte
                    )
                    name = obj.get("title", "Untitled")

                return {
                    "id": object_id,
                    "name": name,
                    "original_url": f"data:image/jpeg;base64,{base64.b64encode(original).decode('utf-8')}",
                    "processed_url": f"data:image/jpeg;base64,{base64.b64encode(processed).decode('utf-8')}"
                }
            except Exception:
                return None  # Skip failed previews silently

    # Process all previews with bounded concurrency
    results = await asyncio.gather(*[process_single_preview(oid) for oid in request.object_ids])
    previews = [p for p in results if p is not None]

    return {"previews": previews}


@router.post("/upload")
async def upload_met_artwork(request: MetUploadRequest):
    """Download Met artwork, process, and upload to TV."""
    met_client = get_met_client()
    tv_client = require_tv_client()
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_DOWNLOADS)

    async def fetch_and_process(object_id: int):
        """Fetch and process image with concurrency limit, return processed data and metadata."""
        async with semaphore:
            try:
                obj = await asyncio.to_thread(met_client.get_object, object_id)
                if not obj:
                    return {"object_id": object_id, "success": False, "error": "Object not found"}

                image_url = obj.get("primaryImage") or obj.get("primaryImageSmall")
                if not image_url:
                    return {"object_id": object_id, "success": False, "error": "No image available"}

                offset = request.reframe_offsets.get(str(object_id), {"x": 0.5, "y": 0.5, "zoom": 1.0})
                offset_x = offset.get("x", 0.5)
                offset_y = offset.get("y", 0.5)
                zoom = offset.get("zoom", 1.0)

                image_data = await asyncio.to_thread(met_client.fetch_image, image_url)
                processed_data = await asyncio.to_thread(
                    process_for_tv,
                    image_data,
                    request.crop_percent,
                    request.matte_percent,
                    request.reframe_enabled,
                    offset_x,
                    offset_y,
                    zoom,
                    request.even_matte
                )

                return {
                    "object_id": object_id,
                    "processed_data": processed_data,
                    "title": obj.get("title", "Untitled")
                }
            except Exception as e:
                return {"object_id": object_id, "success": False, "error": str(e)}

    # Fetch and process all images with bounded concurrency
    processed_items = await asyncio.gather(*[fetch_and_process(oid) for oid in request.object_ids])

    # Upload sequentially (TV may not handle parallel uploads well)
    results = []
    for i, item in enumerate(processed_items):
        if "success" in item and not item["success"]:
            results.append(item)
            continue

        try:
            display_this = request.display and i == len(processed_items) - 1
            result = await asyncio.to_thread(
                tv_client.upload_artwork,
                item["processed_data"],
                display_this
            )

            results.append({
                "object_id": item["object_id"],
                "success": True,
                "content_id": result.get("content_id"),
                "title": item["title"]
            })
        except Exception as e:
            results.append({"object_id": item["object_id"], "success": False, "error": str(e)})

    return {"results": results}
