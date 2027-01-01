"""Makes the image for the TV: the part of a picture that a 16:9 cutout shows, on white."""
import io
import logging
import math
import os
from typing import NamedTuple, Optional

from PIL import Image, ImageCms

_LOGGER = logging.getLogger(__name__)

TV_WIDTH = 3840
RATIO = 16 / 9
MAX_BORDER_PERCENT = 30
DEFAULT_MATTE_PERCENT = min(MAX_BORDER_PERCENT, max(0, int(os.environ.get("DEFAULT_MATTE_PERCENT", "10"))))
LOW_RES_WIDTH = 1920  # the TV must enlarge a smaller cutout more than two times
THIN_LINE = 0.005  # of the frame. A white line that is not thicker comes from rounding

EXIF_ORIENTATION = 0x0112
TO_UPRIGHT = {
    2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180, 4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE, 6: Image.Transpose.ROTATE_270, 7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90
}


class Cutout(NamedTuple):
    """The TV frame on the upright picture. x and w are parts of the picture width, y of its height."""
    x: float
    y: float
    w: float


class TVImage(NamedTuple):
    data: bytes  # JPEG
    low_res: bool


# --- Geometry. tests/fixtures/cutouts.json has the correct results, also for the frontend -----------


def _cutout_height(width: int, height: int, w: float) -> float:
    return w * width / RATIO / height


def _centred(width: int, height: int, cutout_width: float) -> Cutout:
    w = cutout_width / width
    return Cutout((1 - w) / 2, (1 - _cutout_height(width, height, w)) / 2, w)


def fill_cutout(width: int, height: int, offset_x: float = 0.5, offset_y: float = 0.5) -> Cutout:
    """The largest cutout inside the picture. An offset of 0 is the left or top edge, 1 the other one."""
    w = min(width, height * RATIO) / width
    return Cutout((1 - w) * offset_x, (1 - _cutout_height(width, height, w)) * offset_y, w)


def border_cutout(width: int, height: int, percent: float = DEFAULT_MATTE_PERCENT) -> Cutout:
    """The whole picture with a border of a part of its longer side. 0 percent: no more than necessary."""
    border = 2 * max(width, height) * percent / 100
    return _centred(width, height, max(width + border, (height + border) * RATIO))


def start_cutout(width: int, height: int) -> Cutout:
    """The cutout of a picture that the user did not edit."""
    return fill_cutout(width, height) if width >= height else border_cutout(width, height)


def limit_cutout(cutout: Cutout, width: int, height: int) -> Cutout:
    """Keep the width between its limits. The centre stays."""
    w = max(fill_cutout(width, height).w / 4, min(border_cutout(width, height, MAX_BORDER_PERCENT).w, cutout.w))
    change = cutout.w - w
    return Cutout(cutout.x + change / 2, cutout.y + _cutout_height(width, height, change) / 2, w)


def output_size(cutout_pixels: float) -> tuple[int, int]:
    """Not larger than the cutout, and always exactly 16:9."""
    units = max(1, min(TV_WIDTH, int(cutout_pixels + 0.5)) // 16)
    return units * 16, units * 9


def _edges(start: float, length: float, size: int, out: int) -> tuple[int, int, float, float]:
    """One direction: where the picture begins and ends in the output, and which part of the picture this is."""
    source = max(0.0, start), min(float(size), start + length)
    if source[0] >= source[1]:
        raise ValueError("The cutout does not show the picture")
    first, last = ((edge - start) / length for edge in source)
    first = 0 if first <= THIN_LINE else min(round(first * out), out - 1)
    last = out if last >= 1 - THIN_LINE else max(round(last * out), first + 1)
    return first, last, *source


def placement(cutout: Cutout, width: int, height: int) -> tuple[tuple, tuple, tuple]:
    """The size of the output, the box of the picture in it, and the box of this part in the original."""
    length = cutout.w * width
    out_width, out_height = output_size(length)
    left, right, x0, x1 = _edges(cutout.x * width, length, width, out_width)
    top, bottom, y0, y1 = _edges(cutout.y * height, length / RATIO, height, out_height)
    return (out_width, out_height), (left, top, right, bottom), (x0, y0, x1, y1)


# --- Pictures ---------------------------------------------------------------------------------------


def process_for_tv(
    image_data: bytes, cutout: Optional[Cutout] = None, fill_offset: Optional[tuple[float, float]] = None
) -> TVImage:
    """
    Make the JPEG for the TV. Without a cutout: the start cutout, or "Fill screen" at fill_offset.

    A large JPEG is decoded smaller, and all other steps work on the small result.
    """
    with Image.open(io.BytesIO(image_data)) as img:
        orientation = img.getexif().get(EXIF_ORIENTATION, 1)
        on_side = orientation in (5, 6, 7, 8)
        width, height = img.size[::-1] if on_side else img.size

        if cutout:
            cutout = limit_cutout(cutout, width, height)
        elif fill_offset:
            cutout = fill_cutout(width, height, *fill_offset)
        else:
            cutout = start_cutout(width, height)
        canvas_size, (left, top, right, bottom), (x0, y0, x1, y1) = placement(cutout, width, height)

        # The same part in the stored picture, which can be mirrored or on its side
        box, size = (x0, y0, x1, y1), (right - left, bottom - top)
        stored_width, stored_height = img.size
        if on_side:
            box, size = (y0, x0, y1, x1), size[::-1]
        if orientation in (2, 3, 7, 8):
            box = (stored_width - box[2], box[1], stored_width - box[0], box[3])
        if orientation in (3, 4, 6, 7):
            box = (box[0], stored_height - box[3], box[2], stored_height - box[1])

        # Only JPEG can do this. The decoded picture never gets smaller than necessary
        scale = min(1, max(size[0] / (box[2] - box[0]), size[1] / (box[3] - box[1])))
        img.draft(None, (math.ceil(stored_width * scale), math.ceil(stored_height * scale)))
        if img.mode not in ("RGB", "L", "CMYK") or img.has_transparency_data:
            img = to_srgb(img)
        zoom_x, zoom_y = img.width / stored_width, img.height / stored_height
        box = (box[0] * zoom_x, box[1] * zoom_y, min(box[2] * zoom_x, img.width), min(box[3] * zoom_y, img.height))
        part = to_srgb(img.resize(size, Image.Resampling.LANCZOS, box, reducing_gap=2.0))

    if orientation in TO_UPRIGHT:
        part = part.transpose(TO_UPRIGHT[orientation])
    canvas = Image.new("RGB", canvas_size, "white")  # also without the metadata of the camera
    canvas.paste(part, (left, top))
    output = io.BytesIO()
    canvas.save(output, "JPEG", quality=95, subsampling=0)
    return TVImage(output.getvalue(), cutout.w * width + 0.5 < LOW_RES_WIDTH)


def _to_8_bit(img: Image.Image) -> Image.Image:
    """16-bit grey to 8-bit grey: convert() cuts all values above 255."""
    return img.point(lambda value: value / 256).convert("L") if img.mode.startswith("I") else img


def _on_white(img: Image.Image, alpha: Image.Image) -> Image.Image:
    background = Image.new("RGB", img.size, "white")
    background.paste(img, mask=alpha)
    return background


def to_rgb(img: Image.Image) -> Image.Image:
    """Convert to RGB if necessary (handle RGBA, palette, etc.). Transparent parts become white."""
    img = _to_8_bit(img)
    if img.has_transparency_data:
        img = img.convert("RGBA")
        return _on_white(img, img.getchannel("A"))
    return img if img.mode == "RGB" else img.convert("RGB")


def to_srgb(img: Image.Image) -> Image.Image:
    """Like to_rgb(), and with the colours of an embedded profile. The TV and the browser then show the same."""
    profile = img.info.get("icc_profile")
    img, alpha = _to_8_bit(img), None
    grey = img.mode in ("1", "L", "LA")  # stays grey for now: a grey profile does not fit to RGB
    if img.has_transparency_data:
        img = img.convert("RGBA")
        alpha = img.getchannel("A")
    if alpha or img.mode not in ("RGB", "L", "CMYK"):
        img = img.convert("L" if grey else "RGB")
    if profile:
        try:
            source = ImageCms.ImageCmsProfile(io.BytesIO(profile))
            if "sRGB" not in ImageCms.getProfileDescription(source):
                img = ImageCms.profileToProfile(
                    img, source, ImageCms.createProfile("sRGB"), ImageCms.Intent.RELATIVE_COLORIMETRIC, "RGB",
                    flags=ImageCms.Flags.BLACKPOINTCOMPENSATION
                )
        except (ImageCms.PyCMSError, OSError, TypeError, ValueError) as e:
            _LOGGER.warning(f"The colour profile of the picture is not valid: {e}")
    img = _on_white(img, alpha) if alpha else to_rgb(img)
    img.info.pop("icc_profile", None)
    return img
