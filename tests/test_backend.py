"""Backend tests. Run from the repo root: python -m unittest discover tests"""
import asyncio
import io
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

_TMP = tempfile.TemporaryDirectory()
os.environ.setdefault("THUMBNAILS_DIR", str(Path(_TMP.name) / "thumbnails"))
os.environ.setdefault("IMAGES_DIR", str(Path(_TMP.name) / "images"))
os.environ.setdefault("DATA_DIR", str(Path(_TMP.name) / "data"))
os.environ.pop("TV_IP", None)

from fastapi import HTTPException, UploadFile  # noqa: E402
from PIL import Image  # noqa: E402

from src import main  # noqa: E402
from src.api import collections as collections_api  # noqa: E402
from src.api import images as images_api  # noqa: E402
from src.api import met as met_api  # noqa: E402
from src.api import tv as tv_api  # noqa: E402
from src.services import (  # noqa: E402
    collections, local_images, met_client, thumbnails, tv_settings, tv_uploads
)
from src.services.image_processor import generate_preview, process_for_tv  # noqa: E402
from samsungframetv.exceptions import (  # noqa: E402
    ArtStorageFullError, ArtTemporarilyUnavailableError, ArtTimeoutError, ChannelTimeoutError, UnauthorizedError
)
from websocket import WebSocketConnectionClosedException, WebSocketTimeoutException  # noqa: E402
from src import backfill_uploads  # noqa: E402
from src.services import tv_client as tv_client_module  # noqa: E402
from src.services import tv_discovery  # noqa: E402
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
        self.on_tv = []
        self.open = mock.Mock()

    def upload(self, data, matte, portrait_matte):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

    def select_image(self, content_id):
        self.shown.append(content_id)

    def available(self):
        return [{"content_id": i} for i in self.on_tv]

    def delete(self, content_id):
        self.on_tv.remove(content_id)
        return True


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

    def test_only_an_error_before_the_picture_allows_a_new_try(self):
        for result, retry in (
            (None, False),  # the TV did not confirm
            (WebSocketConnectionClosedException("lost"), False),  # maybe after the last byte
            (ConnectionResetError("lost"), False),
            (ArtTimeoutError("no answer to send_image"), True),
            (ArtTemporarilyUnavailableError(-10), True),
            (ArtStorageFullError(-11), False),
        ):
            with self.subTest(repr(result)), self.assertRaises(Exception) as caught:
                tv_with(result)[0].upload_artwork(b"x")
            self.assertEqual(getattr(caught.exception, "retry", False), retry, repr(result))

    def test_a_tv_that_does_not_answer_gets_no_picture(self):
        for error, retry in ((ConnectionRefusedError("off"), True), (WebSocketTimeoutException("off"), True),
                             (UnauthorizedError("press Allow"), False)):
            client, art = tv_with("MY_F0099")
            art.open.side_effect = error
            art.upload = mock.Mock()
            with self.subTest(repr(error)), self.assertRaises(Exception) as caught:
                client.upload_artwork(b"x")
            self.assertEqual(getattr(caught.exception, "retry", False), retry)
            art.upload.assert_not_called()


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


class TvSearch(unittest.TestCase):
    def test_only_private_networks_and_no_duplicates(self):
        nets = tv_discovery.home_networks(["192.168.7.3", None, "", "8.8.8.8", "169.254.169.254", "x", "192.168.7.9", "10.1.2.3"])
        self.assertEqual([str(n) for n in nets], ["192.168.7.0/24", "10.1.2.0/24"])

    def test_the_answers_of_the_addresses_and_the_multicast_become_one_list(self):
        tv = tv_discovery.DiscoveredTV
        with mock.patch.object(tv_discovery, "_own_address", return_value=None), \
                mock.patch.object(tv_discovery, "_probe", side_effect=lambda ip: tv(ip, "Probe") if ip == "192.168.7.5" else None), \
                mock.patch.object(tv_discovery, "_discover_ssdp", return_value=[tv("192.168.7.5", "M"), tv("192.168.7.6", "M")]):
            found = tv_discovery.discover_tvs(["192.168.7.3"])
        self.assertEqual([(t.ip, t.name) for t in found], [("192.168.7.5", "Probe"), ("192.168.7.6", "M")])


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


class ConnectTv(unittest.TestCase):
    """POST /api/tv/settings with fake TVs: .1 wants a token, all others do not answer."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name) / "data"
        self.while_waiting = lambda: None
        test = self

        class Art:
            def __init__(self, ip, port=None, token_file=None, **_):
                self.ip, self.token_file = ip, token_file

            def supported(self):
                if self.ip != "192.0.2.1":
                    raise OSError("no route")
                return True

            def get_api_version(self):
                self.supported()
                if not self.token_file:
                    raise ChannelTimeoutError({})
                return "4.3.4"

            def available(self):
                self.get_api_version()
                return []

            def pair(self, timeout):
                self.supported()
                test.while_waiting()
                Path(self.token_file).write_text("t1")

        for target, name, value in (
            (tv_settings, "SETTINGS_FILE", self.data / "tv_settings.json"),
            (tv_client_module, "SETTINGS_FILE", self.data / "tv_settings.json"),
            (tv_uploads, "UPLOADS_FILE", self.data / "tv_uploads.json"),
            (tv_client_module, "SamsungTVArt", Art),
            (tv_client_module, "SamsungTVWS", lambda ip, **k: mock.Mock(art=lambda: Art(ip, **k))),
            (TVClient, "_instance", None),
            (TVClient, "_current_ip", None),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def connect(self, ip):
        return asyncio.run(tv_api.set_tv_settings(tv_api.TVSettingsRequest(ip=ip)))

    def test_only_an_ip_address_is_accepted(self):
        for ip in ("192.0.2.1/../../pwn.jpg", "192.0.2.1/", "../x", "tv.example", "", "192.0.2.1 ", "192.0.2.256", "a\0"):
            with self.subTest(ip), self.assertRaises(HTTPException) as e:
                self.connect(ip)
            self.assertEqual((e.exception.status_code, e.exception.detail), (400, "Please enter a valid IP address"))
        self.assertFalse(self.data.exists())

    def test_the_token_file_stays_in_the_data_folder(self):
        for ip in ("192.0.2.1/../../pwn.jpg", "..", "fe80::1%/../../x", "a\0b"):  # from TV_IP or the settings file
            self.assertEqual(TVClient(ip)._token_file.resolve().parent, self.data.resolve())
        self.assertEqual(TVClient("192.0.2.1")._token_file.name, "tv_token_192.0.2.1")

    def test_another_request_during_the_wait_for_allow(self):
        for current in (False, True):
            with self.subTest(current=current):
                TVClient._instance = TVClient._current_ip = None
                if current:  # for example TV_IP
                    TVClient.configure("192.0.2.1")
                    (self.data / "tv_token_192.0.2.1").unlink()

                def request():
                    with self.assertRaises(HTTPException):
                        asyncio.run(tv_api.list_artwork())
                self.while_waiting = request
                self.assertTrue(self.connect("192.0.2.1")["success"])
                self.assertTrue(TVClient.get_instance().get_status()["connected"])
                self.assertEqual(asyncio.run(tv_api.list_artwork())["count"], 0)

    def test_the_client_that_pairs_forgets_a_connection_without_the_token(self):
        client = TVClient("192.0.2.1")
        self.while_waiting = client._get_tv
        client.pair()
        self.assertTrue(client.get_status()["connected"])

    def test_a_wrong_address_keeps_the_current_tv(self):
        self.connect("192.0.2.1")
        before = TVClient.get_instance()
        with self.assertRaises(HTTPException) as e:
            self.connect("192.0.2.99")
        self.assertEqual(e.exception.status_code, 400)
        self.assertIs(TVClient.get_instance(), before)
        self.assertTrue(asyncio.run(tv_api.get_status())["connected"])
        self.assertEqual(tv_settings.load_settings().selected_tv_ip, "192.0.2.1")


class OneUploadAtATime(unittest.TestCase):
    def test_two_devices(self):
        active, most = [], []

        def upload(data, matte, portrait_matte):
            active.append(1)
            most.append(len(active))
            time.sleep(0.02)
            active.pop()
            return "MY_F0001"
        clients = []
        for _ in range(3):  # a new connection makes a new client
            client, art = tv_with("x")
            art.upload = upload
            clients.append(client)
        threads = [threading.Thread(target=c.upload_artwork, args=(b"x",)) for c in clients]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(most, [1, 1, 1])


class DisplayLastReady(unittest.TestCase):
    def test_a_failed_last_image_does_not_stop_the_display(self):
        client = mock.Mock()
        client.upload_artwork.return_value = {"content_id": "a"}
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(local_images, "IMAGES_DIR", Path(d)), \
                mock.patch.object(tv_api, "get_tv_client", return_value=client), \
                mock.patch.object(tv_api, "process_for_tv", side_effect=lambda data, *a: data):
            (Path(d) / "a.jpg").write_bytes(b"a")
            request = tv_api.UploadRequest(paths=["a.jpg", "missing.jpg"], display=True)
            results = asyncio.run(tv_api.upload_artwork(request))["results"]
        self.assertEqual([r["success"] for r in results], [True, False])
        client.upload_artwork.assert_called_once_with(b"a", True, tv_uploads.Origin("a.jpg", "local", "a.jpg"))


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
        with tempfile.TemporaryDirectory() as d, mock.patch.object(local_images, "IMAGES_DIR", Path(d)):
            path = Path(d) / "phone.jpg"
            path.write_bytes(sideways_jpeg())
            thumbnails.get_image_dimensions(path)
            thumbnails.generate_thumbnail(path)
            thumbnails.cleanup_orphaned_thumbnails()
            self.assertTrue(thumbnails.get_cache_path(str(path)).exists())
            self.assertTrue(thumbnails.get_dimensions_cache_path(str(path)).exists())

    def test_the_cleanup_keeps_the_picture_of_the_phone_preview(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(local_images, "IMAGES_DIR", Path(d)):
            path = Path(d) / "a.jpg"
            path.write_bytes(sideways_jpeg())
            thumbnails.generate_thumbnail(path, 1200)
            thumbnails.cleanup_orphaned_thumbnails()
            self.assertTrue(thumbnails.get_cache_path(str(path), 1200).exists())
            path.unlink()
            thumbnails.cleanup_orphaned_thumbnails()
            self.assertFalse(thumbnails.get_cache_path(str(path), 1200).exists())


class Thumbnails(unittest.TestCase):
    def test_the_fast_decode_keeps_the_size(self):
        with tempfile.TemporaryDirectory() as d:
            for size, shown in (((6000, 4000), (200, 133)), ((4000, 6000), (133, 200)), ((6000, 500), (200, 17)),
                                ((300, 150), (200, 100)), ((90, 60), (90, 60))):
                path = Path(d) / f"{size[0]}x{size[1]}.jpg"
                Image.new("RGB", size).save(path)
                with self.subTest(size):
                    self.assertEqual(Image.open(io.BytesIO(thumbnails.generate_thumbnail(path))).size, shown)

    def test_a_second_request_never_gets_a_part_of_the_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.jpg"
            path.write_bytes(sideways_jpeg())
            with mock.patch.object(Path, "write_bytes", autospec=True, side_effect=OSError("disk full")) as write, \
                    self.assertRaises(OSError):
                thumbnails.generate_thumbnail(path)
            self.assertNotEqual(write.call_args.args[0], thumbnails.get_cache_path(str(path)))
            self.assertFalse(thumbnails.get_cache_path(str(path)).exists())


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


def picture(fmt="JPEG", size=(30, 20), mode="RGB", **kwargs):
    out = io.BytesIO()
    Image.new(mode, size, 0).save(out, fmt, **kwargs)
    return out.getvalue()


class TempFolders(unittest.TestCase):
    """Each test gets its own folders for the images and the data, and no TV."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.images = Path(tmp.name) / "images"
        self.data = Path(tmp.name) / "data"
        self.images.mkdir()
        for target, name, value in (
            (local_images, "IMAGES_DIR", self.images),
            (local_images, "PHONE_DIR", self.data / "From phone"),
            (tv_uploads, "UPLOADS_FILE", self.data / "tv_uploads.json"),
            (collections, "COLLECTIONS_FILE", self.data / "collections.json"),
            (tv_settings, "SETTINGS_FILE", self.data / "tv_settings.json"),
            (TVClient, "_instance", None),
            (TVClient, "_current_ip", None),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def connect(self, result="MY_F0001", ip="192.0.2.1"):
        client = TVClient.configure(ip)
        art = FakeArt(result)
        client._tv = mock.Mock(art=lambda: art)
        return client, art

    def send(self, *files):
        uploads = [UploadFile(io.BytesIO(data), filename=name) for name, data in files]
        return asyncio.run(images_api.upload_phone_photos(uploads))

    def listed(self, folder=None):
        return images_api.list_images(folder)["images"]


class PngFiles(TempFolders):
    def test_a_transparent_png_works_like_a_jpeg(self):
        Image.new("RGBA", (40, 20), (0, 0, 0, 0)).save(self.images / "a.PNG")
        item = self.listed()[0]
        self.assertEqual((item["name"], item["width"], item["height"]), ("a.PNG", 40, 20))
        small = images_api.get_thumbnail("a.PNG", 200)
        pixel = Image.open(io.BytesIO(small.body)).getpixel((20, 10))
        self.assertTrue(all(c > 250 for c in pixel), pixel)
        self.assertEqual(images_api.get_full_image("a.PNG").media_type, "image/png")


    def test_a_16_bit_grey_png_keeps_its_grey(self):
        Image.new("I;16", (40, 20), 20000).save(self.images / "scan.png")
        small = Image.open(io.BytesIO(images_api.get_thumbnail("scan.png", 200).body))
        tv = Image.open(io.BytesIO(process_for_tv((self.images / "scan.png").read_bytes(), 0, 0)))
        for img in (small, tv):
            value = img.convert("L").getpixel((img.width // 2, img.height // 2))
            self.assertAlmostEqual(value, 78, delta=1)

    def test_the_original_in_the_preview_has_a_white_background(self):
        original = generate_preview(picture("PNG", mode="RGBA"), 0, 0)[0]
        self.assertGreater(Image.open(io.BytesIO(original)).getpixel((5, 5))[0], 250)


class SlowFolder(TempFolders):
    def test_no_file_is_read_in_the_thread_of_the_server(self):
        (self.images / "a.jpg").write_bytes(picture())
        self.connect()
        threads, resolve = [], local_images.resolve_image

        def slow(path):
            threads.append(threading.current_thread())
            return resolve(path)
        with mock.patch.object(tv_api, "resolve_image", slow):
            self.assertEqual(len(asyncio.run(tv_api.preview_processed(tv_api.PreviewRequest(paths=["a.jpg"])))["previews"]), 1)
            self.assertTrue(asyncio.run(tv_api.upload_artwork(tv_api.UploadRequest(paths=["a.jpg"])))["results"][0]["success"])
        self.assertEqual((len(threads), threading.main_thread() in threads), (2, False))
        # FastAPI runs a handler without "async" in a thread
        self.assertFalse(asyncio.iscoroutinefunction(collections_api.get_collection_items))

    def test_a_file_that_goes_away_during_the_list(self):
        for name in ("a.jpg", "b.jpg"):
            (self.images / name).write_bytes(picture())
        found = local_images.list_images()
        (self.images / "a.jpg").unlink()
        with mock.patch.object(local_images, "list_images", return_value=found):
            self.assertEqual([i["name"] for i in self.listed()], ["b.jpg"])


class DamagedCollections(TempFolders):
    def after_a_change(self, text):
        self.data.mkdir(exist_ok=True)
        collections.COLLECTIONS_FILE.write_text(text)
        collections.create_collection("new")
        self.assertEqual((self.data / "collections.damaged.json").read_text(), text)
        return [c.name for c in collections.load_collections().collections]

    def test_the_good_collections_stay(self):
        text = json.dumps({"collections": [{"id": "1", "name": "good", "items": [{"type": "local", "path": "a.jpg"}]},
                                           {"id": "2"}, 5]})
        self.assertEqual(self.after_a_change(text), ["good", "new"])

    def test_a_file_that_is_not_json_gets_a_copy(self):
        for text in ("{", "[]"):
            self.assertEqual(self.after_a_change(text), ["new"])

    def test_a_read_error_does_not_replace_the_file(self):
        collections.create_collection("good")
        with mock.patch.object(Path, "read_bytes", side_effect=OSError("busy")), self.assertRaises(OSError):
            collections.create_collection("new")
        self.assertEqual([c.name for c in collections.load_collections().collections], ["good"])


class LocalPaths(TempFolders):
    def test_a_path_cannot_leave_its_folder(self):
        sibling = self.images.parent / "images-private"
        sibling.mkdir()
        (sibling / "a.jpg").write_bytes(picture())
        (self.data).mkdir()
        (self.data / "tv_settings.json").write_text("{}")
        for path in ("../images-private/a.jpg", "From phone/../tv_settings.json", "From phone/../../images-private/a.jpg",
                     str(sibling / "a.jpg"), "a\0.jpg"):
            with self.subTest(path), self.assertRaises(HTTPException) as e:
                images_api.get_safe_path(path)
            self.assertEqual(e.exception.status_code, 403)

    def test_a_collection_does_not_show_files_from_other_folders(self):
        (self.images.parent / "secret.jpg").write_bytes(picture())
        c = collections.create_collection("c")
        collections.add_items_to_collection(c.id, [collections.CollectionItem(type="local", path="../secret.jpg")])
        result = collections_api.get_collection_items(c.id)
        self.assertEqual((result["items"], result["unavailable_count"]), ([], 1))


class PhonePhotos(TempFolders):
    def test_a_photo_is_upright_jpeg_and_behaves_like_a_local_image(self):
        result = self.send(("IMG 1.jpeg", sideways_jpeg()))
        self.assertEqual(result["failed"], [])
        item = result["images"][0]
        self.assertEqual((item["path"], item["name"], item["width"], item["height"], item["on_tv"]),
                         ("From phone/IMG 1.jpg", "IMG 1.jpg", 40, 60, False))
        self.assertEqual(self.listed(), [item])
        self.assertEqual(item["mtime"], (self.data / "From phone/IMG 1.jpg").stat().st_mtime)
        self.assertEqual(self.listed("From phone"), [item])
        self.assertEqual(images_api.list_folders()["folders"], ["From phone"])

        stored = Image.open(self.data / "From phone" / "IMG 1.jpg")
        self.assertEqual((stored.format, stored.size, dict(stored.getexif())), ("JPEG", (40, 60), {}))
        self.assertGreater(stored.getpixel((20, 10))[0], 200)
        self.assertEqual(images_api.get_thumbnail(item["path"], 200).media_type, "image/jpeg")
        self.assertTrue(images_api.get_full_image(item["path"]).body)
        previews = asyncio.run(tv_api.preview_processed(tv_api.PreviewRequest(paths=[item["path"]])))["previews"]
        self.assertEqual([p["name"] for p in previews], ["IMG 1.jpg"])

        c = collections.create_collection("c")
        collections.add_items_to_collection(c.id, [collections.CollectionItem(type="local", path=item["path"])])
        resolved = collections_api.get_collection_items(c.id)["items"][0]
        self.assertEqual((resolved["path"], resolved["width"], resolved["on_tv"]), (item["path"], 40, False))

    def test_the_photos_show_without_an_images_folder(self):
        self.send(("a.jpg", picture()))
        with mock.patch.object(local_images, "IMAGES_DIR", self.images / "missing"):
            self.assertEqual([i["path"] for i in self.listed()], ["From phone/a.jpg"])
            self.assertEqual(images_api.list_folders()["folders"], ["From phone"])

    def test_the_folder_is_empty_before_the_first_photo(self):
        self.assertEqual(self.listed("From phone"), [])

    def test_the_cache_cleanup_keeps_the_thumbnails(self):
        self.send(("a.jpg", picture()))
        path = local_images.resolve_image("From phone/a.jpg")
        thumbnails.generate_thumbnail(path)
        thumbnails.cleanup_orphaned_thumbnails()
        self.assertTrue(thumbnails.get_cache_path(str(path)).exists())

    def test_an_equal_name_gets_a_number(self):
        result = self.send(("image.jpg", picture()), ("image.png", picture("PNG")), ("image.jpg", picture()))
        self.assertEqual([i["name"] for i in result["images"]], ["image.jpg", "image (2).jpg", "image (3).jpg"])

    def test_a_name_cannot_leave_the_folder(self):
        names = ["../../evil.jpg", "..\\..\\evil2.jpg", "/etc/evil3.jpg", "..", "", ".hidden.jpg", "a\0b\n.jpg", "\u010d" * 300 + ".jpg"]
        result = self.send(*((n, picture()) for n in names))
        self.assertEqual(result["failed"], [])
        self.assertEqual([i["name"] for i in result["images"]],
                         ["evil.jpg", "evil2.jpg", "evil3.jpg", "photo.jpg", "photo (2).jpg", "hidden.jpg", "ab.jpg", "\u010d" * 100 + ".jpg"])
        self.assertEqual(len(list((self.data / "From phone").iterdir())), len(names))
        self.assertEqual([p.name for p in self.data.iterdir()], ["From phone"])

    def test_transparent_png_gets_a_white_background(self):
        self.send(("t.png", picture("PNG", mode="RGBA")))
        self.assertGreater(Image.open(self.data / "From phone" / "t.jpg").getpixel((5, 5))[0], 250)

    def test_a_bad_file_does_not_stop_the_others(self):
        with mock.patch.object(local_images, "MAX_PHOTO_BYTES", 5000):
            result = self.send(("note.jpg", b"text"), ("anim.gif", picture("GIF")), ("cut.jpg", picture(size=(300, 300))[:700]),
                               ("big.jpg", b"x" * 5001), ("good.jpg", picture()))
        self.assertEqual([i["name"] for i in result["images"]], ["good.jpg"])
        self.assertEqual([f["name"] for f in result["failed"]], ["note.jpg", "anim.gif", "cut.jpg", "big.jpg"])
        self.assertIn("JPEG and PNG", result["failed"][0]["error"])
        self.assertIn("too large", result["failed"][3]["error"])

    def test_a_disk_error_is_a_failed_photo(self):
        with mock.patch("src.services.data_store.os.replace", side_effect=OSError("disk full")):
            result = self.send(("a.jpg", picture()))
        self.assertEqual((result["images"], result["failed"][0]["name"]), ([], "a.jpg"))
        self.assertEqual(list((self.data / "From phone").iterdir()), [])


class SentToTheTv(TempFolders):
    def upload(self, path, display=False):
        with mock.patch.object(tv_api, "process_for_tv", side_effect=lambda data, *a: data):
            return asyncio.run(tv_api.upload_artwork(tv_api.UploadRequest(paths=[path], display=display)))["results"][0]

    def artwork(self):
        return {a["content_id"]: a["name"] for a in asyncio.run(tv_api.list_artwork())["artwork"]}

    def marks(self):
        return {i["path"]: i["on_tv"] for i in self.listed()}

    def test_name_and_mark_follow_the_life_of_a_picture(self):
        (self.images / "sea.jpg").write_bytes(picture())
        (self.images / "hill.jpg").write_bytes(picture())
        client, art = self.connect()
        self.assertTrue(self.upload("sea.jpg")["success"])
        self.assertEqual(self.marks(), {"sea.jpg": True, "hill.jpg": False})
        entry = json.loads(tv_uploads.UPLOADS_FILE.read_text())["uploads"][0]
        self.assertEqual({k: entry[k] for k in ("content_id", "name", "source", "source_key")},
                         {"content_id": "MY_F0001", "name": "sea.jpg", "source": "local", "source_key": "sea.jpg"})
        self.assertTrue(entry["time"])

        art.on_tv = ["MY_F0001", "SAM-1"]
        self.assertEqual(self.artwork(), {"MY_F0001": "sea.jpg", "SAM-1": None})

        # The mark stays after a restart, before the TV answers
        self.connect()
        self.assertTrue(self.marks()["sea.jpg"])

        # Removed on the TV itself: no mark, but the entry stays
        art = self.connect()[1]
        self.artwork()
        self.assertFalse(self.marks()["sea.jpg"])
        art.on_tv = ["MY_F0001"]
        self.assertEqual(self.artwork(), {"MY_F0001": "sea.jpg"})

        asyncio.run(tv_api.delete_artwork("MY_F0001"))
        self.assertFalse(self.marks()["sea.jpg"])
        self.assertEqual(json.loads(tv_uploads.UPLOADS_FILE.read_text())["uploads"], [])

    def test_a_picture_that_the_tv_does_not_show_is_still_known(self):
        (self.images / "sea.jpg").write_bytes(picture())
        client, art = self.connect()
        art.select_image = mock.Mock(side_effect=RuntimeError("busy"))
        self.assertFalse(self.upload("sea.jpg", display=True)["success"])
        self.assertTrue(self.marks()["sea.jpg"])

    def test_the_result_says_if_the_app_can_send_it_again(self):
        (self.images / "sea.jpg").write_bytes(picture())
        self.connect(ArtTimeoutError("no answer"))
        self.assertIs(self.upload("sea.jpg")["retry"], True)
        self.connect(None)
        result = self.upload("sea.jpg")
        self.assertIs(result["retry"], False)
        self.assertIn("did not confirm", result["error"])

        museum = mock.Mock()
        museum.get_object.return_value = met_object(7)
        museum.fetch_image.side_effect = OSError("slow")
        with mock.patch.object(met_api, "get_met_client", return_value=museum):
            r = asyncio.run(met_api.upload_met_artwork(met_api.MetUploadRequest(object_ids=[7])))["results"][0]
        self.assertEqual((r["success"], r["retry"]), (False, True))

    def test_the_marks_belong_to_one_tv(self):
        (self.images / "sea.jpg").write_bytes(picture())
        self.connect()
        self.upload("sea.jpg")
        art = self.connect(ip="192.0.2.2")[1]
        art.on_tv = ["MY_F0001"]
        self.assertEqual(self.artwork(), {"MY_F0001": None})
        self.assertFalse(self.marks()["sea.jpg"])

    def test_museum_pictures(self):
        self.connect()
        obj = {**met_object(7), "title": "Wheat"}
        museum = mock.Mock()
        museum.get_object.return_value = obj
        museum.fetch_image.return_value = picture()
        museum.search = mock.AsyncMock(side_effect=lambda **k: {"objects": [{"object_id": 7}, {"object_id": 8}]})
        with mock.patch.object(met_api, "get_met_client", return_value=museum), \
                mock.patch.object(collections_api, "get_met_client", return_value=museum):
            r = asyncio.run(met_api.upload_met_artwork(met_api.MetUploadRequest(object_ids=[7])))["results"][0]
            self.assertEqual((r["success"], r["content_id"]), (True, "MY_F0001"))
            for found in (asyncio.run(met_api.get_highlights()), asyncio.run(met_api.search_objects())):
                self.assertEqual([o["on_tv"] for o in found["objects"]], [True, False])
            c = collections.create_collection("c")
            collections.add_items_to_collection(c.id, [collections.CollectionItem(type="met", object_id=7)])
            self.assertTrue(collections_api.get_collection_items(c.id)["items"][0]["on_tv"])
        self.assertEqual(tv_uploads.names("192.0.2.1"), {"MY_F0001": "Wheat"})

    def test_a_bad_file_or_disk_does_not_stop_the_app(self):
        (self.images / "sea.jpg").write_bytes(picture())
        self.connect()
        self.data.mkdir()
        for text in ("{", "[]", "null", '{"uploads": 5, "on_tv": []}', '{"uploads": [1, {"tv": "192.0.2.1"}], "on_tv": {"192.0.2.1": 4}}',
                     '{"uploads": [{"tv": "192.0.2.1", "content_id": []}]}'):
            with self.subTest(text):
                tv_uploads.UPLOADS_FILE.write_text(text)
                self.assertFalse(self.marks()["sea.jpg"])
                self.assertTrue(self.upload("sea.jpg")["success"])
                self.assertTrue(self.marks()["sea.jpg"])
        with mock.patch.object(tv_uploads, "write_json", side_effect=OSError("read-only")):
            self.assertTrue(self.upload("sea.jpg")["success"])


class Backfill(TempFolders):
    def setUp(self):
        super().setUp()
        (self.images / "sub").mkdir()
        for name, box in (("left.jpg", (0, 0, 300, 400)), ("sub/right.png", (300, 0, 600, 400)), ("flat.jpg", (0, 0, 1, 1))):
            img = Image.new("RGB", (600, 400), (120, 120, 120))
            img.paste((10, 10, 10), box)
            img.save(self.images / name)
        (self.images / "broken.jpg").write_bytes(b"x")
        unknown = io.BytesIO()
        Image.new("RGB", (320, 180)).save(unknown, "JPEG")
        thumbs = {"MY_F0001": process_for_tv((self.images / "left.jpg").read_bytes(), 0, 10),
                  "MY_F0002": process_for_tv((self.images / "sub/right.png").read_bytes(), 5, 10),
                  "MY_F0003": unknown.getvalue()}
        self.client, art = self.connect()
        art.on_tv = [*thumbs, "MY_F0004", "SAM-1"]
        self.client.get_thumbnail = thumbs.__getitem__
        tv_uploads.add(self.client.ip, "MY_F0004", tv_uploads.Origin("known", "met", "4"))
        self.expected = {"MY_F0001": "left.jpg", "MY_F0002": "sub/right.png"}

    def run_it(self, **kwargs):
        with mock.patch("builtins.print"):
            return backfill_uploads.backfill(self.client, **kwargs)

    def test_a_dry_run_stores_no_match(self):
        self.assertEqual(self.run_it(), self.expected)
        self.assertEqual(tv_uploads.names(self.client.ip), {"MY_F0004": "known"})

    def test_apply_gives_names_and_marks(self):
        self.assertEqual(self.run_it(apply=True), self.expected)
        self.assertEqual(tv_uploads.names(self.client.ip),
                         {"MY_F0004": "known", "MY_F0001": "left.jpg", "MY_F0002": "right.png"})
        self.assertEqual({i["path"] for i in self.listed() if i["on_tv"]}, {"left.jpg", "sub/right.png"})
        self.assertEqual(self.run_it(apply=True), {})

    def test_the_command_is_a_dry_run_without_apply(self):
        for args, apply in ((["x"], False), (["x", "--apply"], True)):
            with mock.patch.object(backfill_uploads.sys, "argv", args), \
                    mock.patch.object(TVClient, "initialize_from_settings", return_value=self.client), \
                    mock.patch.object(backfill_uploads, "backfill") as run:
                backfill_uploads.main()
            run.assert_called_once_with(self.client, apply=apply)


class Delivery(unittest.TestCase):
    def test_health_does_not_need_a_tv(self):
        with mock.patch("src.services.tv_client.SamsungTVWS", side_effect=AssertionError("call to the TV")):
            self.assertEqual(asyncio.run(main.health()), {"status": "ok"})

    def test_only_files_of_the_build_are_served(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "static"
            (root / "assets").mkdir(parents=True)
            for name in ("index.html", "manifest.webmanifest", "icon-192.png"):
                (root / name).write_text("x")
            (Path(d) / "secret").write_text("x")
            (Path(d) / "static-old").mkdir()
            (Path(d) / "static-old" / "a").write_text("x")
            for path in ("../secret", "../static-old/a", str(Path(d) / "secret"), "assets", "", "tv", "a\0"):
                with self.subTest(path):
                    self.assertEqual(main.spa_file(root, path), root / "index.html")
            for name, media_type in (("manifest.webmanifest", "application/manifest+json"), ("icon-192.png", "image/png")):
                self.assertEqual(main.FileResponse(main.spa_file(root, name)).media_type, media_type)


if __name__ == "__main__":
    unittest.main()
