from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel
from typing import Optional
import os
import asyncio
import ipaddress
import time
import base64

from src.services import tv_uploads
from src.services.local_images import resolve_image
from src.services.tv_client import get_tv_client, TVClient
from src.services.tv_settings import load_settings, save_settings, TVSettings
from src.services.tv_discovery import discover_tvs
from src.services.image_processor import process_for_tv, generate_preview
from src.services.preview_cache import get_preview_cache

router = APIRouter()


def require_tv_client() -> TVClient:
    """Get TV client or raise 503 if not configured."""
    client = get_tv_client()
    if client is None:
        raise HTTPException(status_code=503, detail="No TV configured")
    return client

DEFAULT_CROP_PERCENT = int(os.environ.get("DEFAULT_CROP_PERCENT", "5"))


class SetCurrentRequest(BaseModel):
    content_id: str


class PreviewRequest(BaseModel):
    paths: list[str]
    crop_percent: int = 0
    matte_percent: int = 10
    reframe_enabled: bool = False
    reframe_offsets: dict[str, dict] = {}  # path -> {"x": 0.5, "y": 0.5}


class UploadRequest(BaseModel):
    paths: list[str]
    crop_percent: int = 0
    matte_percent: int = 10
    display: bool = False
    reframe_enabled: bool = False
    reframe_offsets: dict[str, dict] = {}  # path -> {"x": 0.5, "y": 0.5}


class TVSettingsRequest(BaseModel):
    ip: str
    name: str = "Samsung TV"
    manual_entry: bool = False


class SlideshowRequest(BaseModel):
    enabled: bool
    duration: int = 15  # minutes
    shuffle: bool = True


DEFAULT_MATTE_PERCENT = int(os.environ.get("DEFAULT_MATTE_PERCENT", "10"))


@router.get("/config")
async def get_config():
    """Get app configuration including defaults."""
    return {
        "default_crop_percent": DEFAULT_CROP_PERCENT,
        "default_matte_percent": DEFAULT_MATTE_PERCENT
    }


@router.get("/settings")
async def get_tv_settings():
    """Get current TV settings."""
    settings = load_settings()
    return {
        "selected_tv_ip": settings.selected_tv_ip,
        "selected_tv_name": settings.selected_tv_name,
        "manual_entry": settings.manual_entry,
        "configured": settings.configured
    }


@router.post("/settings")
async def set_tv_settings(request: TVSettingsRequest):
    """Save TV settings and reconfigure client."""
    try:
        ipaddress.IPv4Address(request.ip)
    except ValueError:
        raise HTTPException(status_code=400, detail="Please enter a valid IP address")

    # Try to connect to verify TV is reachable. The app keeps the current TV until this one answers
    try:
        client = TVClient(request.ip)
        # A TV that does not know this app shows a prompt, and this waits for Allow
        await asyncio.to_thread(client.pair)
        status = await asyncio.to_thread(client.get_status)
        if not status.get("connected"):
            raise HTTPException(
                status_code=400,
                detail=f"Could not connect to TV at {request.ip}: {status.get('error', 'Unknown error')}"
            )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not connect to TV: {e}")

    # Save settings
    TVClient.use(client)
    settings = TVSettings(
        selected_tv_ip=request.ip,
        selected_tv_name=request.name,
        manual_entry=request.manual_entry
    )
    save_settings(settings)

    return {
        "success": True,
        "selected_tv_ip": settings.selected_tv_ip,
        "selected_tv_name": settings.selected_tv_name
    }


@router.get("/discover")
async def discover_samsung_tvs(request: Request):
    """Discover Samsung TVs on the network."""
    start = time.time()

    # The container does not know the home network, but the saved TV and the browser are in it
    forwarded = request.headers.get("x-forwarded-for", "").split(",")
    hints = [load_settings().selected_tv_ip, *forwarded, request.client.host if request.client else None]
    tvs = await asyncio.to_thread(discover_tvs, hints)

    return {
        "tvs": [{"ip": tv.ip, "name": tv.name, "model": tv.model} for tv in tvs],
        "scan_duration_ms": int((time.time() - start) * 1000)
    }


@router.get("/status")
async def get_status():
    client = get_tv_client()
    if client is None:
        return {"connected": False, "configured": False, "error": "No TV configured"}
    status = await asyncio.to_thread(client.get_status)
    status["configured"] = True
    return status


@router.get("/artwork")
async def list_artwork():
    client = require_tv_client()
    try:
        artwork = await asyncio.to_thread(client.get_artwork_list)
        # Add default dimensions (TV API doesn't provide them)
        # Using 16:9 as default since TV displays in that ratio
        names = tv_uploads.names(client.ip)
        for item in artwork:
            item["name"] = names.get(item["content_id"])
            if "width" not in item:
                item["width"] = 1920
            if "height" not in item:
                item["height"] = 1080
        return {"artwork": artwork, "count": len(artwork)}
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.get("/artwork/current")
async def get_current_artwork():
    client = require_tv_client()
    try:
        return await asyncio.to_thread(client.get_current_artwork)
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.post("/artwork/current")
async def set_current_artwork(request: SetCurrentRequest):
    client = require_tv_client()
    try:
        await asyncio.to_thread(client.set_current_artwork, request.content_id)
        return {"success": True, "content_id": request.content_id}
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.delete("/artwork/{content_id}")
async def delete_artwork(content_id: str):
    client = require_tv_client()
    try:
        await asyncio.to_thread(client.delete_artwork, content_id)
        return {"success": True, "deleted": content_id}
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.get("/artwork/{content_id}/thumbnail")
async def get_artwork_thumbnail(content_id: str):
    """Get thumbnail for TV artwork. May timeout for built-in Samsung content."""
    client = require_tv_client()
    try:
        # Run blocking TV call in thread pool to not block event loop
        thumbnail_data = await asyncio.to_thread(client.get_thumbnail, content_id)
        if not thumbnail_data:
            raise HTTPException(status_code=404, detail="Thumbnail not found")
        return Response(content=thumbnail_data, media_type="image/jpeg")
    except Exception as e:
        # Thumbnail retrieval often times out for built-in Samsung content
        raise HTTPException(status_code=503, detail=str(e))


@router.post("/preview")
async def preview_processed(request: PreviewRequest):
    """Generate preview of processed images (cropped + matted)."""
    cache = get_preview_cache()

    # In a thread: a slow network folder must not stop the other requests
    def process_single_preview(path: str):
        try:
            image_path = resolve_image(path)
            if not image_path.exists():
                return None

            # Get reframe offset for this path (default center)
            offset = request.reframe_offsets.get(path, {"x": 0.5, "y": 0.5})
            offset_x = offset.get("x", 0.5)
            offset_y = offset.get("y", 0.5)

            # Check cache first
            cached = cache.get(
                path, request.crop_percent, request.matte_percent,
                request.reframe_enabled, offset_x, offset_y
            )
            if cached:
                original, processed = cached
                return {
                    "id": path,
                    "name": image_path.name,
                    "original_url": f"data:image/jpeg;base64,{base64.b64encode(original).decode('utf-8')}",
                    "processed_url": f"data:image/jpeg;base64,{base64.b64encode(processed).decode('utf-8')}"
                }

            image_data = image_path.read_bytes()
            original, processed = generate_preview(
                image_data,
                request.crop_percent,
                request.matte_percent,
                request.reframe_enabled,
                offset_x,
                offset_y
            )

            # Store in cache
            cache.set(
                path, request.crop_percent, request.matte_percent,
                original, processed,
                request.reframe_enabled, offset_x, offset_y
            )

            return {
                "id": path,
                "name": image_path.name,
                "original_url": f"data:image/jpeg;base64,{base64.b64encode(original).decode('utf-8')}",
                "processed_url": f"data:image/jpeg;base64,{base64.b64encode(processed).decode('utf-8')}"
            }
        except Exception:
            return None  # Skip failed previews silently

    # Process all previews in parallel
    results = await asyncio.gather(*[asyncio.to_thread(process_single_preview, p) for p in request.paths])
    previews = [p for p in results if p is not None]

    return {"previews": previews}


@router.post("/upload")
async def upload_artwork(request: UploadRequest):
    client = require_tv_client()

    # In a thread, like the preview
    def read_and_process(path: str):
        """Read and process image in parallel, return processed data and metadata."""
        try:
            image_path = resolve_image(path)
            if not image_path.exists():
                return {"path": path, "success": False, "error": "File not found"}

            # Get reframe offset for this path (default center)
            offset = request.reframe_offsets.get(path, {"x": 0.5, "y": 0.5})
            offset_x = offset.get("x", 0.5)
            offset_y = offset.get("y", 0.5)

            image_data = image_path.read_bytes()
            processed_data = process_for_tv(
                image_data,
                request.crop_percent,
                request.matte_percent,
                request.reframe_enabled,
                offset_x,
                offset_y
            )

            return {
                "path": path,
                "processed_data": processed_data,
                "origin": tv_uploads.Origin(image_path.name, "local", path)
            }
        except Exception as e:
            return {"path": path, "success": False, "error": str(e)}

    # Process all images in parallel
    processed_items = await asyncio.gather(*[asyncio.to_thread(read_and_process, p) for p in request.paths])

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
                client.upload_artwork,
                item["processed_data"],
                display_this,
                item["origin"]
            )
            results.append({"path": item["path"], "success": True, "result": result})
        except Exception as e:
            # retry: the app can send it again by itself
            results.append({
                "path": item["path"], "success": False, "error": str(e), "retry": getattr(e, "retry", False)
            })

    return {"results": results}


@router.get("/slideshow")
async def get_slideshow_status():
    """Get current slideshow status."""
    client = require_tv_client()
    try:
        status = await asyncio.to_thread(client.get_slideshow_status)
        return status
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.post("/slideshow")
async def set_slideshow_status(request: SlideshowRequest):
    """Set slideshow status."""
    client = require_tv_client()
    try:
        result = await asyncio.to_thread(
            client.set_slideshow_status,
            request.enabled,
            request.duration,
            request.shuffle
        )
        if "error" in result:
            raise HTTPException(status_code=503, detail=result["error"])
        return {"success": True, **result}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))
