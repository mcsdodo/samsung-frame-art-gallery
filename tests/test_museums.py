"""Tests of the museums. They do not use the network: tests/fixtures/museums.json has recorded answers."""
import asyncio
import io
import json
import os
import tempfile
import threading
import unittest
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, parse_qsl, urlsplit

_TMP = tempfile.TemporaryDirectory()
for _name in ("THUMBNAILS_DIR", "IMAGES_DIR", "DATA_DIR"):
    os.environ.setdefault(_name, os.path.join(_TMP.name, _name))

from PIL import Image  # noqa: E402

from src import main  # noqa: E402
from src.api import collections as collections_api  # noqa: E402
from src.api import museums as museums_api  # noqa: E402
from src.services import collections, preview_cache, tv_client, tv_uploads  # noqa: E402
from src.services.museums import MUSEUMS, Filters, MuseumBusyError, MuseumError, base, commons  # noqa: E402
from src.services.museums.cleveland import Cleveland  # noqa: E402
from src.services.museums.commons import START_IDS, Commons, artist_of, plain_text, title_of  # noqa: E402
from src.services.museums.met import Met  # noqa: E402

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "museums.json").read_text())
FIELDS = {"source", "object_id", "title", "artist", "date", "medium", "department", "image_url", "image_url_small",
          "width", "height", "is_low_res", "museum_url"}


def http_error(code):
    return urllib.error.HTTPError("http://x", code, "no", {}, None)


def picture(size=(30, 20)):
    out = io.BytesIO()
    Image.new("RGB", size, (200, 30, 30)).save(out, "JPEG")
    return out.getvalue()


class Answer(io.BytesIO):
    def __init__(self, data, headers=None):
        super().__init__(data)
        self.headers = headers or {}


def request(path, body=None):
    """(status, JSON) of a request to the app, through its routes."""
    path, _, query = path.partition("?")
    sent = []

    async def receive():
        return {"type": "http.request", "body": json.dumps(body).encode() if body is not None else b""}

    async def send(message):
        sent.append(message)

    asyncio.run(main.app({
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "scheme": "http", "root_path": "",
        "method": "GET" if body is None else "POST", "path": path, "raw_path": path.encode(),
        "query_string": query.encode(), "headers": [(b"content-type", b"application/json")],
        "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 80),
    }, receive, send))
    return sent[0]["status"], json.loads(b"".join(m.get("body", b"") for m in sent[1:]))


class MuseumTest(unittest.TestCase):
    """`self.reply(url, form)` gives the answer of the museum: JSON, bytes or an error."""

    def setUp(self):
        self.calls = []
        self.reply = lambda url, form: AssertionError(f"request to {url}")

        def urlopen(req, timeout):
            self.assertLessEqual(timeout, 10)
            form = dict(parse_qsl(req.data.decode())) if req.data else None
            self.calls.append((req.full_url, form))
            self.last_request = req
            answer = self.reply(req.full_url, form)
            if isinstance(answer, BaseException):
                raise answer
            return Answer(answer if isinstance(answer, bytes) else json.dumps(answer).encode())

        self.sleep = self.patch(base.time, "sleep")
        self.patch(base.urllib.request, "urlopen", side_effect=urlopen)

    def patch(self, *args, **kwargs):
        patcher = mock.patch.object(*args, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    @property
    def urls(self):
        return [url for url, _ in self.calls]


def met_object(i):
    return {"objectID": i, "primaryImage": f"http://img/{i}.jpg", "title": f"T{i}"}


class MetTest(MuseumTest):
    def setUp(self):
        super().setUp()
        self.met = Met()
        self.total, self.ids, self.object = 2, None, met_object

        def reply(url, form):
            if "/search?" not in url:
                return self.object(int(url.rsplit("/", 1)[1]))
            params = parse_qs(urlsplit(url).query)
            offset, limit = int(params["offset"][0]), int(params["limit"][0])
            return {"total": self.total, "objectIDs": list(range(offset + 1, offset + limit + 1)) if self.ids is None else self.ids}
        self.reply = reply

    def search(self, query="", page=1, page_size=2, **filters):
        r = self.met.search(query, Filters(**filters), page, page_size)
        return [o["object_id"] for o in r["objects"]], r

    def searches(self):
        return [u for u in self.urls if "/search?" in u]


class MetSearch(MetTest):
    def test_it_pages_on_the_server_with_all_filters(self):
        self.total, self.ids = 422, [1, 2]
        _, r = self.search("blue sea", 3, 48, department_id=11, medium="Paintings", highlights=True)
        self.assertEqual(self.urls[0], "https://collectionapi.metmuseum.org/public/collection/v1.1/search"
                         "?hasImages=true&limit=48&offset=96&departmentId=11&medium=Paintings&isHighlight=true&q=blue+sea")
        self.assertEqual((r["total"], r["has_more"], len(r["objects"]), r["skipped"]), (422, True, 2, 0))

    def test_no_text_means_everything(self):
        self.search()
        self.assertTrue(self.urls[0].endswith("&q=%2A"))

    def test_the_last_page_and_an_empty_result(self):
        self.total = 96
        self.assertFalse(self.search(page=2, page_size=48)[1]["has_more"])
        self.total, self.ids = 0, None
        self.reply = lambda url, form: {"total": 0, "objectIDs": None}
        self.assertEqual(self.search("zzz")[0], [])

    def test_it_stops_at_the_limit_of_the_museum(self):
        self.total = 14473
        ids, r = self.search(page=209, page_size=48)
        self.assertIn("limit=16&offset=9984", self.urls[0])
        self.assertEqual(ids, list(range(9985, 10001)))
        self.assertFalse(r["has_more"])
        ids, r = self.search(page=210, page_size=48)
        self.assertEqual((ids, r["has_more"], len(self.searches())), ([], False, 1))

    def test_the_cache_does_not_repeat_the_previous_page(self):
        self.total = 14405
        first, second = self.search(page=1)[0], self.search(page=2)[0]
        self.assertTrue(set(first).isdisjoint(second))
        self.search(page=2)
        self.assertEqual(len(self.urls), 6)

    def test_rate_limited_objects_are_counted_not_hidden(self):
        self.object = lambda i: http_error(403) if i == 2 else met_object(i)
        ids, r = self.search()
        self.assertEqual((ids, r["skipped"]), ([1], 1))

    def test_all_objects_rate_limited_is_an_error(self):
        self.object = lambda i: http_error(403)
        with self.assertRaises(MuseumBusyError):
            self.search()

    def test_a_block_stops_the_other_requests(self):
        self.object = lambda i: http_error(403)
        with self.assertRaises(MuseumBusyError):
            self.search(page_size=100)
        self.assertLessEqual(len(self.urls), 1 + 5 * 3 + 5 * 3)

    def test_no_connection_stops_the_other_requests(self):
        self.object = lambda i: TimeoutError("timed out")
        with self.assertRaisesRegex(MuseumError, "The Met did not answer: timed out"):
            self.search(page_size=100)
        self.assertLessEqual(len(self.urls), 1 + 2 * 5)

    def test_one_timeout_does_not_stop_the_other_requests(self):
        self.total = 48
        self.object = lambda i: TimeoutError("timed out") if i == 1 else met_object(i)
        ids, r = self.search(page_size=48)
        self.assertEqual((ids, r["skipped"]), (list(range(2, 49)), 1))

    def test_a_removed_object_is_not_an_error(self):
        self.object = lambda i: http_error(404)
        self.assertEqual(self.search()[1]["skipped"], 0)

    def test_objects_without_an_image_and_with_the_same_image(self):
        self.ids = [3, 2, 1]
        self.object = lambda i: {**met_object(i), "primaryImage": "" if i == 3 else "http://img/same.jpg"}
        self.assertEqual(self.search()[0], [2])

    def test_a_recorded_answer(self):
        self.reply = lambda url, form: FIXTURES["met_search" if "/search?" in url else "met_object"]
        r = self.met.get(437131)
        self.assertEqual(set(r), FIELDS)
        self.assertEqual(
            (r["source"], r["object_id"], r["title"], r["artist"], r["width"], r["is_low_res"]),
            ("met", 437131, "The Bodmer Oak, Fontainebleau Forest", "Claude Monet", 0, False))
        self.assertIn("/original/", r["image_url"])
        self.assertIn("/web-large/", r["image_url_small"])


class ClevelandSearch(MuseumTest):
    def setUp(self):
        super().setUp()
        self.museum = Cleveland()
        self.reply = lambda url, form: FIXTURES["cleveland_search" if "/artworks/?" in url else "cleveland_artwork"]

    def params(self):
        return parse_qs(urlsplit(self.urls[-1]).query, keep_blank_values=True)

    def test_filters_and_paging(self):
        r = self.museum.search("monet & sea", Filters(type="Painting", highlights=True, medium="x"), 2, 2)
        p = self.params()
        self.assertEqual(p.pop("fields"), ["id,title,creators,creation_date,technique,type,department,url,images,share_license_status"])
        self.assertEqual(p, {"cc0": [""], "has_image": ["1"], "limit": ["2"], "skip": ["2"], "q": ["monet & sea"],
                             "type": ["Painting"], "highlight": ["1"]})
        self.assertEqual((r["total"], r["has_more"], r["page"]), (12, True, 2))
        self.assertFalse(self.museum.search("monet", Filters(), 6, 2)["has_more"])
        self.museum.search("", Filters(), 1, 2)
        self.assertEqual(set(self.params()), {"cc0", "has_image", "limit", "skip", "fields"})

    def test_an_artwork(self):
        a = self.museum.search("monet", Filters(), 1, 2)["objects"][0]
        self.assertEqual(set(a), FIELDS)
        self.assertEqual(
            (a["source"], a["object_id"], a["title"], a["artist"], a["width"], a["height"], a["medium"], a["is_low_res"]),
            ("cleveland", 135382, "The Red Kerchief", "Claude Monet", 2732, 3400, "oil on fabric", False))
        self.assertTrue(a["image_url"].endswith("_print.jpg"))
        self.assertTrue(a["image_url_small"].endswith("_web.jpg"))
        # The search already has all data of the artwork
        self.assertEqual(self.museum.get(135382), a)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(Cleveland().get(135382), a)

    def test_the_artist_of_a_copy_or_a_workshop(self):
        memling = {"description": "Hans Memling (Netherlandish, 1494)", "role": "artist"}
        for creators, artist in (
            ([memling], "Hans Memling"), ([], "Unknown"), (None, "Unknown"), ([{"qualifier": "near the"}], "Unknown"),
            ([{**memling, "qualifier": "workshop of"}], "Workshop of Hans Memling"),
            ([memling, {"description": "Workshop", "qualifier": "and"}], "Hans Memling"),
        ):
            with self.subTest(creators):
                self.reply = lambda url, form: {"data": {**FIXTURES["cleveland_artwork"]["data"], "creators": creators}}
                self.assertEqual(Cleveland().get(1)["artist"], artist)

    def test_only_free_images_and_never_the_tiff(self):
        obj = FIXTURES["cleveland_artwork"]["data"]
        full, web = obj["images"]["full"], obj["images"]["web"]
        for change, url in (({"share_license_status": "Copyrighted"}, None), ({"images": {"full": full}}, None),
                            ({"images": None}, None), ({"images": {"full": full, "web": web, "print": None}}, web["url"])):
            with self.subTest(change):
                self.reply = lambda u, form: {"data": {**obj, **change}}
                a = Cleveland().get(1)
                self.assertEqual(a and a["image_url"], url)
        self.assertTrue(a["is_low_res"])

    def test_errors(self):
        self.reply = lambda url, form: http_error(404)
        self.assertIsNone(self.museum.get(1))
        for answer in (http_error(500), TimeoutError("timed out"), urllib.error.URLError("no route"), b"Internal Server Error", []):
            with self.subTest(answer):
                self.reply = lambda url, form: answer
                with self.assertRaises(MuseumError) as e:
                    self.museum.search("x", Filters(), 1, 2)
                self.assertNotIsInstance(e.exception, MuseumBusyError)
                self.assertIn("Cleveland Museum of Art did not answer", str(e.exception))
        self.sleep.assert_not_called()


class CommonsSearch(MuseumTest):
    def setUp(self):
        super().setUp()
        self.museum = Commons()
        self.reply = lambda url, form: FIXTURES["commons_search" if "gsrsearch" in form else "commons_files"]

    def test_the_search(self):
        r = self.museum.search("monet", Filters(), 2, 4)
        form = self.calls[0][1]
        self.assertEqual(form["gsrsearch"], "monet haswbstatement:P6243 filemime:image/jpeg filew:>2500")
        self.assertEqual((form["gsrlimit"], form["gsroffset"], form["gsrnamespace"]), ("4", "4", "6"))
        self.assertEqual((len(r["objects"]), r["total"], r["has_more"]), (3, 857, True))  # one is CC BY-SA
        self.assertIn("Impression, Sunrise", r["objects"][1]["title"])  # the order of the search
        self.assertEqual(self.museum.search("monet", Filters(), 2, 4), r)
        self.assertEqual(self.museum.get(r["objects"][0]["object_id"]), r["objects"][0])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.museum.search("monet", Filters(), 3000, 4)["objects"], [])

    def test_the_last_page_and_an_empty_result(self):
        self.reply = lambda url, form: {k: v for k, v in FIXTURES["commons_search"].items() if k != "continue"}
        self.assertFalse(self.museum.search("monet", Filters(), 1, 4)["has_more"])
        self.reply = lambda url, form: {"batchcomplete": True, "query": {"searchinfo": {"totalhits": 0}}}
        r = self.museum.search("zzz", Filters(), 1, 4)
        self.assertEqual((r["objects"], r["total"], r["has_more"]), ([], 0, False))

    def test_a_page_has_at_most_50_files(self):
        # The museum sends the data of only 50 files, and the next page must start after them
        self.museum.search("monet", Filters(), 2, 100)
        form = self.calls[0][1]
        self.assertEqual((form["gsrlimit"], form["gsroffset"]), ("50", "50"))
        self.reply = lambda url, form: {"query": {"pages": []}}
        for page in (1, 2):
            r = Commons().search("", Filters(), page, 100)
            self.assertEqual(self.calls[-1][1]["pageids"], "|".join(map(str, START_IDS[50 * page - 50:50 * page])))
            self.assertEqual((r["page_size"], r["has_more"]), (50, True))

    def test_a_busy_search_gets_more_tries_and_then_a_clear_message(self):
        answers = [FIXTURES["commons_busy"], FIXTURES["commons_busy"], FIXTURES["commons_search"]]
        self.reply = lambda url, form: answers.pop(0)
        self.assertEqual(len(self.museum.search("monet", Filters(), 1, 4)["objects"]), 3)
        self.assertEqual([c.args[0] for c in self.sleep.call_args_list], [1, 2])
        self.reply = lambda url, form: FIXTURES["commons_busy"]
        with self.assertRaises(MuseumBusyError) as e:
            self.museum.search("manet", Filters(), 1, 4)
        self.assertEqual(str(e.exception), "Wikimedia Commons is too busy now. Try again in a minute")
        self.reply = lambda url, form: {"error": {"code": "x", "info": "a &lt;b&gt;"}}
        with self.assertRaisesRegex(MuseumError, "a <b>"):
            self.museum.search("x", Filters(), 1, 4)

    def test_the_start_page_does_not_search(self):
        self.assertGreater(len(START_IDS), 200)
        self.assertEqual(len(START_IDS), len(set(START_IDS)))
        pages = {p["pageid"]: p for p in FIXTURES["commons_files"]["query"]["pages"] if "pageid" in p}
        known = [576935, 155925, 158213, 1]
        self.reply = lambda url, form: {"query": {"pages": [
            pages.get(int(i), {"pageid": int(i), "missing": True}) for i in sorted(form["pageids"].split("|"))]}}
        with mock.patch.object(commons, "START_IDS", known):
            r = self.museum.search("", Filters(), 1, 3)
            self.assertEqual([o["object_id"] for o in r["objects"]], known[:3])
            self.assertEqual((r["total"], r["has_more"]), (4, True))
            r = self.museum.search("", Filters(), 2, 3)
            self.assertEqual((r["objects"], r["has_more"], r["skipped"]), ([], False, 0))

    def test_one_request_has_at_most_50_files(self):
        self.reply = lambda url, form: {"query": {"pages": []}}
        self.assertEqual(self.museum.get_many(range(1, 121)), ({}, []))
        self.assertEqual([len(f["pageids"].split("|")) for _, f in self.calls], [50, 50, 20])
        self.reply = lambda url, form: http_error(429)
        self.assertEqual(len(self.museum.get_many(range(1, 121))[1]), 120)

    def test_files(self):
        found, _ = self.museum.get_many([155925])
        self.assertIsNone(self.museum.get(107979521))  # CC BY-SA
        a = found[155925]
        self.assertEqual(set(a), FIELDS)
        self.assertEqual((a["title"], a["artist"], a["date"]), ("The Tailor", "Giovanni Battista Moroni", "from 1565 until 1570"))
        self.assertIn("/3840px-", a["image_url"])
        self.assertIn("/960px-", a["image_url_small"])
        info = FIXTURES["commons_files"]["query"]["pages"]
        original = next(p for p in info if p.get("pageid") == 155925)["imageinfo"][0]
        self.assertEqual(a["width"], 3840)
        self.assertAlmostEqual(a["height"] / a["width"], original["height"] / original["width"], 3)
        small = self.museum.get(576935)  # 3000 px wide: no larger size exists
        self.assertEqual(small["width"], 3000)
        self.assertIn("//upload.wikimedia.org/", small["image_url"])

    def test_plain_text(self):
        for html, text in (
            (None, ""), ("A &amp; B", "A & B"), ("1565\xa0<span><img src='x'></span>", "1565"),
            ('x<div style="display: none;">a<br><b>b</b><img></div> y', "x y"),
            ("<div>One</div><div>Two</div>", "One Two"), ("<script>alert(1)</script>ok", "ok"), ("a" * 999, "a" * 300),
        ):
            self.assertEqual(plain_text(html), text)
        self.assertEqual(title_of("", "File:A b.c.jpg"), "A b.c")
        for page in FIXTURES["commons_files"]["query"]["pages"] + FIXTURES["commons_search"]["query"]["pages"]:
            a = self.museum._read(page)
            for name in ("title", "artist", "date"):
                self.assertNotRegex(a[name] if a else "", "<|QS:|&amp;")

    def test_texts_with_links_and_footnotes(self):
        for html, title in (
            ('<i>King</i><div style="display: none;">label QS:Lde,"Karl I."</div><div style="display: none;">label QS:Len,'
             '"Equestrian portrait of <a href="https://en.wikipedia.org/wiki/Charles_I" class="extiw" title="en:Charles I">'
             'Charles I</a>"</div>', "Equestrian portrait of Charles I"),
            ('<i>x</i><div style="display: none;">title QS:P1476,en:"Arrangement in Grey and Black No. 1<sup id="cite_ref-1" '
             'class="reference"><a href="#cite_note-1"><span class="cite-bracket">[</span>N 1</a></sup>"</div>'
             '<div style="display: none;">label QS:Len,"Mother"</div>', "Arrangement in Grey and Black No. 1"),
        ):
            self.assertEqual(title_of(html, "File:x.jpg"), title)
        for html, artist in (
            ('<div class="fn value">\nHovhannes Aivazovsky (1817 - 1900) \u2013 painter (Russian)<br> Born in Feodosia.<br> '
             '<a href="http://www.googleartproject.com/artist/x/1/">Details on Google Art Project</a></div>', "Hovhannes Aivazovsky"),
            ("Pieter Brueghel (II)", "Pieter Brueghel (II)"), (None, ""),
        ):
            self.assertEqual(artist_of(html), artist)

    def test_a_large_portrait_becomes_smaller(self):
        artwork = {"image_url": "https://x/a.jpg", "image_url_small": "https://x/b.jpg", "width": 3840, "height": 5760}
        self.reply = lambda url, form: picture((3840, 5760))
        self.assertEqual(Image.open(io.BytesIO(self.museum.load_image(artwork))).size, (2560, 3840))
        self.reply = lambda url, form: b"small"
        self.assertEqual(self.museum.load_image(artwork, small=True), b"small")
        self.assertEqual(self.museum.load_image({**artwork, "height": 2000}), b"small")


class Download(MuseumTest):
    def test_the_address(self):
        self.reply = lambda url, form: b"x"
        Commons().fetch_image("https://x/a b%2C\u00e9.jpg?utm=1")
        self.assertEqual(self.urls, ["https://x/a%20b%2C%C3%A9.jpg?utm=1"])
        self.assertIn("samsung-frame-art-gallery", self.last_request.get_header("User-agent"))
        with self.assertRaises(MuseumError):
            Met().fetch_image("file:///etc/passwd")
        self.assertEqual(len(self.urls), 1)

    def test_limits(self):
        self.reply = lambda url, form: b"x" * 1000
        with mock.patch.object(base, "MAX_IMAGE_BYTES", 1000):
            self.assertEqual(len(Met().fetch_image("https://x/a")), 1000)
        with mock.patch.object(base, "MAX_IMAGE_BYTES", 999), self.assertRaisesRegex(MuseumError, "larger than"):
            Met().fetch_image("https://x/a")
        with mock.patch.object(base, "IMAGE_TIMEOUT", -1), self.assertRaisesRegex(MuseumError, "too slow"):
            Met().fetch_image("https://x/a")
        with mock.patch.object(base.urllib.request, "urlopen", return_value=Answer(b"x", {"Content-Length": "2"})), \
                self.assertRaisesRegex(MuseumError, "stopped"):
            Met().fetch_image("https://x/a")

    def test_the_cache_has_a_limit(self):
        cache = base.Cache(max_entries=2)
        for key in "abc":
            cache.set(key, key)
        self.assertEqual([cache.get(k) for k in "abc"], [None, "b", "c"])
        cache.set("c", 1, seconds=-1)
        self.assertIsNone(cache.get("c"))


class MuseumRoutes(MuseumTest):
    """The routes, the upload records and the collections for all museums."""

    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.patch(tv_uploads, "UPLOADS_FILE", root / "uploads.json")
        self.patch(collections, "COLLECTIONS_FILE", root / "collections.json")
        self.patch(preview_cache, "CACHE_DIR", root)
        self.patch(museums_api, "get_preview_cache", return_value=preview_cache.PreviewCache())
        self.museums = {"met": Met(), "cleveland": Cleveland(), "commons": Commons()}
        patcher = mock.patch.dict(MUSEUMS, self.museums)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.tv = mock.Mock(ip="192.0.2.1")
        self.sent = []

        def upload_artwork(data, display, origin):
            self.sent.append((origin.source, origin.source_key, origin.name, display))
            tv_uploads.add(self.tv.ip, f"MY_F{len(self.sent)}", origin)
            return {"content_id": f"MY_F{len(self.sent)}"}
        self.tv.upload_artwork.side_effect = upload_artwork
        self.patch(museums_api, "get_tv_client", return_value=self.tv)
        self.patch(tv_client, "get_tv_client", return_value=self.tv)

        self.down = ()

        def reply(url, form):
            source = next(s for s, host in (("met", "met"), ("cleveland", "cleveland"), ("commons", "wikimedia")) if host in url)
            if source in self.down:
                return http_error(429)
            if ".jpg" in url:
                return picture()
            if source == "met":
                return FIXTURES["met_search" if "/search?" in url else "met_object"]
            if source == "cleveland":
                return FIXTURES["cleveland_search" if "/artworks/?" in url else "cleveland_artwork"]
            return FIXTURES["commons_search" if "gsrsearch" in form else "commons_files"]
        self.reply = reply
        self.ids = {"met": 437131, "cleveland": 135382, "commons": 155925}

    def test_search_preview_and_upload_work_the_same_for_each_museum(self):
        for number, (source, object_id) in enumerate(self.ids.items(), 1):
            with self.subTest(source):
                root = f"/api/museums/{source}"
                # The same id in another museum must not get the mark
                other = tv_uploads.Origin("x", "local", str(object_id))
                tv_uploads.add(self.tv.ip, f"other{number}", other)
                body = {"object_ids": [object_id], "crop_percent": 5, "matte_percent": 10}
                status, r = request(f"{root}/preview", body)
                self.assertEqual((status, set(r["previews"][0])), (200, {"source", "id", "name", "original_url", "processed_url"}))
                self.assertEqual((r["previews"][0]["id"], r["previews"][0]["source"]), (object_id, source))
                loaded = len(self.calls)
                self.assertEqual(request(f"{root}/preview", body)[1], r)
                self.assertEqual(len(self.calls), loaded)

                self.assertFalse(any(a["on_tv"] for a in request(f"{root}/search?q=monet&page_size=2")[1]["objects"]))
                status, r = request(f"{root}/upload", {**body, "display": True})
                self.assertEqual((status, r["results"]), (200, [{
                    "source": source, "object_id": object_id, "success": True, "content_id": f"MY_F{number}",
                    "title": self.museums[source].get(object_id)["title"]}]))
                self.assertEqual(self.sent[-1][:2] + self.sent[-1][3:], (source, str(object_id), True))
                self.assertEqual(tv_client.keys_on_tv(source), {str(object_id)})
                self.assertEqual(tv_uploads.names(self.tv.ip)[f"MY_F{number}"], r["results"][0]["title"])
        marks = request("/api/museums/cleveland/search?q=monet&page_size=2")[1]["objects"]
        self.assertEqual([a["on_tv"] for a in marks], [True, False])

    def test_the_filters_and_the_old_address(self):
        query = "q=blue%20sea&department_id=11&medium=Paintings&highlights=true&page=2&page_size=24"
        status, r = request(f"/api/met/search?{query}")
        self.assertEqual((status, r["objects"][0]["source"], r["page"]), (200, "met", 2))
        self.assertIn("limit=24&offset=24&departmentId=11&medium=Paintings&isHighlight=true&q=blue+sea", self.urls[0])
        self.assertEqual(request(f"/api/museums/met/search?{query}")[1], r)
        status, r = request("/api/met/upload", {"object_ids": [437131]})
        self.assertEqual((r["results"][0]["success"], self.sent[0][:2]), (True, ("met", "437131")))
        request("/api/museums/cleveland/search?type=Print&highlights=true")
        self.assertIn("type=Print&highlight=1", self.urls[-1])

        self.reply = lambda url, form: {"departments": [{"departmentId": 1, "displayName": "D"}]}
        for path in ("/api/met/departments", "/api/museums/met/departments"):
            self.assertEqual(request(path), (200, {"departments": [{"departmentId": 1, "displayName": "D"}]}))
        self.assertEqual(request("/api/museums/commons/departments"), (200, {"departments": []}))

    def test_wrong_requests(self):
        self.assertEqual(request("/api/museums/louvre/search")[0], 404)
        for query in ("page=0", "page=-1", "page_size=0", "page_size=101"):
            self.assertEqual(request(f"/api/museums/met/search?{query}")[0], 422)
        self.assertEqual(self.calls, [])
        museums_api.get_tv_client.return_value = None
        self.assertEqual(request("/api/museums/met/upload", {"object_ids": [1]}), (503, {"detail": "No TV configured"}))

    def test_one_busy_museum(self):
        self.down = ("commons",)
        message = {"detail": "Wikimedia Commons is too busy now. Try again in a minute"}
        self.assertEqual(request("/api/museums/commons/search?q=monet"), (503, message))
        self.assertEqual(request("/api/museums/commons/search"), (503, message))
        self.assertEqual(request("/api/museums/commons/preview", {"object_ids": [1]}), (503, message))
        r = request("/api/museums/commons/upload", {"object_ids": [1]})[1]["results"][0]
        self.assertEqual((r["success"], r["retry"], self.sent), (False, True, []))
        self.assertIn("too busy", r["error"])
        self.assertEqual(request("/api/museums/cleveland/search")[0], 200)

        self.reply = lambda url, form: {"data": [{"share_license_status": "CC0", "images": {"web": {"url": "x"}}}]}
        self.assertEqual(request("/api/museums/cleveland/search?q=new"), (502, {"detail": "The app cannot read the answer of the museum"}))

    def test_upload_errors_that_do_not_change_with_a_new_try(self):
        self.reply = lambda url, form: b"no picture" if ".jpg" in url else FIXTURES["cleveland_artwork"]
        r = request("/api/museums/cleveland/upload", {"object_ids": [1]})[1]["results"][0]
        self.assertEqual((r["success"], r["retry"]), (False, False))
        self.reply = lambda url, form: http_error(404)
        r = request("/api/museums/cleveland/upload", {"object_ids": [2]})[1]["results"][0]
        self.assertEqual((r["success"], r["retry"]), (False, False))

    def test_display_shows_the_last_image_that_is_ready(self):
        request("/api/museums/commons/upload", {"object_ids": [155925, 158213, 1], "display": True})
        self.assertEqual([(s[1], s[3]) for s in self.sent], [("155925", False), ("158213", True)])

    def test_a_mixed_collection(self):
        cid = request("/api/collections", {"name": "c"})[1]["id"]
        items = [{"type": s, "object_id": i} for s, i in self.ids.items()]
        bad = [{"type": "louvre", "object_id": 1}, {"type": "met"}, {"type": "met", "object_id": "1"}]
        self.assertEqual(request(f"/api/collections/{cid}/items", items + bad + items)[0], 422)
        self.assertEqual(request(f"/api/collections/{cid}/items", {"items": items + bad + items})[1]["item_count"], 3)
        tv_uploads.add(self.tv.ip, "a", tv_uploads.Origin("x", "commons", "155925"))

        status, r = request(f"/api/collections/{cid}/items")
        self.assertEqual([(i["type"], i["object_id"], i["on_tv"]) for i in r["items"]],
                         [("met", 437131, False), ("cleveland", 135382, False), ("commons", 155925, True)])
        self.assertEqual(set(r["items"][0]), FIELDS | {"type", "on_tv", "added_at"})
        self.assertEqual(r["unavailable_count"], 0)

        for source, museum in self.museums.items():
            museum.cache = base.Cache()
        self.down = ("met",)
        r = request(f"/api/collections/{cid}/items")[1]
        self.assertEqual(([i["type"] for i in r["items"]], r["unavailable_count"]), (["cleveland", "commons"], 1))
        self.assertIsNone(request("/api/collections")[1]["collections"][0]["preview_thumbnail"])

        keys = [(t, i) for t, i in self.ids.items()]
        stored = lambda: [(i.type, i.object_id) for i in collections.load_collections().collections[0].items]  # noqa: E731
        collections.reorder_collection_items(cid, [items[2], items[2], {"type": "x"}, items[0]])
        self.assertEqual(stored(), [keys[2], keys[0], keys[1]])
        self.assertTrue(request("/api/collections")[1]["collections"][0]["preview_thumbnail"].startswith("https://thumb.wikimedia.org/"))
        # The same id in another museum, or an item without an id, removes nothing
        collections.remove_items_from_collection(cid, [{"type": "met", "object_id": 155925}, {"type": "commons"}])
        self.assertEqual(len(stored()), 3)
        collections.remove_items_from_collection(cid, [items[0]])
        self.assertEqual(stored(), [keys[2], keys[1]])

    def test_museums_without_a_connection_do_not_stop_a_collection(self):
        both = threading.Barrier(2)
        answer = self.reply

        def reply(url, form):
            if "wikimedia" in url:
                return answer(url, form)
            if url.endswith("/1") or "/1?" in url:
                both.wait(5)  # The Met and Cleveland load at the same time
            return TimeoutError("timed out")
        self.reply = reply
        images = Path(os.environ["IMAGES_DIR"])
        images.mkdir(exist_ok=True)
        self.addCleanup((images / "mixed.jpg").unlink)
        (images / "mixed.jpg").write_bytes(picture())
        items = [{"type": s, "object_id": i} for s in ("met", "cleveland") for i in range(1, 51)]
        items += [{"type": "commons", "object_id": 155925}, {"type": "local", "path": "mixed.jpg"}]
        cid = request("/api/collections", {"name": "c"})[1]["id"]
        request(f"/api/collections/{cid}/items", {"items": items})
        r = request(f"/api/collections/{cid}/items")[1]
        self.assertEqual(([i["type"] for i in r["items"]], r["unavailable_count"]), (["commons", "local"], 100))
        self.assertFalse(both.broken)
        self.assertLessEqual(len(self.calls), 2 * 2 * 5 + 1)

    def test_covers_do_not_block_the_other_threads(self):
        for number in range(12):
            cid = request("/api/collections", {"name": f"c{number}"})[1]["id"]
            request(f"/api/collections/{cid}/items", {"items": [{"type": "commons", "object_id": number + 1}]})
        release = threading.Event()
        self.addCleanup(release.set)
        self.reply = lambda url, form: release.wait(10) and TimeoutError("timed out")

        async def run():
            asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(2))
            covers = asyncio.create_task(collections_api.list_collections())
            while len(self.calls) < 2:
                await asyncio.sleep(0.01)
            try:
                await asyncio.wait_for(asyncio.to_thread(str), 2)
            finally:
                release.set()
            return await covers
        self.assertEqual({c["preview_thumbnail"] for c in asyncio.run(run())["collections"]}, {None})

    def test_old_collections_and_records_stay_valid(self):
        collections.COLLECTIONS_FILE.write_text(json.dumps({"version": 1, "collections": [{
            "id": "a", "name": "old", "created_at": "2025", "items": [
                {"type": "met", "object_id": 437131, "added_at": "2025"}, {"type": "future", "object_id": 1}]}]}))
        tv_uploads.UPLOADS_FILE.write_text(json.dumps({
            "uploads": [{"tv": "192.0.2.1", "content_id": "MY_F9", "name": "Oak", "source": "met", "source_key": "437131", "time": "2025"}],
            "on_tv": {"192.0.2.1": ["MY_F9"]}}))
        r = request("/api/collections/a/items")[1]
        self.assertEqual([(i["type"], i["on_tv"], i["added_at"]) for i in r["items"]], [("met", True, "2025")])
        self.assertEqual(r["unavailable_count"], 1)
        collections.reorder_collection_items("a", [])
        self.assertEqual(len(collections.load_collections().collections[0].items), 2)


if __name__ == "__main__":
    unittest.main()
