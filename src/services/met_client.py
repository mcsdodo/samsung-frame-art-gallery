import asyncio
import hashlib
import logging
import os
import time
from pathlib import Path
from typing import Optional
from dataclasses import dataclass
import urllib.error
import urllib.parse
import urllib.request
import json

_LOGGER = logging.getLogger(__name__)

MET_API_BASE = "https://collectionapi.metmuseum.org/public/collection/v1"
MET_SEARCH_URL = "https://collectionapi.metmuseum.org/public/collection/v1.1/search"
MET_SEARCH_WINDOW = 10000  # The museum refuses offset + limit above this
RATE_LIMIT_CODES = (403, 429)  # The museum answers 403 after many requests
MET_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
DIMENSIONS_CACHE_DIR = Path(os.environ.get("THUMBNAILS_DIR", "/thumbnails")) / "met_dims"


class MetRateLimitError(Exception):
    """The museum refuses requests for a short time."""


@dataclass
class CacheEntry:
    data: any
    expires_at: float


class MetClient:
    """Client for Metropolitan Museum of Art Collection API."""

    def __init__(self):
        self._cache: dict[str, CacheEntry] = {}
        self._departments_ttl = 86400  # 24 hours
        self._objects_ttl = 3600  # 1 hour

    def _get_cached(self, key: str) -> Optional[any]:
        """Get cached value if not expired."""
        entry = self._cache.get(key)
        if entry and entry.expires_at > time.time():
            return entry.data
        return None

    def _set_cached(self, key: str, data: any, ttl: int) -> None:
        """Cache value with TTL."""
        self._cache[key] = CacheEntry(data=data, expires_at=time.time() + ttl)

    def _fetch_json(self, url: str) -> dict:
        """Fetch JSON from URL."""
        _LOGGER.debug(f"Fetching: {url}")
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": MET_USER_AGENT,
                "Accept": "application/json",
            }
        )
        with urllib.request.urlopen(req, timeout=10) as response:
            return json.loads(response.read().decode())

    def get_departments(self) -> list[dict]:
        """Get list of museum departments. Cached for 24h."""
        cache_key = "departments"
        cached = self._get_cached(cache_key)
        if cached:
            return cached

        data = self._fetch_json(f"{MET_API_BASE}/departments")
        departments = data.get("departments", [])
        self._set_cached(cache_key, departments, self._departments_ttl)
        return departments

    def get_object(self, object_id: int, retries: int = 3) -> Optional[dict]:
        """Get single object details. Cached for 1h. Retries with backoff on a rate limit.

        Returns None if the object cannot be loaded. Raises MetRateLimitError if the limit stays.
        """
        cache_key = f"object:{object_id}"
        cached = self._get_cached(cache_key)
        if cached:
            return cached

        url = f"{MET_API_BASE}/objects/{object_id}"

        for attempt in range(retries):
            try:
                data = self._fetch_json(url)
                # Only cache if has image
                if data.get("primaryImage") or data.get("primaryImageSmall"):
                    self._set_cached(cache_key, data, self._objects_ttl)
                return data
            except urllib.error.HTTPError as e:
                if e.code in RATE_LIMIT_CODES:
                    if attempt < retries - 1:
                        wait = 2 ** attempt  # 1s, 2s, 4s
                        _LOGGER.warning(f"Rate limited on object {object_id}, waiting {wait}s...")
                        time.sleep(wait)
                        continue
                    raise MetRateLimitError("The museum limits the number of requests. Try again in a minute") from e
                _LOGGER.warning(f"HTTP error fetching object {object_id}: {e}")
                return None
            except Exception as e:
                _LOGGER.warning(f"Failed to fetch object {object_id}: {e}")
                return None
        return None

    def _normalize_object(self, obj: dict, fetch_missing_dims: bool = False) -> Optional[dict]:
        """Normalize raw API object to frontend format. Returns None if no image.

        Args:
            obj: Raw object from Met API
            fetch_missing_dims: If True, fetch dimensions for objects without them (slow).
                              If False, return 0,0 and let frontend use fallback ratio.
        """
        if not obj or not (obj.get("primaryImage") or obj.get("primaryImageSmall")):
            return None

        primary = obj.get("primaryImage") or obj.get("primaryImageSmall")
        is_low_res = not obj.get("primaryImage")
        width = obj.get("primaryImageWidth") or 0
        height = obj.get("primaryImageHeight") or 0

        # Optionally fetch dimensions from image header if not provided by API
        if fetch_missing_dims and (width == 0 or height == 0):
            small_url = obj.get("primaryImageSmall", primary)
            width, height = self.fetch_image_dimensions(small_url)

        return {
            "object_id": obj.get("objectID"),
            "title": obj.get("title", "Untitled"),
            "artist": obj.get("artistDisplayName", "Unknown"),
            "date": obj.get("objectDate", ""),
            "medium": obj.get("medium", ""),
            "department": obj.get("department", ""),
            "image_url": primary,
            "image_url_small": obj.get("primaryImageSmall", primary),
            "width": width,
            "height": height,
            "is_low_res": is_low_res,
            "met_url": obj.get("objectURL", "")
        }

    async def _fetch_objects(self, object_ids: list[int], max_concurrent: int = 5) -> tuple[list[dict], int]:
        """Fetch objects in parallel. Returns the objects with an image, and the number
        of objects that the rate limit of the museum kept back."""
        semaphore = asyncio.Semaphore(max_concurrent)

        async def fetch_one(obj_id: int) -> Optional[dict]:
            async with semaphore:
                return await asyncio.to_thread(self.get_object, obj_id)

        raw_objects = await asyncio.gather(*map(fetch_one, object_ids), return_exceptions=True)

        results = []
        seen_images = set()
        limited = []
        for obj in raw_objects:
            if isinstance(obj, MetRateLimitError):
                limited.append(obj)
                continue
            if isinstance(obj, BaseException):
                raise obj
            normalized = self._normalize_object(obj)
            # Different objects can share the same photo
            if normalized and normalized["image_url"] not in seen_images:
                seen_images.add(normalized["image_url"])
                results.append(normalized)

        if limited and not results:
            raise limited[0]
        return results, len(limited)

    def _search_page(self, params: dict) -> dict:
        """Get one page of object ids and the total. Cached for 1h."""
        url = f"{MET_SEARCH_URL}?{urllib.parse.urlencode(params)}"
        cached = self._get_cached(url)
        if cached:
            return cached

        data = self._fetch_json(url)
        page = {"ids": data.get("objectIDs") or [], "total": data.get("total") or 0}
        self._set_cached(url, page, self._objects_ttl)
        return page

    async def search(
        self,
        query: str = "*",
        department_id: Optional[int] = None,
        medium: Optional[str] = None,
        highlights_only: bool = False,
        page: int = 1,
        page_size: int = 48
    ) -> dict:
        """Search artworks with images. All filters are optional and work together."""
        offset = (page - 1) * page_size
        limit = min(page_size, MET_SEARCH_WINDOW - offset)
        if limit <= 0:
            return {"objects": [], "total": 0, "page": page, "page_size": page_size, "has_more": False, "skipped": 0}

        params = {"hasImages": "true", "limit": limit, "offset": offset}
        if department_id:
            params["departmentId"] = department_id
        if medium:
            params["medium"] = medium
        if highlights_only:
            params["isHighlight"] = "true"
        params["q"] = query or "*"

        found = await asyncio.to_thread(self._search_page, params)
        objects, skipped = await self._fetch_objects(found["ids"])

        return {
            "objects": objects,
            "total": found["total"],
            "page": page,
            "page_size": page_size,
            "has_more": offset + limit < min(found["total"], MET_SEARCH_WINDOW),
            "skipped": skipped
        }

    def fetch_image(self, image_url: str) -> bytes:
        """Download image bytes from Met servers."""
        # URL-encode path to handle spaces and special chars
        parsed = urllib.parse.urlparse(image_url)
        encoded_path = urllib.parse.quote(parsed.path)
        encoded_url = urllib.parse.urlunparse(parsed._replace(path=encoded_path))

        _LOGGER.info(f"Downloading image: {encoded_url}")
        req = urllib.request.Request(
            encoded_url,
            headers={
                "User-Agent": MET_USER_AGENT,
                "Accept": "image/*",
            }
        )
        with urllib.request.urlopen(req, timeout=30) as response:
            return response.read()

    def _get_cached_dimensions(self, image_url: str) -> Optional[tuple[int, int]]:
        """Get cached dimensions from disk."""
        cache_file = DIMENSIONS_CACHE_DIR / f"{hashlib.md5(image_url.encode()).hexdigest()}.dims"
        if cache_file.exists():
            try:
                w, h = cache_file.read_text().split(',')
                return (int(w), int(h))
            except Exception:
                pass
        return None

    def _cache_dimensions(self, image_url: str, width: int, height: int) -> None:
        """Cache dimensions to disk."""
        DIMENSIONS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_file = DIMENSIONS_CACHE_DIR / f"{hashlib.md5(image_url.encode()).hexdigest()}.dims"
        cache_file.write_text(f"{width},{height}")

    def fetch_image_dimensions(self, image_url: str) -> tuple[int, int]:
        """Fetch image dimensions by reading just the header bytes.

        Returns: (width, height) tuple, or (0, 0) on failure.
        Uses persistent disk cache to avoid re-fetching.
        """
        # Check disk cache first
        cached = self._get_cached_dimensions(image_url)
        if cached:
            return cached

        try:
            from PIL import Image
            from io import BytesIO
                # URL-encode path to handle spaces and special chars
            parsed = urllib.parse.urlparse(image_url)
            encoded_path = urllib.parse.quote(parsed.path)
            encoded_url = urllib.parse.urlunparse(parsed._replace(path=encoded_path))

            _LOGGER.debug(f"Fetching dimensions for: {encoded_url}")
            req = urllib.request.Request(
                encoded_url,
                headers={
                    "User-Agent": MET_USER_AGENT,
                    "Accept": "image/*",
                    "Range": "bytes=0-65535",  # First 64KB usually contains header
                }
            )
            with urllib.request.urlopen(req, timeout=10) as response:
                header_bytes = response.read()

            # PIL can read dimensions from partial data
            with Image.open(BytesIO(header_bytes)) as img:
                width, height = img.size

            # Cache to disk for future use
            self._cache_dimensions(image_url, width, height)
            return (width, height)
        except Exception as e:
            _LOGGER.warning(f"Failed to fetch dimensions for {image_url}: {e}")
            return (0, 0)


# Singleton instance
_client: Optional[MetClient] = None


def get_met_client() -> MetClient:
    """Get or create Met client singleton."""
    global _client
    if _client is None:
        _client = MetClient()
    return _client
