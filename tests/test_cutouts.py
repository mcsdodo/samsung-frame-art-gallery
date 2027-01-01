"""Tests of the cutout: its geometry, the image for the TV, and the two upload endpoints."""
import io
import json
import struct
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from PIL import Image, ImageCms, ImageOps, JpegImagePlugin

from tests.test_backend import TempFolders, sideways_jpeg
from tests.test_museums import request
from src.services import image_processor, thumbnails
from src.services.image_processor import Cutout, process_for_tv

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "cutouts.json").read_text())
RED, GREEN, BLUE, WHITE = (255, 0, 0), (0, 128, 0), (0, 0, 255), (255, 255, 255)


def saved(img, fmt="JPEG", **kwargs):
    out = io.BytesIO()
    img.save(out, fmt, **({"quality": 95} if fmt != "PNG" else {}), **kwargs)
    return out.getvalue()


def four_colours(size=(640, 360)):
    """Red, green / blue, black: each corner is different."""
    w, h = size
    img = Image.new("RGB", size)
    for colour, at in ((RED, (0, 0)), (GREEN, (w // 2, 0)), (BLUE, (0, h // 2))):
        img.paste(colour, (*at, at[0] + w // 2, at[1] + h // 2))
    return img


def wide_gamut_profile():
    """sRGB with red and green exchanged: a wrong handling of the profile is easy to see."""
    data = bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    count = struct.unpack(">I", data[128:132])[0]
    for i in range(count):
        at = 132 + 12 * i
        data[at:at + 4] = {b"rXYZ": b"gXYZ", b"gXYZ": b"rXYZ", b"desc": b"dXsc"}.get(bytes(data[at:at + 4]), data[at:at + 4])
    return bytes(data)


def linear_grey_profile():
    """A grey profile with the gamma 1: the value 64 is as bright as 137 in sRGB."""
    text = b"Linear grey\0"
    tags = {
        b"desc": b"desc" + bytes(4) + struct.pack(">I", len(text)) + text + bytes(78),
        b"wtpt": b"XYZ " + bytes(4) + struct.pack(">3i", 63190, 65536, 54061),
        b"kTRC": b"curv" + bytes(4) + struct.pack(">IH", 1, 256) + bytes(2),
    }
    table, body = struct.pack(">I", len(tags)), b""
    for name, data in tags.items():
        data += bytes(-len(data) % 4)
        table += name + struct.pack(">II", 128 + 4 + 12 * len(tags) + len(body), len(data))
        body += data
    header = struct.pack(">I4s4s4s4s4s12x4s28x3i48x", 128 + len(table) + len(body), bytes(4), b"\2\x10\0\0", b"mntr",
                         b"GRAY", b"XYZ ", b"acsp", 63190, 65536, 54061)
    return header + table + body


class CutoutTest(unittest.TestCase):
    def tv(self, data, cutout=None, **kwargs):
        img = Image.open(io.BytesIO(process_for_tv(data, cutout and Cutout(*cutout), **kwargs).data))
        self.assertEqual((img.format, img.mode), ("JPEG", "RGB"))
        self.assertEqual(img.width * 9, img.height * 16)
        self.assertEqual(JpegImagePlugin.get_sampling(img), 0)  # all colour pixels
        return img

    def assertColour(self, img, at, colour, delta=6):
        pixel = img.getpixel((int(at[0] * (img.width - 1)), int(at[1] * (img.height - 1))))
        self.assertTrue(all(abs(a - b) <= delta for a, b in zip(pixel, colour)), f"{pixel} is not {colour} at {at}")

    def assertCorners(self, img, delta=6):
        for at, colour in zip(((.1, .1), (.9, .1), (.1, .9), (.9, .9)), (RED, GREEN, BLUE, (0, 0, 0))):
            self.assertColour(img, at, colour, delta)


class Geometry(CutoutTest):
    def assertCutout(self, got, expected):
        for name in "xyw":
            self.assertAlmostEqual(getattr(got, name), expected[name], delta=1e-6)

    def test_the_modes(self):
        for case in FIXTURES["pictures"]:
            with self.subTest(case["name"]):
                size = case["width"], case["height"]
                self.assertCutout(image_processor.fill_cutout(*size), case["fill"])
                self.assertCutout(image_processor.border_cutout(*size, 0), case["whole"])
                self.assertCutout(image_processor.border_cutout(*size, 10), case["border"])
                self.assertCutout(image_processor.start_cutout(*size), case[case["start"]])
                for sent, limit in ((1e-3, "min_w"), (200, "max_w")):
                    self.assertAlmostEqual(
                        image_processor.limit_cutout(Cutout(0, 0, sent), *size).w, case[limit], delta=1e-6)

    def test_the_boxes(self):
        for case in FIXTURES["renders"]:
            with self.subTest(case["name"]):
                size = case["width"], case["height"]
                used = image_processor.limit_cutout(Cutout(**case["cutout"]), *size)
                self.assertCutout(used, case.get("used", case["cutout"]))
                output, place, source = image_processor.placement(used, *size)
                self.assertEqual(list(output), case["output"])
                for got, expected in zip((*place, *source), case["picture"] + case["source"]):
                    self.assertAlmostEqual(got, expected, delta=1)

    def test_the_offsets_of_an_old_request(self):
        for case in FIXTURES["old_offsets"]:
            offset = case["offset"]
            self.assertCutout(
                image_processor.fill_cutout(case["width"], case["height"], offset["x"], offset["y"]), case["cutout"])


class TvImage(CutoutTest):
    def test_pixels_of_the_fixture(self):
        """A dark picture on white. The edges must be where the fixture says, and sharp."""
        for case in FIXTURES["renders"]:
            if case["width"] * case["height"] > 7e6 and "fill" not in case["name"] and "edge" not in case["name"]:
                continue
            with self.subTest(case["name"]):
                data = saved(Image.new("RGB", (case["width"], case["height"]), (20, 20, 20)))
                result = process_for_tv(data, Cutout(**case["cutout"]))
                self.assertEqual(result.low_res, case["low_res"])
                img = Image.open(io.BytesIO(result.data)).convert("L")
                self.assertEqual(list(img.size), case["output"])
                box = img.point(lambda v: 255 * (v < 128)).getbbox()
                for got, expected in zip(box, case["picture"]):
                    self.assertAlmostEqual(got, expected, delta=1)
                inside = img.crop((box[0] + 1, box[1] + 1, box[2] - 1, box[3] - 1))
                self.assertLess(inside.getextrema()[1], 40)

    def test_no_line_at_an_edge_from_the_rounded_size_of_a_thumbnail(self):
        for width, height in ((3000, 1688), (3000, 1687), (2999, 1690), (1688, 949), (4001, 2251), (1920, 1080)):
            data = saved(Image.new("RGB", (width, height), (20, 20, 20)))
            thumb = Image.new("RGB", (width, height))
            thumb.thumbnail((200, 200))
            for make in (image_processor.fill_cutout, lambda w, h: image_processor.border_cutout(w, h, 0)):
                img = self.tv(data, make(*thumb.size)).convert("L")
                with self.subTest((width, height, thumb.size)):
                    for edge in ((0, 0, img.width, 1), (0, img.height - 1, img.width, img.height),
                                 (0, 0, 1, img.height), (img.width - 1, 0, img.width, img.height)):
                        self.assertLess(img.crop(edge).getextrema()[1], 40)

    def test_each_orientation(self):
        """The picture moves past the left and the bottom edge, so that no orientation looks like another one."""
        upright = four_colours((800, 600))
        undo = {1: None, 2: 0, 3: 3, 4: 1, 5: 5, 6: 2, 7: 6, 8: 4}  # the methods of transpose()
        for orientation, method in undo.items():
            stored = upright if method is None else upright.transpose(Image.Transpose(method))
            exif = Image.Exif()
            exif[0x0112] = orientation
            data = saved(stored, exif=exif, subsampling=0)
            with self.subTest(orientation):
                with Image.open(io.BytesIO(data)) as check:
                    self.assertEqual(ImageOps.exif_transpose(check).size, (800, 600))
                img = self.tv(data, (-0.25, 0.5, 1))
                self.assertFalse(img.getexif())
                # Cutout: x from -200 to 600, y from 300 to 750 of the picture
                for at, colour in (((.1, .1), WHITE), ((.3, .1), BLUE), ((.7, .1), BLUE), ((.8, .1), (0, 0, 0)),
                                   ((.3, .6), BLUE), ((.3, .75), WHITE)):
                    self.assertColour(img, at, colour)

    def test_a_phone_photo_is_upright(self):
        img = self.tv(sideways_jpeg())
        self.assertColour(img, (.5, .3), RED, 10)
        self.assertColour(img, (.5, .7), BLUE, 10)

    def test_a_large_jpeg_is_decoded_smaller(self):
        data = saved(four_colours((9600, 5400)))
        sizes, resize = [], Image.Image.resize

        def spy(img, *args, **kwargs):
            sizes.append(img.size)
            return resize(img, *args, **kwargs)
        with mock.patch.object(Image.Image, "resize", spy):
            self.assertCorners(self.tv(data))
            self.assertEqual(self.tv(data, (0.3, 0.3, 0.3)).size, (2880, 1620))  # needs all pixels
        self.assertEqual(sizes, [(4800, 2700), (9600, 5400)])

    def test_a_large_photo_of_a_phone(self):
        """On its side, with a second picture in the file, decoded smaller, and past two edges."""
        upright = four_colours((3000, 4000))
        for orientation, method in ((6, Image.Transpose.ROTATE_90), (7, Image.Transpose.TRANSVERSE),
                                    (8, Image.Transpose.ROTATE_270), (5, Image.Transpose.TRANSPOSE)):
            exif = Image.Exif()
            exif[0x0112] = orientation
            data = saved(upright.transpose(method), "MPO", save_all=True, append_images=[Image.new("RGB", (64, 64))], exif=exif)
            sizes, resize = [], Image.Image.resize

            def spy(img, *args, **kwargs):
                sizes.append(img.size)
                return resize(img, *args, **kwargs)
            with self.subTest(orientation), mock.patch.object(Image.Image, "resize", spy):
                # The cutout is 9000 x 5062.5: from -1500 to 7500, and from 1000 to 6062
                img = self.tv(data, (-0.5, 0.25, 3))
                self.assertEqual(sizes, [(2000, 1500)])
                box = img.convert("L").point(lambda v: 255 * (v < 200)).getbbox()
                for got, expected in zip(box, (640, 0, 1920, 1280)):
                    self.assertAlmostEqual(got, expected, delta=1)
                for at, colour in (((.1, .1), WHITE), ((.2, .1), RED), ((.45, .1), GREEN), ((.2, .5), BLUE),
                                   ((.45, .5), (0, 0, 0)), ((.55, .1), WHITE), ((.3, .7), WHITE)):
                    self.assertColour(img, at, colour)

    def test_a_picture_with_too_many_pixels_is_an_error(self):
        with mock.patch.object(Image, "MAX_IMAGE_PIXELS", 100), self.assertRaises(Image.DecompressionBombError):
            process_for_tv(saved(four_colours()))

    def test_file_formats(self):
        rgb = four_colours()
        alpha = rgb.convert("RGBA")
        alpha.paste((0, 0, 0, 0), (320, 180, 640, 360))
        palette = rgb.quantize(8)
        clear = palette.getpixel((600, 300))
        cases = {
            "CMYK": (saved(rgb.convert("CMYK")), (0, 0, 0)),
            "MPO": (saved(rgb, "MPO", save_all=True, append_images=[Image.new("RGB", (640, 360), "white")]), (0, 0, 0)),
            "progressive": (saved(rgb, progressive=True), (0, 0, 0)),
            "RGBA": (saved(alpha, "PNG"), WHITE),
            "palette": (saved(palette, "PNG"), (0, 0, 0)),
            "palette with a transparent colour": (saved(palette, "PNG", transparency=clear), WHITE),
            "RGB with a transparent colour": (saved(rgb, "PNG", transparency=(0, 0, 0)), WHITE),
        }
        for name, (data, last) in cases.items():
            with self.subTest(name):
                img = self.tv(data)
                for at, colour in zip(((.1, .1), (.9, .1), (.1, .9), (.9, .9)), (RED, GREEN, BLUE, last)):
                    self.assertColour(img, at, colour, 8)

    def test_grey_pictures(self):
        ramp = Image.linear_gradient("L").resize((640, 360))
        for name, img, value in (("L", ramp, 128), ("1", Image.new("1", (640, 360), 1), 255),
                                 ("16 bit", Image.new("I;16", (640, 360), 128 * 257), 128),
                                 ("LA", Image.merge("LA", (ramp, Image.new("L", ramp.size, 0))), 255)):
            with self.subTest(name):
                self.assertColour(self.tv(saved(img, "PNG")), (.5, .5), (value,) * 3, 3)

    def test_colour_profiles(self):
        swapped = wide_gamut_profile()
        img = Image.new("RGB", (640, 360), (250, 20, 20))
        for name, data, colour in (
            ("other colours", saved(img, icc_profile=swapped), (0, 255, 0)),
            ("other colours, PNG", saved(img, "PNG", icc_profile=swapped), (0, 255, 0)),
            ("sRGB", saved(img, icc_profile=ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()), (250, 20, 20)),
            ("no profile", saved(img), (250, 20, 20)),
            ("broken", saved(img, icc_profile=b"x" * 200), (250, 20, 20)),
            ("for RGB in a grey picture", saved(img.convert("L"), icc_profile=swapped), (89, 89, 89)),
        ):
            with self.subTest(name):
                tv = self.tv(data)
                pixel = tv.getpixel((300, 200))
                self.assertTrue(all(abs(a - b) < 40 for a, b in zip(pixel, colour)), pixel)
                self.assertNotIn("icc_profile", tv.info)

    def test_a_grey_profile(self):
        grey = Image.new("L", (640, 360), 64)
        solid, clear = (Image.merge("LA", (grey, Image.new("L", grey.size, alpha))) for alpha in (255, 0))
        for name, img, options, value in (
            ("L", grey, {}, 137), ("LA", solid, {}, 137), ("LA, not visible", clear, {}, 255),
            ("L with a transparent value", grey, {"transparency": 10}, 137),
            ("16 bit", Image.new("I;16", grey.size, 64 * 257), {}, 137),
        ):
            with self.subTest(name):
                data = saved(img, "PNG", icc_profile=linear_grey_profile(), **options)
                self.assertColour(self.tv(data), (.5, .5), (value,) * 3, 2)

    def test_the_thumbnail_has_the_colours_of_the_tv(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.jpg"
            path.write_bytes(saved(Image.new("RGB", (640, 360), (250, 20, 20)), icc_profile=wide_gamut_profile()))
            thumb = Image.open(io.BytesIO(thumbnails.generate_thumbnail(path)))
            tv = self.tv(path.read_bytes()).getpixel((300, 200))
            self.assertTrue(all(abs(a - b) < 5 for a, b in zip(thumb.getpixel((90, 50)), tv)))

    def test_broken_files_are_errors(self):
        whole = saved(Image.effect_noise((2000, 1500), 60).convert("RGB"))
        for data in (b"", b"text", whole[:len(whole) // 2], saved(four_colours(), "PNG")[:400]):
            with self.assertRaises(OSError):
                process_for_tv(data)

    def test_a_cutout_outside_the_picture_is_an_error(self):
        for x, y in ((1.01, 0), (-1.01, 0), (0, 1.01), (0, -1.01)):
            with self.assertRaisesRegex(ValueError, "does not show"):
                process_for_tv(saved(four_colours()), Cutout(x, y, 1))

    def test_very_small_pictures(self):
        for size in ((1, 1), (3, 2), (1, 500), (500, 1)):
            self.assertGreaterEqual(self.tv(saved(Image.new("RGB", size))).width, 16)


class UploadRoutes(TempFolders):
    """The two endpoints, from the request to the bytes that the TV gets."""

    def setUp(self):
        super().setUp()
        (self.images / "a.jpg").write_bytes(saved(four_colours((1280, 960))))
        (self.images / "big.jpg").write_bytes(saved(four_colours((2400, 3600))))
        self.art = self.connect()[1]

    def upload(self, body):
        status, answer = request("/api/tv/upload", body)
        return status, answer.get("results")

    def sent(self):
        images = [Image.open(io.BytesIO(data)) for data, file_type in self.art.received if file_type == "jpg"]
        self.assertEqual(len(images), len(self.art.received))
        self.assertEqual({img.format for img in images}, {"JPEG"})
        return images

    def test_the_answer_and_the_picture(self):
        items = [{"path": "a.jpg", "cutout": {"x": 0, "y": 0, "w": 0.5}}, {"path": "a.jpg", "cutout": None},
                 {"path": "big.jpg"}, {"path": "no.jpg"}, {"path": "a.jpg", "cutout": {"x": 5, "y": 0, "w": 1}}]
        status, results = self.upload({"items": items, "display": True})
        good = {"success": True, "result": {"content_id": "MY_F0001"}}
        self.assertEqual((status, results), (200, [
            {"path": "a.jpg", **good, "low_res": True}, {"path": "a.jpg", **good, "low_res": True},
            {"path": "big.jpg", **good, "low_res": False},
            {"path": "no.jpg", "success": False, "error": "File not found", "retry": False},
            {"path": "a.jpg", "success": False, "error": "The cutout does not show the picture", "retry": False}]))
        sent = self.sent()
        self.assertEqual([img.size for img in sent], [(640, 360), (1280, 720), (3840, 2160)])
        self.assertEqual([min(img.getpixel((2, 2))) > 250 for img in sent], [False, False, True])
        self.assertEqual(self.art.shown, ["MY_F0001"])

    def test_old_requests(self):
        old = {"paths": ["a.jpg"], "crop_percent": 5, "matte_percent": 10, "display": False}
        for extra, colour in (
            ({"reframe_enabled": False, "reframe_offsets": {"a.jpg": {"x": 0.5, "y": 1}}}, None),
            ({"reframe_enabled": True, "reframe_offsets": {"a.jpg": {"x": 0.5, "y": 1}}}, BLUE),
            ({"reframe_enabled": True, "reframe_offsets": {"a.jpg": {"x": 0.5, "y": 7}}}, BLUE),
            ({"reframe_enabled": True, "reframe_offsets": {"a.jpg": {"x": 0.5, "y": 0}}}, RED),
            ({"reframe_enabled": True, "reframe_offsets": {}}, None),
        ):
            with self.subTest(extra):
                self.art.received.clear()
                self.assertTrue(self.upload({**old, **extra})[1][0]["success"])
                img = self.sent()[0]
                self.assertEqual(img.size, (1280, 720))
                # The picture is red from 0 to 480, and the cutout is 720 high
                row = {None: 360, BLUE: 240, RED: 480}[colour]
                self.assertGreater(img.getpixel((100, row - 12))[0], 200)
                self.assertGreater(img.getpixel((100, row + 12))[2], 200)

    def test_wrong_requests(self):
        cutout = {"x": 0, "y": 0, "w": 1}
        bodies = [{}, {"display": True}, {"items": [], "paths": []}, {"items": [{}]}, {"items": [{"path": "a.jpg", "cutout": {"x": 0}}]}]
        bodies += [{"items": [{"path": "a.jpg", "cutout": {**cutout, key: value}}]} for key, values in (
            ("x", (float("nan"), float("inf"), "a", None, 101, -101)), ("y", (float("-inf"), 101)),
            ("w", (float("nan"), 0, -1, 0.0009, 201))) for value in values]
        for body in bodies:
            with self.subTest(body):
                self.assertEqual(self.upload(body)[0], 422)
                museum = json.loads(json.dumps(body).replace('"path": "a.jpg"', '"object_id": 1').replace("paths", "object_ids"))
                self.assertEqual(request("/api/museums/met/upload", museum)[0], 422)
        self.assertEqual(self.upload({"items": []}), (200, []))
        self.assertEqual(self.art.received, [])

    def test_the_settings(self):
        self.assertEqual(request("/api/tv/config"), (200, {"default_matte_percent": 10}))

    def test_two_pictures_in_work_for_all_requests_together(self):
        active, most, lock = [], [], threading.Lock()

        def process(*args):
            with lock:
                active.append(1)
                most.append(len(active))
            time.sleep(0.03)
            with lock:
                active.pop()
            return image_processor.TVImage(b"x", False)
        body = {"items": [{"path": "a.jpg"}] * 4}
        with mock.patch.object(image_processor, "process_for_tv", process), ThreadPoolExecutor(3) as devices:
            answers = list(devices.map(lambda _: self.upload(body)[1], range(3)))
        self.assertTrue(all(r["success"] for results in answers for r in results))
        self.assertEqual((len(most), max(most)), (12, 2))


if __name__ == "__main__":
    unittest.main()
