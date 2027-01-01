"""Paintings on Wikimedia Commons: https://commons.wikimedia.org/w/api.php

The search is often too busy, but the other requests are not. So the start page does not search: it
uses the list in commons_start.json.
"""
import io
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable, Optional

from PIL import Image

from src.services.museums.base import Filters, Museum, MuseumError

API_URL = "https://commons.wikimedia.org/w/api.php"
# The files that show an artwork, as a JPEG that is large enough for the TV
SEARCH_FILTER = "haswbstatement:P6243 filemime:image/jpeg filew:>2500"
SEARCH_WINDOW = 10000  # The search refuses offset + limit above this
FREE_LICENSES = ("public domain", "cc0")
# The server renders only some widths. 960 and 3840 are two of them
SMALL_WIDTH, LARGE_WIDTH = 960, 3840
MAX_IDS = 50  # of one request. It is also the limit for a search: more files come without their data
IMAGE_INFO = {
    "action": "query", "format": "json", "formatversion": 2,
    "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": SMALL_WIDTH,
    "iiextmetadatafilter": "LicenseShortName|Artist|ObjectName|DateTimeOriginal",
}
BUSY_ERRORS = ("cirrussearch-too-busy-error", "maxlag", "ratelimited")

# Page ids of paintings, the most famous first. They come from the page "Featured pictures/Artwork/Paintings"
# of the English Wikipedia, in the order of the number of Wikimedia sites that have a page about
# the painting (January 2027). All of them pass SEARCH_FILTER and FREE_LICENSES, apart from P6243.
START_IDS: list[int] = json.loads((Path(__file__).parent / "commons_start.json").read_text())


class _Text(HTMLParser):
    """Collects the text that a browser shows."""
    EMPTY = ("br", "img", "hr", "wbr", "input", "link", "meta")

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.hidden = 0  # the number of open elements from the first one that is hidden

    def handle_starttag(self, tag, attrs):
        if tag in self.EMPTY:
            self.parts.append(" ")
            return
        attrs = {name: value or "" for name, value in attrs}
        hidden = "display:none" in attrs.get("style", "").replace(" ", "").lower()
        footnote = "reference" in attrs.get("class", "").split()
        if self.hidden or hidden or footnote or tag in ("script", "style"):
            self.hidden += 1
        elif tag in ("div", "p", "li"):
            self.parts.append(" ")

    def handle_startendtag(self, tag, attrs):
        self.parts.append(" ")

    def handle_endtag(self, tag):
        if self.hidden and tag not in self.EMPTY:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def plain_text(html: str) -> str:
    parser = _Text()
    parser.feed(html or "")
    parser.close()
    return " ".join("".join(parser.parts).split())[:300]


def title_of(html: str, file_name: str) -> str:
    """A painting can have its name in many languages. The hidden part has the English one."""
    # The name can contain links, and their attributes have quotes too
    english = re.search(r'(?:P1476,en:|\bLen,)"(.+?)"\s*</div>', html or "", re.DOTALL)
    return plain_text(english.group(1) if english else html) or file_name.removeprefix("File:").rsplit(".", 1)[0]


def artist_of(html: str) -> str:
    """Files of the Google Art Project have a line about the life of the artist: "Name (1817 - 1900) ..."."""
    text = plain_text(html)
    return text.split(" (")[0] if text.endswith("Details on Google Art Project") else text


class Commons(Museum):
    id = "commons"
    name = "Wikimedia Commons"
    busy_message = "{name} is too busy now. Try again in a minute"

    def check_answer(self, answer: dict) -> None:
        error = answer.get("error")
        if error:
            if error.get("code") in BUSY_ERRORS:
                raise self.busy()
            raise MuseumError(f"{self.name} did not answer: {plain_text(error.get('info') or 'unknown error')}")

    def search(self, query: str, filters: Filters, page: int, page_size: int) -> dict:
        page_size = min(page_size, MAX_IDS)
        offset = (page - 1) * page_size
        if not query:
            return self._start(offset, page, page_size)
        limit = min(page_size, SEARCH_WINDOW - offset)
        if limit <= 0:
            return self.result([], 0, page, page_size, False)

        key = f"search:{offset}:{limit}:{query}"
        found = self.cache.get(key)
        if not found:
            data = self.get_json(API_URL, {
                **IMAGE_INFO, "generator": "search", "gsrnamespace": 6, "gsrinfo": "totalhits",
                "gsrsearch": f"{query} {SEARCH_FILTER}", "gsrlimit": limit, "gsroffset": offset,
            }, retries=4)
            result = data.get("query") or {}
            pages = sorted(result.get("pages") or [], key=lambda p: p.get("index", 0))
            total = (result.get("searchinfo") or {}).get("totalhits") or 0
            more = "gsroffset" in (data.get("continue") or {}) and offset + limit < SEARCH_WINDOW
            found = ([a for a in map(self._read, pages) if a], total, more)
            self.cache.set(key, found)
            for artwork in found[0]:
                self.remember(artwork)
        artworks, total, more = found
        return self.result(artworks, total, page, page_size, more)

    def _start(self, offset: int, page: int, page_size: int) -> dict:
        ids = START_IDS[offset:offset + page_size]
        found, errors = self.get_many(ids)
        if errors and not found:
            raise errors[0]
        return self.result(
            list(found.values()), len(START_IDS), page, page_size, offset + page_size < len(START_IDS), len(errors)
        )

    def fetch_artwork(self, object_id: int, retries: int) -> Optional[dict]:
        return self._load([object_id], retries).get(object_id)

    def get_many(self, object_ids: Iterable[int]) -> tuple[dict[int, dict], list[MuseumError]]:
        object_ids = list(object_ids)
        found = {i: a for i in object_ids if (a := self.cached(i))}
        missing = [i for i in dict.fromkeys(object_ids) if i not in found]
        errors = []
        for start in range(0, len(missing), MAX_IDS):
            batch = missing[start:start + MAX_IDS]
            try:
                loaded = self._load(batch)
            except MuseumError as e:
                errors += [e] * len(missing[start:])
                break
            for artwork in loaded.values():
                self.remember(artwork)
            found |= loaded
        return {i: found[i] for i in object_ids if i in found}, errors

    def _load(self, object_ids: list[int], retries: int = 3) -> dict[int, dict]:
        data = self.get_json(API_URL, {**IMAGE_INFO, "pageids": "|".join(map(str, object_ids))}, retries)
        artworks = map(self._read, (data.get("query") or {}).get("pages") or [])
        return {a["object_id"]: a for a in artworks if a}

    def _read(self, page: dict) -> Optional[dict]:
        info = (page.get("imageinfo") or [{}])[0]
        meta = {k: str(v.get("value") or "") for k, v in (info.get("extmetadata") or {}).items()}
        if info.get("mime") != "image/jpeg" or meta.get("LicenseShortName", "").strip().lower() not in FREE_LICENSES:
            return None
        width, height = info["width"], info["height"]
        small = info.get("thumburl") or info["url"]
        if width <= LARGE_WIDTH:
            large = info["url"]
        elif f"/{SMALL_WIDTH}px-" in small:
            # The original can have more than 100 MB
            large = small.replace(f"/{SMALL_WIDTH}px-", f"/{LARGE_WIDTH}px-")
            width, height = LARGE_WIDTH, round(height * LARGE_WIDTH / width)
        else:
            return None
        return self.artwork(
            object_id=page["pageid"],
            title=title_of(meta.get("ObjectName"), page.get("title", "")),
            artist=artist_of(meta.get("Artist")),
            date=plain_text(meta.get("DateTimeOriginal")),
            image_url=large,
            image_url_small=small,
            width=width,
            height=height,
            museum_url=info.get("descriptionurl"),
        )

    def load_image(self, artwork: dict, small: bool = False) -> bytes:
        data = super().load_image(artwork, small)
        if small or max(artwork["width"], artwork["height"]) <= LARGE_WIDTH:
            return data
        # A portrait is 3840 px wide and much higher. The TV shows only 2160 px of that, but the image
        # with its matte would have 50 MB
        with Image.open(io.BytesIO(data)) as img:
            img.thumbnail((LARGE_WIDTH, LARGE_WIDTH), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            img.save(out, "JPEG", quality=95, **({"exif": exif} if (exif := img.info.get("exif")) else {}))
        return out.getvalue()
