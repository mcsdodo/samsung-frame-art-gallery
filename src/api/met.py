from typing import Annotated
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
import asyncio
import base64

from src.services import tv_uploads
from src.services.met_client import get_met_client, MetRateLimitError
from src.services.tv_client import get_tv_client, keys_on_tv, TVClient
from src.services.image_processor import generate_preview, process_for_tv
from src.services.preview_cache import get_preview_cache

router = APIRouter()

Page = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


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


async def _search(**kwargs) -> dict:
    """Search, and turn an error of the museum into a message for the user."""
    try:
        result = await get_met_client().search(**kwargs)
    except MetRateLimitError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"The museum did not answer: {e}")
    on_tv = keys_on_tv("met")
    for obj in result["objects"]:
        obj["on_tv"] = str(obj["object_id"]) in on_tv
    return result


@router.get("/highlights")
async def get_highlights(page: Page = 1, page_size: PageSize = 48, medium: str = None):
    """Get highlighted artworks, paginated."""
    return await _search(medium=medium, highlights_only=True, page=page, page_size=page_size)


@router.get("/search")
async def search_objects(q: str = "*", department_id: int = None, medium: str = None, highlights: bool = False, page: Page = 1, page_size: PageSize = 48):
    """Search artworks. All filters are optional. Without q, all artworks match."""
    return await _search(
        query=q, department_id=department_id, medium=medium,
        highlights_only=highlights, page=page, page_size=page_size
    )


@router.get("/object/{object_id}")
async def get_object(object_id: int):
    """Get single object details."""
    client = get_met_client()
    try:
        obj = await asyncio.to_thread(client.get_object, object_id)
    except MetRateLimitError as e:
        raise HTTPException(status_code=503, detail=str(e))
    if not obj:
        raise HTTPException(status_code=404, detail="Object not found")
    return obj


class MetPreviewRequest(BaseModel):
    object_ids: list[int]
    crop_percent: int = 0
    matte_percent: int = 10


class MetUploadRequest(BaseModel):
    object_ids: list[int]
    crop_percent: int = 0
    matte_percent: int = 10
    display: bool = False


@router.post("/preview")
async def preview_met_artwork(request: MetPreviewRequest):
    """Generate preview of processed Met artwork (cropped + matted)."""
    met_client = get_met_client()
    cache = get_preview_cache()

    async def process_single_preview(object_id: int):
        try:
            # Use met:{object_id} as cache key to distinguish from local files
            cache_key = f"met:{object_id}"

            # Check cache first
            cached = cache.get(cache_key, request.crop_percent, request.matte_percent)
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
                    generate_preview, image_data, request.crop_percent, request.matte_percent
                )
                # Store in cache
                cache.set(cache_key, request.crop_percent, request.matte_percent, original, processed)
                name = obj.get("title", "Untitled")

            return {
                "id": object_id,
                "name": name,
                "original_url": f"data:image/jpeg;base64,{base64.b64encode(original).decode('utf-8')}",
                "processed_url": f"data:image/jpeg;base64,{base64.b64encode(processed).decode('utf-8')}"
            }
        except Exception:
            return None  # Skip failed previews silently

    # Process all previews in parallel
    results = await asyncio.gather(*[process_single_preview(oid) for oid in request.object_ids])
    previews = [p for p in results if p is not None]

    return {"previews": previews}


@router.post("/upload")
async def upload_met_artwork(request: MetUploadRequest):
    """Download Met artwork, process, and upload to TV."""
    met_client = get_met_client()
    tv_client = require_tv_client()

    async def fetch_and_process(object_id: int):
        """Fetch and process image in parallel, return processed data and metadata."""
        try:
            obj = await asyncio.to_thread(met_client.get_object, object_id)
            if not obj:
                return {"object_id": object_id, "success": False, "error": "Object not found"}

            image_url = obj.get("primaryImage") or obj.get("primaryImageSmall")
            if not image_url:
                return {"object_id": object_id, "success": False, "error": "No image available"}

            try:
                image_data = await asyncio.to_thread(met_client.fetch_image, image_url)
            except Exception as e:
                # retry: the app can send it again by itself
                error = f"Could not load the image from the museum: {e}"
                return {"object_id": object_id, "success": False, "error": error, "retry": True}
            processed_data = await asyncio.to_thread(
                process_for_tv, image_data, request.crop_percent, request.matte_percent
            )

            return {
                "object_id": object_id,
                "processed_data": processed_data,
                "title": obj.get("title", "Untitled")
            }
        except Exception as e:
            return {"object_id": object_id, "success": False, "error": str(e)}

    # Fetch and process all images in parallel
    processed_items = await asyncio.gather(*[fetch_and_process(oid) for oid in request.object_ids])

    # Upload sequentially (TV may not handle parallel uploads well)
    results = []
    # Display the last image that is ready, also if a later one failed
    last_ready = max((i for i, item in enumerate(processed_items) if "processed_data" in item), default=-1)
    for i, item in enumerate(processed_items):
        if "success" in item and not item["success"]:
            results.append(item)
            continue

        try:
            display_this = request.display and i == last_ready
            result = await asyncio.to_thread(
                tv_client.upload_artwork,
                item["processed_data"],
                display_this,
                tv_uploads.Origin(item["title"] or "Untitled", "met", str(item["object_id"]))
            )

            results.append({
                "object_id": item["object_id"],
                "success": True,
                "content_id": result.get("content_id"),
                "title": item["title"]
            })
        except Exception as e:
            results.append({
                "object_id": item["object_id"], "success": False, "error": str(e), "retry": getattr(e, "retry", False)
            })

    return {"results": results}
