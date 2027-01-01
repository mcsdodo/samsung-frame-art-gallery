import hashlib
import shutil
import os
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageOps

from src.services.data_store import write_file
from src.services.image_processor import EXIF_ORIENTATION, to_srgb
from src.services.local_images import list_images

logger = logging.getLogger(__name__)

THUMBNAIL_SIZE = (200, 200)
PREVIEW_SIZE = 1200  # the browser asks for it in the editor
CACHE_DIR = Path(os.environ.get("THUMBNAILS_DIR", "/thumbnails"))
MAX_WORKERS = 4
CACHE_VERSION = "v3"  # v3: sRGB colours. Change it when the cached content changes


def get_dimensions_cache_path(image_path: str) -> Path:
    """Generate cache path for image dimensions JSON."""
    hash_key = hashlib.md5(f"{image_path}|dims|{CACHE_VERSION}".encode()).hexdigest()
    return CACHE_DIR / f"{hash_key}.dims"


def get_image_dimensions(image_path: Path) -> tuple[int, int]:
    """Get image dimensions, using cache if available.

    Returns: (width, height) tuple
    """
    cache_path = get_dimensions_cache_path(str(image_path))

    # Check cache first
    if cache_path.exists():
        try:
            data = cache_path.read_text()
            w, h = data.split(',')
            return (int(w), int(h))
        except Exception:
            pass  # Cache corrupted, regenerate

    # Read dimensions from image
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    try:
        with Image.open(image_path) as img:
            width, height = img.size
            # Orientations 5 to 8 show the image on its side
            if img.getexif().get(EXIF_ORIENTATION) in (5, 6, 7, 8):
                width, height = height, width
    except Exception as e:
        logger.warning(f"Failed to read dimensions for {image_path}: {e}")
        return (0, 0)  # Frontend will fall back to 16:9

    # Cache the result
    cache_path.write_text(f"{width},{height}")

    return (width, height)


def get_cache_path(image_path: str, size: int = 200) -> Path:
    """Generate cache path using MD5 hash of image path and size."""
    hash_key = hashlib.md5(f"{image_path}|size={size}|{CACHE_VERSION}".encode()).hexdigest()
    return CACHE_DIR / f"{hash_key}.jpg"


def generate_thumbnail(image_path: Path, size: int = 200) -> bytes:
    """Generate thumbnail for a single image, using cache if available.

    Args:
        image_path: Path to the source image
        size: Maximum dimension (width or height) for the thumbnail
    """
    cache_path = get_cache_path(str(image_path), size)

    if cache_path.exists():
        return cache_path.read_bytes()

    with Image.open(image_path) as img:
        # JPEG only: decode a smaller picture, which is much faster. It stays larger than the thumbnail
        img.draft(None, (size * 2, size * 2))
        img = to_srgb(ImageOps.exif_transpose(img))
        img.thumbnail((size, size), Image.Resampling.LANCZOS)

        buffer = BytesIO()
        img.save(buffer, format="JPEG", quality=85)
        thumbnail_data = buffer.getvalue()

    write_file(cache_path, thumbnail_data)  # another request can read it at the same time
    return thumbnail_data


def _generate_single_thumbnail(image_path: Path, size: int = 200) -> tuple[Path, bool, str]:
    """Generate thumbnail for a single image. Returns (path, success, error)."""
    try:
        generate_thumbnail(image_path, size)
        return (image_path, True, "")
    except Exception as e:
        return (image_path, False, str(e))


def get_all_images() -> list[Path]:
    """Get all valid images, also the photos from the phone."""
    return [path for _, path in list_images()]


def get_valid_cache_keys(size: int = 200) -> set[str]:
    """Get set of valid cache keys for current images."""
    images = get_all_images()
    # Must match the format used in get_cache_path()
    return {hashlib.md5(f"{p}|size={size}|{CACHE_VERSION}".encode()).hexdigest() for p in images}


def get_valid_dims_keys() -> set[str]:
    """Get set of valid dimension cache keys for current images."""
    images = get_all_images()
    # Must match the format used in get_dimensions_cache_path()
    return {hashlib.md5(f"{p}|dims|{CACHE_VERSION}".encode()).hexdigest() for p in images}


def cleanup_orphaned_thumbnails() -> int:
    """Remove thumbnails and dimension caches that no longer have corresponding source images."""
    if not CACHE_DIR.exists():
        return 0

    shutil.rmtree(CACHE_DIR / "previews", ignore_errors=True)  # from before the editor

    valid_thumb_keys = get_valid_cache_keys() | get_valid_cache_keys(PREVIEW_SIZE)
    valid_dims_keys = get_valid_dims_keys()
    removed = 0

    # Clean up orphaned thumbnails
    for thumb_path in CACHE_DIR.glob("*.jpg"):
        key = thumb_path.stem
        if key not in valid_thumb_keys:
            thumb_path.unlink()
            removed += 1
            logger.debug(f"Removed orphaned thumbnail: {thumb_path.name}")

    # Clean up orphaned dimension caches
    for dims_path in CACHE_DIR.glob("*.dims"):
        key = dims_path.stem
        if key not in valid_dims_keys:
            dims_path.unlink()
            removed += 1
            logger.debug(f"Removed orphaned dimensions: {dims_path.name}")

    if removed:
        logger.info(f"Cleaned up {removed} orphaned cache file(s)")
    return removed


def generate_missing_thumbnails() -> tuple[int, int]:
    """Generate thumbnails for images that don't have cached thumbnails.

    Returns: (generated_count, error_count)
    """
    images = get_all_images()
    missing = []

    for image_path in images:
        cache_path = get_cache_path(str(image_path))
        if not cache_path.exists():
            missing.append(image_path)

    if not missing:
        logger.info("All thumbnails are up to date")
        return (0, 0)

    logger.info(f"Generating {len(missing)} missing thumbnails...")

    generated = 0
    errors = 0

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(_generate_single_thumbnail, p): p for p in missing}

        for future in as_completed(futures):
            path, success, error = future.result()
            if success:
                generated += 1
            else:
                errors += 1
                logger.warning(f"Failed to generate thumbnail for {path}: {error}")

    logger.info(f"Generated {generated} thumbnails ({errors} errors)")
    return (generated, errors)


def initialize_thumbnails():
    """Initialize thumbnail cache: cleanup orphans and generate missing."""
    logger.info("Initializing thumbnail cache...")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    cleanup_orphaned_thumbnails()
    generated, errors = generate_missing_thumbnails()

    total_images = len(get_all_images())
    logger.info(f"Thumbnail cache ready: {total_images} images")


def clear_cache():
    """Clear all cached thumbnails."""
    if CACHE_DIR.exists():
        for f in CACHE_DIR.glob("*.jpg"):
            f.unlink()
        logger.info("Thumbnail cache cleared")
