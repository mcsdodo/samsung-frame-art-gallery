"""Local images: the mounted image folder (read-only), and the photos from the phone in the data folder."""
import io
import os
import threading
import warnings
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Iterator, Optional

from PIL import Image, ImageOps

from src.services.data_store import DATA_DIR, write_file
from src.services.image_processor import to_rgb

IMAGES_DIR = Path(os.environ.get("IMAGES_DIR", "/images"))
PHONE_FOLDER = "From phone"  # The first part of the path. A folder with this name in IMAGES_DIR is not used
PHONE_DIR = DATA_DIR / PHONE_FOLDER
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png"}
MAX_PHOTO_BYTES = 50 * 1024 * 1024

_save_lock = threading.Lock()


class PhotoError(Exception):
    """The photo cannot be used. The text is for the user."""


def is_valid_image(path: Path) -> bool:
    return path.suffix.lower() in ALLOWED_EXTENSIONS and path.is_file()


def is_phone_folder(folder: str) -> bool:
    return PurePosixPath(folder).parts == (PHONE_FOLDER,)


def _locate(relative_path: str) -> tuple[Path, str, Path]:
    """Return the root folder, the prefix of its relative paths, and the full path."""
    parts = PurePosixPath(relative_path).parts
    if parts[:1] == (PHONE_FOLDER,):
        root, prefix, parts = PHONE_DIR, PHONE_FOLDER, parts[1:]
    else:
        root, prefix = IMAGES_DIR, ""
    try:
        root = root.resolve()
        path = root.joinpath(*parts).resolve()
    except ValueError:  # a null character
        raise PermissionError("Access denied")
    if not path.is_relative_to(root):
        raise PermissionError("Access denied")
    return root, prefix, path


def resolve_image(relative_path: str) -> Path:
    """Full path of a relative path of the app. PermissionError if it is not in an image folder."""
    return _locate(relative_path)[2]


def _walk() -> Iterator[tuple[str, Path]]:
    """Each file and folder below the two image folders, with its relative path."""
    images, phone = IMAGES_DIR.resolve(), PHONE_DIR.resolve()
    for path in images.rglob("*"):
        relative = path.relative_to(images)
        if relative.parts[0] != PHONE_FOLDER:
            yield str(relative), path
    for path in phone.rglob("*"):
        yield str(Path(PHONE_FOLDER, path.relative_to(phone))), path


def list_images(folder: Optional[str] = None) -> list[tuple[str, Path]]:
    """Relative and full path of each image, or only of the images directly in one folder."""
    if folder is None:
        return [(name, path) for name, path in _walk() if is_valid_image(path)]
    root, prefix, directory = _locate(folder)
    return [(str(Path(prefix, path.relative_to(root))), path) for path in directory.iterdir() if is_valid_image(path)]


def list_folders() -> list[str]:
    folders = [name for name, path in _walk() if path.is_dir()]
    if PHONE_DIR.is_dir():
        folders.append(PHONE_FOLDER)
    return sorted(folders)


def display_name(filename: Optional[str]) -> str:
    """The last part of a file name from a phone, without control characters."""
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    return "".join(c for c in name if c.isprintable()).strip()


def _free_path(filename: Optional[str]) -> Path:
    stem = Path(display_name(filename).lstrip(". ")).stem
    # The limit of a file name is 255 bytes
    stem = stem.encode("utf-8", "ignore")[:200].decode("utf-8", "ignore").strip() or "photo"
    path = PHONE_DIR / f"{stem}.jpg"
    number = 2
    while path.exists():
        path = PHONE_DIR / f"{stem} ({number}).jpg"
        number += 1
    return path


def _to_jpeg(data: bytes) -> bytes:
    """Upright JPEG of a photo. Only its colour profile stays: the other data of the camera goes."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", Image.DecompressionBombWarning)
        # "JPEG" also opens the photos of phones with more than one picture in the file (MPO)
        with Image.open(io.BytesIO(data), formats=["JPEG", "PNG"]) as img:
            profile = img.info.get("icc_profile") if img.mode in ("RGB", "RGBA") else None
            upright = to_rgb(ImageOps.exif_transpose(img))
    upright.info.clear()
    out = io.BytesIO()
    upright.save(out, "JPEG", quality=95, icc_profile=profile)
    return out.getvalue()


def save_phone_photo(filename: Optional[str], file: BinaryIO) -> tuple[str, Path]:
    """Store a photo from the phone as JPEG. Returns its relative and full path."""
    data = file.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise PhotoError(f"The photo is too large. The limit is {MAX_PHOTO_BYTES // (1024 * 1024)} MB")
    try:
        jpeg = _to_jpeg(data)
    except Image.DecompressionBombError:
        raise PhotoError("The photo has too many pixels")
    except Exception as e:
        raise PhotoError("The file is not a readable photo. The app accepts JPEG and PNG") from e
    try:
        with _save_lock:
            path = _free_path(filename)
            write_file(path, jpeg)
    except OSError as e:
        raise PhotoError(f"The server could not store the photo: {e.strerror or e}") from e
    return f"{PHONE_FOLDER}/{path.name}", path.resolve()
