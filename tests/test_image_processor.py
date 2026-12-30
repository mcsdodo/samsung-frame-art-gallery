import unittest
import io
from PIL import Image
from pydantic import ValidationError

from src.services.image_processor import (
    _crop_image,
    _add_matte,
    _add_even_matte,
    _reframe_image,
    get_even_matte_target_ratio,
    process_for_tv,
    generate_preview,
    TARGET_RATIO,
)
from src.api.tv import PreviewRequest, UploadRequest
from src.api.met import MetPreviewRequest, MetUploadRequest


class TestImageProcessorBounds(unittest.TestCase):
    def setUp(self):
        # Create a test image: 1000x800 RGB
        self.img = Image.new("RGB", (1000, 800), color="blue")
        buf = io.BytesIO()
        self.img.save(buf, format="JPEG")
        self.img_bytes = buf.getvalue()

        # RGBA test image
        self.rgba_img = Image.new("RGBA", (1000, 800), color=(0, 255, 0, 128))
        rgba_buf = io.BytesIO()
        self.rgba_img.save(rgba_buf, format="PNG")
        self.rgba_bytes = rgba_buf.getvalue()

    def test_crop_image_zero_percent(self):
        cropped = _crop_image(self.img, 0)
        self.assertEqual(cropped.size, (1000, 800))

    def test_crop_image_normal_percent(self):
        cropped = _crop_image(self.img, 25)
        # 25% from each edge: width = 1000 - 250*2 = 500, height = 800 - 200*2 = 400
        self.assertEqual(cropped.size, (500, 400))

    def test_crop_image_clamping_at_or_above_50_percent(self):
        # 50% or above previously collapsed the image to 0x0
        # Now it is clamped to 49%
        cropped_50 = _crop_image(self.img, 50)
        self.assertGreater(cropped_50.size[0], 0)
        self.assertGreater(cropped_50.size[1], 0)

        cropped_80 = _crop_image(self.img, 80)
        self.assertEqual(cropped_50.size, cropped_80.size)

    def test_crop_image_negative_percent(self):
        cropped_neg = _crop_image(self.img, -10)
        self.assertEqual(cropped_neg.size, (1000, 800))

    def test_add_matte_negative_percent(self):
        # Negative matte percent should clamp to 0 and not fail
        matted = _add_matte(self.img, -5)
        w, h = matted.size
        self.assertAlmostEqual(w / h, TARGET_RATIO, places=2)

    def test_add_matte_standard(self):
        matted = _add_matte(self.img, 10)
        w, h = matted.size
        self.assertAlmostEqual(w / h, TARGET_RATIO, places=2)

    def test_process_for_tv_output_format_and_ratio(self):
        data = process_for_tv(self.img_bytes, crop_percent=10, matte_percent=10)
        out_img = Image.open(io.BytesIO(data))
        self.assertEqual(out_img.format, "PNG")
        self.assertAlmostEqual(out_img.width / out_img.height, TARGET_RATIO, places=2)

    def test_process_for_tv_rgba_conversion(self):
        # RGBA should be converted to RGB with white matte without crash
        data = process_for_tv(self.rgba_bytes, crop_percent=0, matte_percent=10)
        out_img = Image.open(io.BytesIO(data))
        self.assertEqual(out_img.format, "PNG")
        self.assertAlmostEqual(out_img.width / out_img.height, TARGET_RATIO, places=2)

    def test_process_for_tv_with_reframe(self):
        data = process_for_tv(self.img_bytes, reframe_enabled=True, reframe_offset_x=0.5, reframe_offset_y=0.5)
        out_img = Image.open(io.BytesIO(data))
        self.assertEqual(out_img.format, "PNG")
        self.assertAlmostEqual(out_img.width / out_img.height, TARGET_RATIO, places=2)

    def test_reframe_image_zoom_and_pan(self):
        base = _reframe_image(self.img, offset_x=0.5, offset_y=0.5, zoom=1.0)
        zoomed = _reframe_image(self.img, offset_x=0.5, offset_y=0.5, zoom=2.0)
        self.assertAlmostEqual(zoomed.width, base.width / 2, delta=1)
        self.assertAlmostEqual(zoomed.height, base.height / 2, delta=1)
        self.assertAlmostEqual(zoomed.width / zoomed.height, TARGET_RATIO, places=2)

        # Clamping out-of-range zoom values
        clamped_low = _reframe_image(self.img, zoom=0.2)
        self.assertEqual(clamped_low.size, base.size)
        clamped_high = _reframe_image(self.img, zoom=10.0)
        max_zoom = _reframe_image(self.img, zoom=3.0)
        self.assertEqual(clamped_high.size, max_zoom.size)

    def test_even_matte_equal_borders_and_16_9_canvas(self):
        # Solid blue 1000x800 (5:4) image -> even_matte=True with 10% matte
        data = process_for_tv(self.img_bytes, crop_percent=0, matte_percent=10, even_matte=True)
        out_img = Image.open(io.BytesIO(data))
        w, h = out_img.size
        self.assertAlmostEqual(w / h, TARGET_RATIO, places=2)

        # Measure white border thickness from all 4 edges toward center
        def is_white(px):
            return px[0] > 240 and px[1] > 240 and px[2] > 240

        cx, cy = w // 2, h // 2
        left_b = next(x for x in range(w) if not is_white(out_img.getpixel((x, cy))))
        right_b = next(x for x in range(w) if not is_white(out_img.getpixel((w - 1 - x, cy))))
        top_b = next(y for y in range(h) if not is_white(out_img.getpixel((cx, y))))
        bottom_b = next(y for y in range(h) if not is_white(out_img.getpixel((cx, h - 1 - y))))

        self.assertGreater(left_b, 0)
        self.assertEqual(left_b, right_b)
        self.assertEqual(top_b, bottom_b)
        self.assertEqual(left_b, top_b)

    def test_reframe_with_zoom_and_even_matte(self):
        data = process_for_tv(
            self.img_bytes,
            matte_percent=8,
            reframe_enabled=True,
            reframe_offset_x=0.25,
            reframe_offset_y=0.75,
            reframe_zoom=1.5,
            even_matte=True
        )
        out_img = Image.open(io.BytesIO(data))
        self.assertAlmostEqual(out_img.width / out_img.height, TARGET_RATIO, places=2)
        # Corners must be white matte
        self.assertEqual(out_img.getpixel((0, 0)), (255, 255, 255))

    def test_generate_preview(self):
        orig_bytes, proc_bytes = generate_preview(self.img_bytes, crop_percent=15, matte_percent=5)
        orig_img = Image.open(io.BytesIO(orig_bytes))
        proc_img = Image.open(io.BytesIO(proc_bytes))
        self.assertEqual(orig_img.format, "JPEG")
        self.assertEqual(proc_img.format, "JPEG")
        self.assertAlmostEqual(proc_img.width / proc_img.height, TARGET_RATIO, places=1)


class TestRequestValidationBounds(unittest.TestCase):
    def test_tv_preview_request_crop_percent_validation(self):
        # Valid
        req = PreviewRequest(paths=["foo.jpg"], crop_percent=20, matte_percent=10)
        self.assertEqual(req.crop_percent, 20)

        # > 49 should fail
        with self.assertRaises(ValidationError):
            PreviewRequest(paths=["foo.jpg"], crop_percent=50)

        # < 0 should fail
        with self.assertRaises(ValidationError):
            PreviewRequest(paths=["foo.jpg"], crop_percent=-1)

        # negative matte should fail
        with self.assertRaises(ValidationError):
            PreviewRequest(paths=["foo.jpg"], matte_percent=-1)

    def test_tv_upload_request_validation(self):
        with self.assertRaises(ValidationError):
            UploadRequest(paths=["foo.jpg"], crop_percent=50)

    def test_met_preview_request_validation(self):
        with self.assertRaises(ValidationError):
            MetPreviewRequest(object_ids=[123], crop_percent=60)
        with self.assertRaises(ValidationError):
            MetPreviewRequest(object_ids=[123], matte_percent=-5)

    def test_met_upload_request_validation(self):
        with self.assertRaises(ValidationError):
            MetUploadRequest(object_ids=[123], crop_percent=50)

        req = MetUploadRequest(
            object_ids=[123],
            crop_percent=0,
            matte_percent=10,
            reframe_enabled=True,
            reframe_offsets={"123": {"x": 0.4, "y": 0.6, "zoom": 1.8}},
            even_matte=True
        )
        self.assertTrue(req.reframe_enabled)
        self.assertTrue(req.even_matte)
        self.assertEqual(req.reframe_offsets["123"]["zoom"], 1.8)


if __name__ == "__main__":
    unittest.main()
