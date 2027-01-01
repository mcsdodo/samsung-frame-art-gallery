import asyncio
from pathlib import Path
from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import Response

from src.services import local_images
from src.services.local_images import is_valid_image
from src.services.thumbnails import generate_thumbnail, get_image_dimensions
from src.services.tv_client import keys_on_tv

router = APIRouter()

# The handlers without "async" run in a thread: a slow network folder must not stop the other requests


def get_safe_path(relative_path: str) -> Path:
    """Prevent directory traversal attacks."""
    try:
        return local_images.resolve_image(relative_path)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


def image_item(relative_path: str, path: Path, on_tv: set[str]) -> dict:
    width, height = get_image_dimensions(path)
    stat = path.stat()
    return {
        "path": relative_path,
        "name": path.name,
        "size": stat.st_size,
        "mtime": stat.st_mtime,
        "width": width,
        "height": height,
        "on_tv": relative_path in on_tv
    }


@router.get("")
def list_images(folder: str = Query(None)):
    """List all images, or only the images in one folder."""
    if folder is not None and not get_safe_path(folder).is_dir():
        # The folder for the photos from the phone is empty until the first one
        if not local_images.is_phone_folder(folder):
            raise HTTPException(status_code=404, detail="Folder not found")
        found = []
    else:
        found = local_images.list_images(folder)

    on_tv = keys_on_tv("local")
    images = []
    for name, path in found:
        try:
            images.append(image_item(name, path, on_tv))
        except OSError:
            pass  # another computer removed the file after the search
    images.sort(key=lambda x: x["name"].lower())
    return {"images": images, "folder": folder, "count": len(images)}


@router.get("/folders")
def list_folders():
    return {"folders": local_images.list_folders()}


@router.post("/phone")
async def upload_phone_photos(files: list[UploadFile] = File(...)):
    """Store photos from the phone. One bad photo does not stop the others."""
    images, failed = [], []
    for file in files:
        try:
            relative_path, path = await asyncio.to_thread(local_images.save_phone_photo, file.filename, file.file)
            images.append(image_item(relative_path, path, keys_on_tv("local")))
        except local_images.PhotoError as e:
            failed.append({"name": local_images.display_name(file.filename), "error": str(e)})
    return {"images": images, "failed": failed}


@router.get("/{path:path}/thumbnail")
def get_thumbnail(path: str, size: int = 200):
    """Get thumbnail for an image. Size parameter controls max dimension (default 200, max 1200)."""
    # Clamp size between 50 and 1200
    size = min(max(size, 50), 1200)

    image_path = get_safe_path(path)

    if not is_valid_image(image_path):
        raise HTTPException(status_code=404, detail="Image not found")

    try:
        thumbnail_data = generate_thumbnail(image_path, size)
        return Response(content=thumbnail_data, media_type="image/jpeg")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{path:path}/full")
def get_full_image(path: str):
    image_path = get_safe_path(path)

    if not is_valid_image(image_path):
        raise HTTPException(status_code=404, detail="Image not found")

    return Response(content=image_path.read_bytes(), media_type="image/png" if image_path.suffix.lower() == ".png" else "image/jpeg")
