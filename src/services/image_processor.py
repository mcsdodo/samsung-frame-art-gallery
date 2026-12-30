"""Image processing for TV upload: cropping, zooming/re-framing, and matting."""
import io
import os
from PIL import Image

TARGET_RATIO = 16 / 9  # Samsung Frame TV aspect ratio
DEFAULT_MATTE_PERCENT = int(os.environ.get("DEFAULT_MATTE_PERCENT", "10"))
MIN_REFRAME_ZOOM = 1.0
MAX_REFRAME_ZOOM = 3.0
MAX_EVEN_MATTE_PERCENT = 40


def get_even_matte_target_ratio(matte_percent: int) -> float:
    """
    Compute the inner artwork aspect ratio needed so that adding an equal pixel
    matte border on all four sides yields an exact 16:9 outer canvas.
    """
    p = max(0, min(MAX_EVEN_MATTE_PERCENT, matte_percent)) / 100.0
    if p == 0:
        return TARGET_RATIO
    return (TARGET_RATIO - 2.0 * p) / (1.0 - 2.0 * p)


def process_for_tv(
    image_data: bytes,
    crop_percent: int = 0,
    matte_percent: int = None,
    reframe_enabled: bool = False,
    reframe_offset_x: float = 0.5,
    reframe_offset_y: float = 0.5,
    reframe_zoom: float = 1.0,
    even_matte: bool = False
) -> bytes:
    """
    Process image for TV display:
    - If reframe_enabled and even_matte and matte_percent > 0:
        Zoom/pan crop to inner aspect ratio, then add equal matte on all 4 sides for 16:9.
    - If reframe_enabled (without even_matte):
        Zoom/pan crop to fill 16:9 completely (no matte).
    - If not reframe_enabled and even_matte:
        Apply optional edge crop, center-crop to inner aspect ratio, then add equal matte on all 4 sides.
    - Otherwise (standard mode):
        Apply optional edge crop, then pad with white matte to reach 16:9.

    Args:
        image_data: Raw image bytes (JPEG/PNG)
        crop_percent: Percentage to crop from each edge (0-49)
        matte_percent: Matte border size percentage (default from env)
        reframe_enabled: If True, crop/zoom to fill frame (or inner matte window)
        reframe_offset_x: Horizontal crop position (0.0-1.0)
        reframe_offset_y: Vertical crop position (0.0-1.0)
        reframe_zoom: Zoom multiplier in reframe mode (1.0-3.0)
        even_matte: If True, crop artwork so top/bottom/left/right matte borders are identical

    Returns:
        PNG bytes ready for TV upload
    """
    if matte_percent is None:
        matte_percent = DEFAULT_MATTE_PERCENT
    matte_percent = max(0, matte_percent)

    # Load image
    img = Image.open(io.BytesIO(image_data))

    # Convert to RGB if necessary (handle RGBA, palette, etc.)
    if img.mode in ('RGBA', 'P', 'LA'):
        # Create white background for transparency
        background = Image.new('RGB', img.size, (255, 255, 255))
        if img.mode == 'P':
            img = img.convert('RGBA')
        background.paste(img, mask=img.split()[-1] if img.mode in ('RGBA', 'LA') else None)
        img = background
    elif img.mode != 'RGB':
        img = img.convert('RGB')

    if reframe_enabled:
        if even_matte and matte_percent > 0:
            inner_ratio = get_even_matte_target_ratio(matte_percent)
            img = _reframe_image(img, reframe_offset_x, reframe_offset_y, reframe_zoom, target_ratio=inner_ratio)
            img = _add_even_matte(img, matte_percent)
        else:
            # Reframe mode: fill 16:9 completely
            img = _reframe_image(img, reframe_offset_x, reframe_offset_y, reframe_zoom, target_ratio=TARGET_RATIO)
    else:
        # Standard mode: optional edge crop first
        if crop_percent > 0:
            img = _crop_image(img, crop_percent)
        if even_matte:
            if matte_percent > 0:
                inner_ratio = get_even_matte_target_ratio(matte_percent)
                img = _reframe_image(img, 0.5, 0.5, 1.0, target_ratio=inner_ratio)
                img = _add_even_matte(img, matte_percent)
            else:
                img = _reframe_image(img, 0.5, 0.5, 1.0, target_ratio=TARGET_RATIO)
        else:
            img = _add_matte(img, matte_percent)

    # Output as PNG
    output = io.BytesIO()
    img.save(output, format='PNG', optimize=True)
    return output.getvalue()


def _crop_image(img: Image.Image, crop_percent: int) -> Image.Image:
    """Crop percentage from all 4 edges. Clamped to 0-49% to prevent ZeroDivisionError or coordinate inversion."""
    crop_percent = max(0, min(49, crop_percent))
    if crop_percent == 0:
        return img

    w, h = img.size
    crop_x = int(w * crop_percent / 100)
    crop_y = int(h * crop_percent / 100)

    left = crop_x
    top = crop_y
    right = w - crop_x
    bottom = h - crop_y

    return img.crop((left, top, right, bottom))


def _reframe_image(
    img: Image.Image,
    offset_x: float = 0.5,
    offset_y: float = 0.5,
    zoom: float = 1.0,
    target_ratio: float = TARGET_RATIO
) -> Image.Image:
    """
    Scale/zoom and crop image to match target_ratio exactly.

    Args:
        img: Source image
        offset_x: Horizontal position 0.0 (left) to 1.0 (right), 0.5 = center
        offset_y: Vertical position 0.0 (top) to 1.0 (bottom), 0.5 = center
        zoom: Zoom factor 1.0 (fit) to 3.0 (300% zoomed in)
        target_ratio: Desired aspect ratio (default 16:9)

    Returns:
        Image cropped to exact target_ratio
    """
    offset_x = max(0.0, min(1.0, offset_x))
    offset_y = max(0.0, min(1.0, offset_y))
    zoom = max(MIN_REFRAME_ZOOM, min(MAX_REFRAME_ZOOM, float(zoom)))

    w, h = img.size
    current_ratio = w / h

    # Edge case: already exact ratio at 1.0x zoom
    if zoom <= 1.0001 and abs(current_ratio - target_ratio) < 0.001:
        return img

    if current_ratio > target_ratio:
        # Image is wider than target - base crop fits height
        base_h = h
        base_w = h * target_ratio
    else:
        # Image is taller than target - base crop fits width
        base_w = w
        base_h = w / target_ratio

    new_w = max(1, min(w, int(round(base_w / zoom))))
    new_h = max(1, min(h, int(round(base_h / zoom))))

    max_offset_x = max(0, w - new_w)
    max_offset_y = max(0, h - new_h)
    left = int(round(max_offset_x * offset_x))
    top = int(round(max_offset_y * offset_y))

    return img.crop((left, top, left + new_w, top + new_h))


def _add_even_matte(img: Image.Image, matte_percent: int) -> Image.Image:
    """
    Add an identical pixel-width white matte border on all 4 sides of an image
    that was cropped to get_even_matte_target_ratio(matte_percent), yielding a 16:9 canvas.
    """
    p = max(0, min(MAX_EVEN_MATTE_PERCENT, matte_percent)) / 100.0
    if p == 0:
        return img

    w, h = img.size
    border = int(round(h * p / (1.0 - 2.0 * p)))

    canvas_w = w + (border * 2)
    canvas_h = h + (border * 2)

    canvas = Image.new('RGB', (canvas_w, canvas_h), (255, 255, 255))
    canvas.paste(img, (border, border))
    return canvas


def _add_matte(img: Image.Image, matte_percent: int) -> Image.Image:
    """
    Add white matte padding to achieve 16:9 aspect ratio.

    Rules:
    - Minimum matte = matte_percent of image's longer side (on all sides)
    - Expand as needed to reach 16:9
    - Image centered on white canvas
    """
    matte_percent = max(0, matte_percent)
    w, h = img.size
    longer_side = max(w, h)
    min_matte = int(longer_side * matte_percent / 100)

    # Start with minimum matte on all sides
    canvas_w = w + (min_matte * 2)
    canvas_h = h + (min_matte * 2)

    # Adjust to 16:9
    current_ratio = canvas_w / canvas_h

    if current_ratio < TARGET_RATIO:
        # Too tall - expand width
        canvas_w = int(canvas_h * TARGET_RATIO)
    elif current_ratio > TARGET_RATIO:
        # Too wide - expand height
        canvas_h = int(canvas_w / TARGET_RATIO)

    # Create white canvas and paste image centered
    canvas = Image.new('RGB', (canvas_w, canvas_h), (255, 255, 255))
    paste_x = (canvas_w - w) // 2
    paste_y = (canvas_h - h) // 2
    canvas.paste(img, (paste_x, paste_y))

    return canvas


def generate_preview(
    image_data: bytes,
    crop_percent: int = 0,
    matte_percent: int = None,
    reframe_enabled: bool = False,
    reframe_offset_x: float = 0.5,
    reframe_offset_y: float = 0.5,
    reframe_zoom: float = 1.0,
    even_matte: bool = False
) -> tuple[bytes, bytes]:
    """
    Generate preview images for comparison.

    Returns:
        Tuple of (original_thumbnail, processed_thumbnail) as JPEG bytes
    """
    # Original thumbnail
    original = Image.open(io.BytesIO(image_data))
    if original.mode not in ('RGB', 'L'):
        original = original.convert('RGB')
    original.thumbnail((400, 400), Image.Resampling.LANCZOS)

    orig_output = io.BytesIO()
    original.save(orig_output, format='JPEG', quality=85)

    # Processed thumbnail
    processed_full = process_for_tv(
        image_data,
        crop_percent,
        matte_percent,
        reframe_enabled,
        reframe_offset_x,
        reframe_offset_y,
        reframe_zoom,
        even_matte
    )
    processed = Image.open(io.BytesIO(processed_full))
    processed.thumbnail((400, 400), Image.Resampling.LANCZOS)

    proc_output = io.BytesIO()
    processed.save(proc_output, format='JPEG', quality=85)

    return orig_output.getvalue(), proc_output.getvalue()
