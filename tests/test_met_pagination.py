import asyncio
import os
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

_TMP = tempfile.TemporaryDirectory()
for _name in ("THUMBNAILS_DIR", "IMAGES_DIR", "DATA_DIR"):
    os.environ.setdefault(_name, os.path.join(_TMP.name, _name))

from pydantic import TypeAdapter, ValidationError  # noqa: E402

from src.api import met as met_api  # noqa: E402
from src.services.met_client import MetClient  # noqa: E402


class SearchPaginationTests(unittest.TestCase):
    def setUp(self):
        self.client = MetClient()
        self.requests = []

        def fetch(url):
            self.requests.append(url)
            params = parse_qs(urlsplit(url).query)
            offset = int(params["offset"][0])
            limit = int(params["limit"][0])
            return {"total": 14405, "objectIDs": list(range(offset, offset + limit))}

        self.client._fetch_json = fetch

        async def objects(ids):
            return [{"object_id": i} for i in ids], 0

        self.client._fetch_objects = objects

    def search(self, *args, **kwargs):
        data = asyncio.run(self.client.search(*args, **kwargs))
        data["objects"] = [o["object_id"] for o in data["objects"]]
        return data

    def test_every_browse_path_returns_page_two_and_full_total(self):
        calls = [
            lambda: met_api.get_highlights(page=2, page_size=24, medium="Oil on canvas"),
            lambda: met_api.search_objects(medium="Paintings", highlights=True, page=2, page_size=24),
            lambda: met_api.search_objects(department_id=11, page=2, page_size=24),
            lambda: met_api.search_objects("Van Gogh & sunflowers", 11, "Paintings", True, page=2, page_size=24),
        ]
        with mock.patch.object(met_api, "get_met_client", return_value=self.client), \
                mock.patch.object(met_api, "keys_on_tv", return_value=set()):
            for number, call in enumerate(calls):
                with self.subTest(number):
                    data = asyncio.run(call())
                    self.assertEqual([o["object_id"] for o in data["objects"]], list(range(24, 48)))
                    self.assertEqual(data["total"], 14405)
                    self.assertTrue(data["has_more"])
        self.assertEqual(len(self.requests), len(calls))
        for url in self.requests:
            self.assertEqual(urlsplit(url).path, "/public/collection/v1.1/search")
        search = parse_qs(urlsplit(self.requests[-1]).query)
        self.assertEqual(search["q"], ["Van Gogh & sunflowers"])
        self.assertEqual(search["departmentId"], ["11"])
        self.assertEqual(search["medium"], ["Paintings"])
        self.assertEqual(search["isHighlight"], ["true"])

    def test_page_cache_does_not_repeat_previous_page(self):
        first = self.search(medium="Paintings", page=1, page_size=24)
        second = self.search(medium="Paintings", page=2, page_size=24)
        self.assertTrue(set(first["objects"]).isdisjoint(second["objects"]))
        self.search(medium="Paintings", page=2, page_size=24)
        self.assertEqual(len(self.requests), 2)

    def test_last_accessible_page_respects_met_limit(self):
        data = self.search(medium="Paintings", page=209, page_size=48)
        self.assertEqual(data["objects"], list(range(9984, 10000)))
        self.assertFalse(data["has_more"])
        past_end = self.search(medium="Paintings", page=210, page_size=48)
        self.assertEqual(past_end["objects"], [])
        self.assertFalse(past_end["has_more"])
        self.assertEqual(len(self.requests), 1)

    def test_invalid_pagination_is_rejected(self):
        for kind, good, bad in ((met_api.Page, (1, 209), (0, -1)), (met_api.PageSize, (1, 100), (0, 101))):
            for value in good:
                self.assertEqual(TypeAdapter(kind).validate_python(value), value)
            for value in bad:
                with self.subTest(value), self.assertRaises(ValidationError):
                    TypeAdapter(kind).validate_python(value)


if __name__ == "__main__":
    unittest.main()
