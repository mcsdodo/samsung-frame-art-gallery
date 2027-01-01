"""What all museums have in common: requests, retries, a cache and the format of an artwork."""
import http.client
import json
import logging
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Iterable, Optional

_LOGGER = logging.getLogger(__name__)

# Wikimedia asks for the name of the app, and a place to find it
USER_AGENT = "samsung-frame-art-gallery/1.0 (+https://github.com/mcsdodo/samsung-frame-art-gallery)"
API_TIMEOUT = 10
IMAGE_TIMEOUT = 60  # for the full download. One read can also take only API_TIMEOUT
MAX_IMAGE_BYTES = 50 * 1024 * 1024
BUSY_CODES = (403, 429, 503)  # The Met answers 403 after many requests
CACHE_SECONDS = 3600
CONNECTION_ERRORS = (OSError, http.client.HTTPException)


class MuseumError(Exception):
    """The museum did not give an answer that the app can use. The text is for the user."""


class MuseumBusyError(MuseumError):
    """The museum refuses requests for a short time."""


class MuseumDownError(MuseumError):
    """There is no connection to the museum, or it does not answer in time."""


class NotFoundError(MuseumError):
    """The museum does not have this page."""


@dataclass
class Filters:
    """The filters of all museums. A museum ignores the ones that it does not have."""
    department_id: Optional[int] = None
    medium: Optional[str] = None
    type: Optional[str] = None
    highlights: bool = False


class Cache:
    """Keeps values for a limited time. The oldest value goes if there are too many."""

    def __init__(self, max_entries: int = 5000):
        self._data: dict[str, tuple[float, Any]] = {}
        self._max = max_entries
        self._lock = threading.Lock()

    def get(self, key: str) -> Any:
        with self._lock:
            expires, value = self._data.get(key, (0, None))
        return value if expires > time.time() else None

    def set(self, key: str, value: Any, seconds: int = CACHE_SECONDS) -> None:
        with self._lock:
            self._data.pop(key, None)
            while len(self._data) >= self._max:
                del self._data[next(iter(self._data))]
            self._data[key] = (time.time() + seconds, value)


def size(value) -> int:
    """A width or height as a number. Cleveland sends text."""
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


class Museum:
    id: str
    name: str
    user_agent = USER_AGENT
    busy_message = "{name} limits the number of requests. Try again in a minute"

    def __init__(self):
        self.cache = Cache()

    # --- The interface -------------------------------------------------------------------------

    def departments(self) -> list[dict]:
        return []

    def search(self, query: str, filters: Filters, page: int, page_size: int) -> dict:
        """One page of artworks, in the format of result(). Without a query: the start page."""
        raise NotImplementedError

    def fetch_artwork(self, object_id: int, retries: int) -> Optional[dict]:
        """Ask the museum for one artwork. None if it does not exist, or has no free image."""
        raise NotImplementedError

    def load_image(self, artwork: dict, small: bool = False) -> bytes:
        """The image for the TV, or a small one for a preview."""
        return self.fetch_image(artwork["image_url_small" if small else "image_url"])

    # --- For all museums -----------------------------------------------------------------------

    def get(self, object_id: int, retries: int = 3) -> Optional[dict]:
        """One artwork. None if it does not exist, or has no free image."""
        artwork = self.cached(object_id)
        if artwork is None:
            artwork = self.fetch_artwork(object_id, retries)
            if artwork:
                self.remember(artwork)
        return artwork

    def get_many(self, object_ids: Iterable[int]) -> tuple[dict[int, dict], list[MuseumError]]:
        """The artworks by id, and one error for each artwork that the museum kept back."""
        object_ids = list(object_ids)
        found, errors = {}, []
        # Do not ask for the other artworks if the museum is busy, or after the second connection error:
        # each one can take API_TIMEOUT. One connection error alone can be an accident
        blocked: list[MuseumError] = []
        down: list[MuseumDownError] = []

        def load(object_id: int) -> None:
            try:
                if blocked and self.cached(object_id) is None:
                    raise blocked[0]
                artwork = self.get(object_id)
                if artwork:
                    found[object_id] = artwork
            except MuseumError as e:
                errors.append(e)
                if isinstance(e, MuseumBusyError):
                    blocked.append(e)
                elif isinstance(e, MuseumDownError):
                    down.append(e)
                    if len(down) > 1:
                        blocked.append(e)

        with ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(load, object_ids))
        return {i: found[i] for i in object_ids if i in found}, errors

    def cached(self, object_id: int) -> Optional[dict]:
        return self.cache.get(f"object:{object_id}")

    def remember(self, artwork: dict) -> None:
        self.cache.set(f"object:{artwork['object_id']}", artwork)

    def artwork(
        self, *, object_id: int, title: str, image_url: str, image_url_small: str, artist: str = "",
        date: str = "", medium: str = "", department: str = "", width: int = 0, height: int = 0,
        is_low_res: bool = False, museum_url: str = ""
    ) -> dict:
        """The format of an artwork for the app. width and height belong to image_url, 0 is unknown."""
        return {
            "source": self.id,
            "object_id": object_id,
            "title": title or "Untitled",
            "artist": artist or "Unknown",
            "date": date or "",
            "medium": medium or "",
            "department": department or "",
            "image_url": image_url,
            "image_url_small": image_url_small or image_url,
            "width": width,
            "height": height,
            "is_low_res": is_low_res,
            "museum_url": museum_url or "",
        }

    @staticmethod
    def result(objects: list[dict], total: int, page: int, page_size: int, has_more: bool, skipped: int = 0) -> dict:
        # skipped: artworks that the museum kept back. The app tells the user about them
        return {
            # A copy: the router adds the "On TV" mark
            "objects": [dict(o) for o in objects], "total": total, "page": page, "page_size": page_size,
            "has_more": has_more, "skipped": skipped
        }

    # --- Requests ------------------------------------------------------------------------------

    def busy(self) -> MuseumBusyError:
        return MuseumBusyError(self.busy_message.format(name=self.name))

    def _open(self, url: str, accept: str, data: Optional[dict] = None):
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in ("http", "https"):
            raise MuseumError(f"{self.name} sent an address that is not valid")
        # Some addresses have spaces. Do not encode a "%" twice
        url = urllib.parse.urlunsplit(parts._replace(path=urllib.parse.quote(parts.path, safe="/%")))
        body = urllib.parse.urlencode(data).encode() if data else None
        request = urllib.request.Request(url, body, {"User-Agent": self.user_agent, "Accept": accept})
        try:
            return urllib.request.urlopen(request, timeout=API_TIMEOUT)
        except urllib.error.HTTPError as e:
            e.close()
            if e.code in BUSY_CODES:
                raise self.busy() from e
            if e.code == 404:
                raise NotFoundError(f"{self.name} does not have this page") from e
            raise MuseumError(f"{self.name} did not answer: HTTP error {e.code}") from e
        except CONNECTION_ERRORS as e:
            raise MuseumDownError(f"{self.name} did not answer: {getattr(e, 'reason', e)}") from e

    def check_answer(self, answer: dict) -> None:
        """For a museum that reports an error with the HTTP status 200."""

    def get_json(self, url: str, data: Optional[dict] = None, retries: int = 3) -> dict:
        """Get JSON, with a POST request if there is data. Waits and tries again if the museum is busy."""
        for attempt in range(retries):
            try:
                with self._open(url, "application/json", data) as response:
                    answer = json.loads(response.read())
                if not isinstance(answer, dict):
                    raise ValueError("not an object")
                self.check_answer(answer)
                return answer
            except MuseumBusyError:
                if attempt == retries - 1:
                    raise
                wait = 2 ** attempt  # 1 s, 2 s
                _LOGGER.warning(f"{self.name} is busy, next try in {wait} s")
                time.sleep(wait)
            except CONNECTION_ERRORS as e:
                raise MuseumDownError(f"{self.name} did not answer: {e}") from e
            except ValueError as e:
                raise MuseumError(f"{self.name} did not answer: {e}") from e

    def fetch_image(self, url: str) -> bytes:
        """Download an image. It stops if the image is too large or too slow."""
        end = time.monotonic() + IMAGE_TIMEOUT
        chunks, length = [], 0
        with self._open(url, "image/*") as response:
            try:
                while chunk := response.read1(256 * 1024):
                    chunks.append(chunk)
                    length += len(chunk)
                    if length > MAX_IMAGE_BYTES:
                        raise MuseumError(f"The image is larger than {MAX_IMAGE_BYTES // 1024 ** 2} MB")
                    if time.monotonic() > end:
                        raise MuseumError(f"{self.name} was too slow")
                expected = size(response.headers.get("Content-Length"))
            except CONNECTION_ERRORS as e:
                raise MuseumError(f"{self.name} stopped the download: {e}") from e
        if length < expected:
            raise MuseumError(f"{self.name} stopped the download")
        return b"".join(chunks)
