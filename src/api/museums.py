import asyncio
import logging
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, model_validator

from src.api.uploads import Cutout, Job, require_tv_client, upload
from src.services import tv_uploads
from src.services.museums import MUSEUMS, Filters, Museum, MuseumBusyError, MuseumError
from src.services.tv_client import UploadError, keys_on_tv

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


class UploadItem(BaseModel):
    object_id: int
    cutout: Optional[Cutout] = None  # without it: the start cutout


class UploadRequest(BaseModel):
    items: Optional[list[UploadItem]] = None
    display: bool = False
    object_ids: Optional[list[int]] = None  # the format before the cutouts, see UploadRequest in tv.py

    @model_validator(mode="after")
    def check_format(self):
        if (self.items is None) == (self.object_ids is None):
            raise ValueError("Send items")
        return self


@router.post("/upload")
async def upload_artwork(museum: AnyMuseum, request: UploadRequest):
    """Download artworks, process them, and upload them to the TV."""
    client = require_tv_client()

    def job(item: UploadItem) -> Job:
        def load():
            try:
                artwork = museum.get(item.object_id)
                if not artwork:
                    raise ValueError("The museum does not have a free image of this artwork")
                image = museum.fetch_image(artwork["image_url"])
            except MuseumError as e:
                raise UploadError(f"Could not load the image from the museum: {e}", retry=True) from e
            return image, tv_uploads.Origin(artwork["title"], museum.id, str(item.object_id))
        return Job(
            {"source": museum.id, "object_id": item.object_id}, load,
            lambda result, origin: {"content_id": result.get("content_id"), "title": origin.name},
            cutout=item.cutout
        )

    items = request.items
    if items is None:
        items = [UploadItem(object_id=object_id) for object_id in request.object_ids]
    return {"results": await upload(client, [job(item) for item in items], request.display)}
