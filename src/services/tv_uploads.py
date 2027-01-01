"""Remembers the pictures that this app sent to a TV, and the last known list of each TV.

Each TV numbers its pictures itself, so the entries belong to the IP address of the TV.
"""
import json
import logging
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Iterable

from src.services.data_store import DATA_DIR, write_json

_LOGGER = logging.getLogger(__name__)

UPLOADS_FILE = DATA_DIR / "tv_uploads.json"

_lock = threading.Lock()


@dataclass(frozen=True)
class Origin:
    """Where an uploaded picture comes from."""
    name: str
    source: str  # "local", or the id of a museum: "met", "cleveland" or "commons"
    source_key: str  # the path of a local image, or the object id of the museum


def _is_entry(entry) -> bool:
    return isinstance(entry, dict) and all(
        isinstance(entry.get(k), str) for k in ("tv", "content_id", "name", "source", "source_key")
    )


def _load() -> dict:
    """{"uploads": [entry], "on_tv": {ip: [content_id]}}. Data that is not readable counts as no data."""
    try:
        data = json.loads(UPLOADS_FILE.read_text())
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError) as e:
        _LOGGER.error(f"Failed to load the list of uploads: {e}")
        data = {}
    data = data if isinstance(data, dict) else {}
    uploads, on_tv = data.get("uploads"), data.get("on_tv")
    return {
        "uploads": [e for e in uploads if _is_entry(e)] if isinstance(uploads, list) else [],
        "on_tv": {
            tv: [i for i in ids if isinstance(i, str)] for tv, ids in on_tv.items() if isinstance(ids, list)
        } if isinstance(on_tv, dict) else {},
    }


def _change(change) -> None:
    """Load, change and store the data. An error here must not fail an action on the TV."""
    try:
        with _lock:
            data = _load()
            before = json.dumps(data)
            change(data)
            if json.dumps(data) != before:
                write_json(UPLOADS_FILE, data)
    except OSError as e:
        _LOGGER.error(f"Failed to store the list of uploads: {e}")


def _without(data: dict, tv: str, content_id: str) -> None:
    data["uploads"] = [e for e in data["uploads"] if (e["tv"], e["content_id"]) != (tv, content_id)]
    data["on_tv"][tv] = [i for i in data["on_tv"].get(tv, []) if i != content_id]


def add(tv: str, content_id: str, origin: Origin) -> None:
    def change(data):
        _without(data, tv, content_id)
        data["uploads"].append({
            "tv": tv, "content_id": content_id, **asdict(origin), "time": datetime.now(timezone.utc).isoformat()
        })
        data["on_tv"][tv].append(content_id)
    _change(change)


def remove(tv: str, content_id: str) -> None:
    _change(lambda data: _without(data, tv, content_id))


def set_tv_list(tv: str, content_ids: Iterable[str]) -> None:
    """Store which pictures are on the TV. The uploads stay: the TV can send an incomplete list."""
    ids = sorted(content_ids)
    _change(lambda data: data["on_tv"].update({tv: ids}))


def names(tv: str) -> dict[str, str]:
    """Name of each picture that this app sent to the TV, by content id."""
    return {e["content_id"]: e["name"] for e in _load()["uploads"] if e["tv"] == tv}


def keys_on_tv(tv: str, source: str) -> set[str]:
    """Source keys of the pictures that are on the TV, from its last known list."""
    data = _load()
    on_tv = set(data["on_tv"].get(tv, []))
    return {
        e["source_key"] for e in data["uploads"]
        if e["tv"] == tv and e["source"] == source and e["content_id"] in on_tv
    }
