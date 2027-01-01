"""Finds the source of the pictures that are on the TV without a record of their upload.

The app remembers each upload that it makes (see tv_uploads.py). Older pictures have no name and no
"On TV" mark. This script compares their thumbnails with the local images. Run it in the container:

    python -m src.backfill_uploads [--apply]

Without --apply it only prints the matches. Do not upload pictures while it runs with --apply.
"""
import io
import sys

from PIL import Image, ImageChops, ImageOps

from src.services import local_images, tv_uploads
from src.services.image_processor import to_rgb
from src.services.tv_client import TVClient

SIZE = (48, 27)
MAX_DIFF = 18  # mean absolute grey-level difference, 0-255
MIN_MARGIN = 4  # best match must beat the runner-up by this much


def trim_white(img):
    """Most uploads have a white matte. Compare the picture, not the matte."""
    grey = img.convert("L")
    bbox = ImageChops.difference(grey, Image.new("L", grey.size, 255)).point(lambda v: 255 if v > 12 else 0).getbbox()
    return img.crop(bbox) if bbox else img


def signature(img):
    return img.convert("L").resize(SIZE, Image.LANCZOS).tobytes()


def variants(img):
    """What an upload of this file can look like: filled to 16:9, or edge-cropped then matted."""
    yield ImageOps.fit(img.convert("L"), SIZE, Image.LANCZOS).tobytes()
    w, h = img.size
    for pct in (0, 5, 10):
        dx, dy = int(w * pct / 100), int(h * pct / 100)
        yield signature(img.crop((dx, dy, w - dx, h - dy)))


def diff(a, b):
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def local_signatures():
    """Signatures of each local image, by its relative path."""
    sigs = {}
    for relative_path, path in sorted(local_images.list_images()):
        try:
            with Image.open(path) as img:
                img.draft("RGB", (400, 400))  # faster, for JPEG only
                sigs[relative_path] = list(variants(to_rgb(ImageOps.exif_transpose(img))))
        except Exception as e:
            print(f"  {relative_path}: not readable ({e})")
    return sigs


def backfill(client, apply=False):
    """Print the best local image for each unknown picture. Returns {content id: relative path}."""
    known = tv_uploads.names(client.ip)
    artwork = [a for a in client.get_artwork_list()
               if a["content_id"].startswith("MY_") and a["content_id"] not in known]
    print(f"{len(artwork)} uploaded pictures without a known source")
    sigs = local_signatures() if artwork else {}

    matches = {}
    for art in sorted(artwork, key=lambda a: a.get("image_date") or ""):
        cid = art["content_id"]
        try:
            thumb = Image.open(io.BytesIO(client.get_thumbnail(cid))).convert("RGB")
        except Exception as e:
            print(f"  {cid}: no thumbnail ({e})")
            continue
        sig = signature(trim_white(thumb))
        ranked = sorted((min(diff(sig, v) for v in vs), p) for p, vs in sigs.items())
        if not ranked:
            continue
        (best, path), runner_up = ranked[0], ranked[1][0] if len(ranked) > 1 else 255
        ok = best <= MAX_DIFF and runner_up - best >= MIN_MARGIN
        print(f"  {cid}  {'MATCH' if ok else 'skip '}  {best:5.1f} (next {runner_up:5.1f})  {path}")
        if ok:
            matches[cid] = path
            if apply:
                name = path.rsplit("/", 1)[-1]
                tv_uploads.add(client.ip, cid, tv_uploads.Origin(name, "local", path))
    print(f"\n{len(matches)} matched" + ("" if apply else ". Run again with --apply to store them"))
    return matches


def main():
    client = TVClient.initialize_from_settings()
    if client is None:
        sys.exit("No TV configured")
    try:
        backfill(client, apply="--apply" in sys.argv[1:])
    except Exception as e:
        sys.exit(f"The TV did not answer: {e}")


if __name__ == "__main__":
    main()
