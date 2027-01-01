from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, model_validator
from typing import Optional
import asyncio
import ipaddress
import time

from src.api.uploads import Cutout, Job, require_tv_client, upload
from src.services import tv_uploads
from src.services.local_images import resolve_image
from src.services.tv_client import get_tv_client, TVClient
from src.services.tv_settings import load_settings, save_settings, TVSettings
from src.services.tv_discovery import discover_tvs
from src.services.image_processor import DEFAULT_MATTE_PERCENT

router = APIRouter()


class SetCurrentRequest(BaseModel):
    content_id: str


class UploadItem(BaseModel):
    path: str
    cutout: Optional[Cutout] = None  # without it: the start cutout


class OldOffset(BaseModel):
    x: float = 0.5
    y: float = 0.5


class UploadRequest(BaseModel):
    items: Optional[list[UploadItem]] = None
    display: bool = False
    # The format before the cutouts. A browser can keep an upload queue for 24 hours, so this can go
    # after the next release
    paths: Optional[list[str]] = None
    reframe_enabled: bool = False
    reframe_offsets: dict[str, OldOffset] = {}

    @model_validator(mode="after")
    def check_format(self):
        if (self.items is None) == (self.paths is None):
            raise ValueError("Send items")
        return self

    def old_fill_offset(self, path: str) -> Optional[tuple[float, float]]:
        if not self.reframe_enabled:
            return None
        offset = self.reframe_offsets.get(path, OldOffset())
        return tuple(max(0.0, min(1.0, value)) for value in (offset.x, offset.y))


class TVSettingsRequest(BaseModel):
    ip: str
    name: str = "Samsung TV"
    manual_entry: bool = False


class SlideshowRequest(BaseModel):
    enabled: bool
    duration: int = 15  # minutes
    shuffle: bool = True


@router.get("/config")
async def get_config():
    """Get app configuration including defaults."""
    return {"default_matte_percent": DEFAULT_MATTE_PERCENT}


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


@router.post("/upload")
async def upload_artwork(request: UploadRequest):
    client = require_tv_client()

    def job(path: str, **place) -> Job:
        def load():
            image_path = resolve_image(path)
            if not image_path.exists():
                raise FileNotFoundError("File not found")
            return image_path.read_bytes(), tv_uploads.Origin(image_path.name, "local", path)
        return Job({"path": path}, load, lambda result, origin: {"result": result}, **place)

    if request.items is not None:
        jobs = [job(item.path, cutout=item.cutout) for item in request.items]
    else:
        jobs = [job(path, fill_offset=request.old_fill_offset(path)) for path in request.paths]
    return {"results": await upload(client, jobs, request.display)}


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
