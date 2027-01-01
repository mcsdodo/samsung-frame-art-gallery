"""Cleveland Museum of Art: https://openaccess-api.clevelandart.org"""
import urllib.parse
from typing import Optional

from src.services.museums.base import Filters, Museum, NotFoundError, size

API_URL = "https://openaccess-api.clevelandart.org/api/artworks/"
# The museum answers 500 if one of these names does not exist
FIELDS = "id,title,creators,creation_date,technique,type,department,url,images,share_license_status"


class Cleveland(Museum):
    id = "cleveland"
    name = "The Cleveland Museum of Art"

    def search(self, query: str, filters: Filters, page: int, page_size: int) -> dict:
        offset = (page - 1) * page_size
        params = {"has_image": 1, "limit": page_size, "skip": offset, "fields": FIELDS}
        if query:
            params["q"] = query
        if filters.type:
            params["type"] = filters.type
        if filters.highlights:
            params["highlight"] = 1
        url = f"{API_URL}?cc0&{urllib.parse.urlencode(params)}"

        found = self.cache.get(url)
        if not found:
            data = self.get_json(url)
            artworks = [a for a in map(self._read, data.get("data") or []) if a]
            found = (artworks, size((data.get("info") or {}).get("total")))
            self.cache.set(url, found)
            for artwork in artworks:
                self.remember(artwork)
        artworks, total = found
        return self.result(artworks, total, page, page_size, offset + page_size < total)

    def fetch_artwork(self, object_id: int, retries: int) -> Optional[dict]:
        try:
            return self._read(self.get_json(f"{API_URL}{object_id}?fields={FIELDS}", retries=retries).get("data") or {})
        except NotFoundError:
            return None

    def _read(self, obj: dict) -> Optional[dict]:
        images = obj.get("images") or {}
        web, large = images.get("web") or {}, images.get("print") or {}
        # Never use images["full"]: it is a TIFF file of up to 500 MB
        image = large if large.get("url") else web
        if not image.get("url") or obj.get("share_license_status") != "CC0":
            return None
        creator = (obj.get("creators") or [{}])[0]
        # "Claude Monet (French, 1840-1926)"
        artist = (creator.get("description") or "").split(" (")[0]
        if artist and (qualifier := creator.get("qualifier")):  # "workshop of", "attributed to"
            artist = f"{qualifier[0].upper()}{qualifier[1:]} {artist}"
        return self.artwork(
            object_id=obj["id"],
            title=obj.get("title"),
            artist=artist,
            date=obj.get("creation_date"),
            medium=obj.get("technique"),
            department=obj.get("department"),
            image_url=image["url"],
            image_url_small=web.get("url"),
            width=size(image.get("width")),
            height=size(image.get("height")),
            is_low_res=image is web,
            museum_url=obj.get("url"),
        )
