"""The Metropolitan Museum of Art: https://metmuseum.github.io"""
import urllib.parse
from typing import Optional

from src.services.museums.base import Filters, Museum, NotFoundError

API_BASE = "https://collectionapi.metmuseum.org/public/collection/v1"
SEARCH_URL = "https://collectionapi.metmuseum.org/public/collection/v1.1/search"
SEARCH_WINDOW = 10000  # The museum refuses offset + limit above this


class Met(Museum):
    id = "met"
    name = "The Met"
    # The museum blocks unknown programs
    user_agent = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36")

    def departments(self) -> list[dict]:
        departments = self.cache.get("departments")
        if not departments:
            departments = self.get_json(f"{API_BASE}/departments").get("departments") or []
            self.cache.set("departments", departments, 86400)
        return departments

    def search(self, query: str, filters: Filters, page: int, page_size: int) -> dict:
        offset = (page - 1) * page_size
        limit = min(page_size, SEARCH_WINDOW - offset)
        if limit <= 0:
            return self.result([], 0, page, page_size, False)

        params = {"hasImages": "true", "limit": limit, "offset": offset}
        if filters.department_id:
            params["departmentId"] = filters.department_id
        if filters.medium:
            params["medium"] = filters.medium
        if filters.highlights:
            params["isHighlight"] = "true"
        params["q"] = query or "*"  # "*" means all artworks

        ids, total = self._search_ids(f"{SEARCH_URL}?{urllib.parse.urlencode(params)}")
        found, errors = self.get_many(ids)
        if errors and not found:
            raise errors[0]
        # Different objects can share the same photo
        unique = {a["image_url"]: a for a in reversed(found.values())}
        objects = [a for a in found.values() if unique[a["image_url"]] is a]
        return self.result(objects, total, page, page_size, offset + limit < min(total, SEARCH_WINDOW), len(errors))

    def _search_ids(self, url: str) -> tuple[list[int], int]:
        found = self.cache.get(url)
        if not found:
            data = self.get_json(url)
            found = (data.get("objectIDs") or [], data.get("total") or 0)
            self.cache.set(url, found)
        return found

    def fetch_artwork(self, object_id: int, retries: int) -> Optional[dict]:
        try:
            obj = self.get_json(f"{API_BASE}/objects/{object_id}", retries=retries)
        except NotFoundError:
            return None
        image = obj.get("primaryImage") or obj.get("primaryImageSmall")
        if not image:
            return None
        return self.artwork(
            object_id=object_id,
            title=obj.get("title"),
            artist=obj.get("artistDisplayName"),
            date=obj.get("objectDate"),
            medium=obj.get("medium"),
            department=obj.get("department"),
            image_url=image,
            image_url_small=obj.get("primaryImageSmall"),
            is_low_res=not obj.get("primaryImage"),
            museum_url=obj.get("objectURL"),
        )
