"""What the uploads of the local images and of the museums have in common."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Annotated, Any, Callable, Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field

from src.services import image_processor
from src.services.tv_client import TVClient, get_tv_client
from src.services.tv_uploads import Origin

# A large picture needs up to 300 MB. The limit is for all requests together, and the threads of the
# other requests stay free
_processing = ThreadPoolExecutor(max_workers=2, thread_name_prefix="process")
LOAD_LIMIT = 5  # pictures of one request that load at the same time

# The limits are wide, because the size of the picture is not known yet
Position = Annotated[float, Field(ge=-100, le=100, allow_inf_nan=False)]


class Cutout(BaseModel):
    """The 16:9 TV frame on the upright picture: parts of its width (x, w) and of its height (y)."""
    x: Position
    y: Position
    w: Annotated[float, Field(ge=0.001, le=200, allow_inf_nan=False)]


@dataclass
class Job:
    key: dict[str, Any]  # the fields of the answer that say which picture it is
    load: Callable[[], tuple[bytes, Origin]]  # runs in a thread
    answer: Callable[[dict, Origin], dict]  # (result of the TV, origin) -> more fields for a picture that worked
    cutout: Optional[Cutout] = None
    fill_offset: Optional[tuple[float, float]] = None  # only for the old format of a request


def require_tv_client() -> TVClient:
    """Get TV client or raise 503 if not configured."""
    client = get_tv_client()
    if client is None:
        raise HTTPException(status_code=503, detail="No TV configured")
    return client


async def upload(client: TVClient, jobs: list[Job], display: bool) -> list[dict]:
    """Load and process the pictures at the same time, then send them one by one. One result for each job."""
    slots = asyncio.Semaphore(LOAD_LIMIT)
    loop = asyncio.get_running_loop()

    async def prepare(job: Job):
        async with slots:
            try:
                data, origin = await asyncio.to_thread(job.load)
                cutout = job.cutout and image_processor.Cutout(job.cutout.x, job.cutout.y, job.cutout.w)
                image = await loop.run_in_executor(
                    _processing, image_processor.process_for_tv, data, cutout, job.fill_offset
                )
                return image, origin
            except Exception as e:
                return e

    def failed(job: Job, e: Exception) -> dict:
        # retry: the app can send it again by itself
        return {**job.key, "success": False, "error": str(e), "retry": getattr(e, "retry", False)}

    prepared = await asyncio.gather(*map(prepare, jobs))
    # Display the last image that is ready, also if a later one failed
    last_ready = max((i for i, item in enumerate(prepared) if not isinstance(item, Exception)), default=-1)
    results = []
    for i, (job, item) in enumerate(zip(jobs, prepared)):
        if isinstance(item, Exception):
            results.append(failed(job, item))
            continue
        image, origin = item
        try:
            result = await asyncio.to_thread(client.upload_artwork, image.data, display and i == last_ready, origin)
            results.append({**job.key, "success": True, **job.answer(result, origin), "low_res": image.low_res})
        except Exception as e:
            results.append(failed(job, e))
    return results
