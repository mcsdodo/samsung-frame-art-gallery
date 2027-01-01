"""Backend tests. Run from the repo root: python -m unittest discover tests"""
import asyncio
import io
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

_TMP = tempfile.TemporaryDirectory()
os.environ.setdefault("THUMBNAILS_DIR", str(Path(_TMP.name) / "thumbnails"))
os.environ.setdefault("IMAGES_DIR", str(Path(_TMP.name) / "images"))

from PIL import Image  # noqa: E402

from src.api import collections as collections_api  # noqa: E402
from src.api import tv as tv_api  # noqa: E402
from src.services import met_client, thumbnails, tv_settings  # noqa: E402
from src.services.image_processor import generate_preview, process_for_tv  # noqa: E402
from samsungframetv.exceptions import ChannelTimeoutError, UnauthorizedError  # noqa: E402
from websocket import WebSocketTimeoutException  # noqa: E402
from src.services import tv_client as tv_client_module  # noqa: E402
from src.services.tv_client import TVClient  # noqa: E402


def http_error(code):
    return urllib.error.HTTPError("http://x", code, "no", {}, None)


def sideways_jpeg():
    """A 60x40 file that the EXIF orientation turns into a 40x60 picture. Its shown top is red."""
    upright = Image.new("RGB", (40, 60), (0, 0, 255))
    upright.paste((255, 0, 0), (0, 0, 40, 30))
    exif = Image.Exif()
    exif[0x0112] = 6  # turn 90 degrees clockwise to show
    out = io.BytesIO()
    upright.rotate(90, expand=True).save(out, "JPEG", exif=exif, quality=95)
    return out.getvalue()


class FakeArt:
    def __init__(self, result):
        self.result = result
        self.shown = []

    def upload(self, data, matte, portrait_matte):
        return self.result

    def select_image(self, content_id):
        self.shown.append(content_id)


def tv_with(result):
    client = TVClient("192.0.2.1")
    art = FakeArt(result)
    client._tv = mock.Mock(art=lambda: art)
    return client, art


class TvUpload(unittest.TestCase):
    def test_the_library_returns_the_id_as_text(self):
        client, art = tv_with("MY_F0099")
        self.assertEqual(client.upload_artwork(b"x", display=True), {"content_id": "MY_F0099"})
        self.assertEqual(art.shown, ["MY_F0099"])

    def test_no_display_without_a_request(self):
        client, art = tv_with("MY_F0099")
        client.upload_artwork(b"x")
        self.assertEqual(art.shown, [])

    def test_a_missing_confirmation_is_an_error(self):
        client, art = tv_with(None)
        with self.assertRaisesRegex(RuntimeError, "did not confirm"):
            client.upload_artwork(b"x", display=True)
        self.assertEqual(art.shown, [])


class TvIpVariable(unittest.TestCase):
    def test_it_is_the_default_and_a_saved_choice_wins(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(tv_settings, "SETTINGS_FILE", Path(d) / "tv_settings.json"), \
                mock.patch.dict(os.environ, {"TV_IP": "192.0.2.7"}):
            self.assertEqual(tv_settings.load_settings().selected_tv_ip, "192.0.2.7")
            tv_settings.save_settings(tv_settings.TVSettings("192.0.2.8", "Other"))
            self.assertEqual(tv_settings.load_settings().selected_tv_ip, "192.0.2.8")

    def test_an_empty_variable_means_no_tv(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(tv_settings, "SETTINGS_FILE", Path(d) / "tv_settings.json"), \
                mock.patch.dict(os.environ, {"TV_IP": ""}):
            self.assertFalse(tv_settings.load_settings().configured)


class Pairing(unittest.TestCase):
    def run_pair(self, api_error=None, pair_error=None, token=None):
        """Returns the ports that the client used for the art channel and for the pairing."""
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(tv_client_module, "SETTINGS_FILE", Path(d) / "tv_settings.json"), \
                mock.patch.object(tv_client_module, "SamsungTVWS") as tv, \
                mock.patch.object(tv_client_module, "SamsungTVArt") as art:
            client = TVClient("192.0.2.1")
            if token:
                client._token_file.write_text(token)
            tv.return_value.art.return_value.get_api_version.side_effect = api_error or ["4.3.4"]
            art.return_value.pair.side_effect = pair_error or (lambda timeout: client._token_file.write_text("t1"))
            client.pair()
            client._get_tv()
            return tv.call_args.kwargs["port"], art.called

    def test_an_older_tv_stays_on_the_open_port(self):
        self.assertEqual(self.run_pair(), (8001, False))

    def test_a_tv_with_tokens_uses_the_secure_port(self):
        self.assertEqual(self.run_pair(api_error=ChannelTimeoutError({})), (8002, True))

    def test_a_saved_token_is_checked(self):
        self.assertEqual(self.run_pair(token="t0"), (8002, True))

    def test_no_allow_on_the_tv(self):
        for error in (ChannelTimeoutError({}), UnauthorizedError({}), WebSocketTimeoutException("x"), TimeoutError()):
            with self.subTest(error=error), self.assertRaisesRegex(tv_client_module.NotPairedError, "Press Allow"):
                self.run_pair(api_error=ChannelTimeoutError({}), pair_error=error)

    def test_the_status_says_that_the_pairing_is_missing(self):
        client = TVClient("192.0.2.1")
        art = mock.Mock()
        art.get_api_version.side_effect = ChannelTimeoutError({})
        client._tv = mock.Mock(art=lambda: art)
        status = client.get_status()
        self.assertFalse(status["connected"])
        self.assertTrue(status["needs_pairing"])


class DisplayLastReady(unittest.TestCase):
    def test_a_failed_last_image_does_not_stop_the_display(self):
        client = mock.Mock()
        client.upload_artwork.return_value = {"content_id": "a"}
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(tv_api, "IMAGES_DIR", Path(d)), \
                mock.patch.object(tv_api, "get_tv_client", return_value=client), \
                mock.patch.object(tv_api, "process_for_tv", side_effect=lambda data, *a: data):
            (Path(d) / "a.jpg").write_bytes(b"a")
            request = tv_api.UploadRequest(paths=["a.jpg", "missing.jpg"], display=True)
            results = asyncio.run(tv_api.upload_artwork(request))["results"]
        self.assertEqual([r["success"] for r in results], [True, False])
        client.upload_artwork.assert_called_once_with(b"a", True)


class Orientation(unittest.TestCase):
    def test_tv_image_and_preview_are_upright(self):
        data = sideways_jpeg()
        out = Image.open(io.BytesIO(process_for_tv(data, 0, 0)))
        w, h = out.size
        self.assertGreater(out.getpixel((w // 2, h // 4))[0], 200)
        self.assertGreater(out.getpixel((w // 2, 3 * h // 4))[2], 200)
        original = Image.open(io.BytesIO(generate_preview(data, 0, 0)[0]))
        self.assertLess(original.width, original.height)

    def test_thumbnail_and_size_are_upright(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "phone.jpg"
            path.write_bytes(sideways_jpeg())
            self.assertEqual(thumbnails.get_image_dimensions(path), (40, 60))
            thumb = Image.open(io.BytesIO(thumbnails.generate_thumbnail(path)))
            self.assertLess(thumb.width, thumb.height)

    def test_the_cleanup_keeps_current_cache_files(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(thumbnails, "IMAGES_DIR", Path(d)):
            path = Path(d) / "phone.jpg"
            path.write_bytes(sideways_jpeg())
            thumbnails.get_image_dimensions(path)
            thumbnails.generate_thumbnail(path)
            thumbnails.cleanup_orphaned_thumbnails()
            self.assertTrue(thumbnails.get_cache_path(str(path)).exists())
            self.assertTrue(thumbnails.get_dimensions_cache_path(str(path)).exists())


def met_object(i):
    return {"objectID": i, "primaryImage": f"http://img/{i}.jpg", "title": f"T{i}"}


class MetSearch(unittest.TestCase):
    def setUp(self):
        self.client = met_client.MetClient()
        self.urls = []
        patcher = mock.patch.object(met_client.time, "sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def search(self, total, ids=(1, 2), objects=None, **kwargs):
        def fetch(url):
            self.urls.append(url)
            if "/search?" in url:
                return {"total": total, "objectIDs": list(ids) or None}
            i = int(url.rsplit("/", 1)[1])
            return (objects or met_object)(i)
        with mock.patch.object(self.client, "_fetch_json", side_effect=fetch):
            return asyncio.run(self.client.search(**kwargs))

    def test_it_pages_on_the_server_with_all_filters(self):
        r = self.search(422, query="blue sea", department_id=11, medium="Paintings", highlights_only=True, page=3, page_size=48)
        self.assertEqual(self.urls[0], "https://collectionapi.metmuseum.org/public/collection/v1.1/search"
                         "?hasImages=true&limit=48&offset=96&departmentId=11&medium=Paintings&isHighlight=true&q=blue+sea")
        self.assertEqual((r["total"], r["has_more"], len(r["objects"]), r["skipped"]), (422, True, 2, 0))

    def test_no_text_means_everything(self):
        self.search(2)
        self.assertTrue(self.urls[0].endswith("&q=%2A"))

    def test_the_last_page_and_an_empty_result(self):
        self.assertFalse(self.search(96, page=2, page_size=48)["has_more"])
        self.assertEqual(self.search(0, ids=(), query="zzz")["objects"], [])

    def test_it_stops_at_the_limit_of_the_museum(self):
        r = self.search(14473, page=209, page_size=48)
        self.assertIn("limit=16&offset=9984", self.urls[0])
        self.assertFalse(r["has_more"])

    def test_rate_limited_objects_are_counted_not_hidden(self):
        def objects(i):
            if i == 2:
                raise http_error(403)
            return met_object(i)
        r = self.search(2, objects=objects)
        self.assertEqual(([o["object_id"] for o in r["objects"]], r["skipped"]), ([1], 1))

    def test_all_objects_rate_limited_is_an_error(self):
        def objects(i):
            raise http_error(403)
        with self.assertRaises(met_client.MetRateLimitError):
            self.search(2, objects=objects)

    def test_a_removed_object_is_not_an_error(self):
        def objects(i):
            raise http_error(404)
        self.assertEqual(self.search(2, objects=objects)["skipped"], 0)


class CollectionCovers(unittest.TestCase):
    def test_the_cover_is_the_first_item(self):
        item = mock.Mock
        local = mock.Mock(items=[item(type="local", path="a b/c.jpg")])
        empty = mock.Mock(items=[])
        met = mock.Mock(items=[item(type="met", object_id=7, path=None)])
        client = mock.Mock()
        client.get_object.return_value = {"primaryImageSmall": "http://img/7.jpg"}
        with mock.patch.object(collections_api, "get_met_client", return_value=client):
            covers = [asyncio.run(collections_api.cover_thumbnail(c)) for c in (local, empty, met)]
            self.assertEqual(covers, ["/api/images/a%20b%2Fc.jpg/thumbnail", None, "http://img/7.jpg"])
            client.get_object.side_effect = met_client.MetRateLimitError("x")
            self.assertIsNone(asyncio.run(collections_api.cover_thumbnail(met)))


if __name__ == "__main__":
    unittest.main()
