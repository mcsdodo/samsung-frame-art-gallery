import json
import logging
import secrets
from datetime import datetime, timezone
from typing import Optional
from dataclasses import dataclass, asdict, field

from src.services.data_store import DATA_DIR, write_file, write_json

_LOGGER = logging.getLogger(__name__)

COLLECTIONS_FILE = DATA_DIR / "collections.json"


@dataclass
class CollectionItem:
    type: str  # "local", or the id of a museum
    path: Optional[str] = None  # for local
    object_id: Optional[int] = None  # for a museum
    added_at: str = ""

    def __post_init__(self):
        if not self.added_at:
            self.added_at = datetime.now(timezone.utc).isoformat()


def item_key(type: Optional[str], path: Optional[str], object_id: Optional[int]) -> Optional[tuple]:
    """Identifies an item. Museums can use the same object id. None if the item is not complete."""
    value = path if type == "local" else object_id
    return (type, value) if type and value else None


def _key(item: CollectionItem) -> Optional[tuple]:
    return item_key(item.type, item.path, item.object_id)


def _dict_key(item: dict) -> Optional[tuple]:
    return item_key(item.get("type"), item.get("path"), item.get("object_id"))


@dataclass
class Collection:
    id: str
    name: str
    created_at: str = ""
    items: list[CollectionItem] = field(default_factory=list)

    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now(timezone.utc).isoformat()


@dataclass
class CollectionsData:
    version: int = 1
    collections: list[Collection] = field(default_factory=list)


def _generate_id() -> str:
    """Generate a short random ID."""
    return secrets.token_hex(3)


def _read_collection(c: dict) -> Collection:
    items = [
        CollectionItem(
            type=item["type"],
            path=item.get("path"),
            object_id=item.get("object_id"),
            added_at=item.get("added_at", "")
        )
        for item in c.get("items", [])
    ]
    return Collection(id=c["id"], name=c["name"], created_at=c.get("created_at", ""), items=items)


def load_collections() -> CollectionsData:
    """Load collections from disk."""
    if not COLLECTIONS_FILE.exists():
        _LOGGER.info("No collections file found, using empty list")
        return CollectionsData()

    # A file that the app cannot read now is an error, not an empty list: the next change would replace it
    text = COLLECTIONS_FILE.read_bytes()
    try:
        data = json.loads(text)
        result, damaged = CollectionsData(version=data.get("version", 1)), []
        for c in data.get("collections", []):
            try:
                result.collections.append(_read_collection(c))
            except Exception as e:
                damaged.append(repr(e))
    except Exception as e:
        result, damaged = CollectionsData(), [repr(e)]
    if damaged:
        # The next change saves only the good collections
        copy = COLLECTIONS_FILE.with_suffix(".damaged.json")
        _LOGGER.error(f"Failed to load collections, see {copy}: {', '.join(damaged)}")
        write_file(copy, text)
    return result


def save_collections(data: CollectionsData) -> None:
    """Save collections to disk atomically."""
    # Convert to JSON-serializable dict
    output = {
        "version": data.version,
        "collections": []
    }
    for c in data.collections:
        output["collections"].append({
            "id": c.id,
            "name": c.name,
            "created_at": c.created_at,
            "items": [
                {k: v for k, v in asdict(item).items() if v is not None and v != ""}
                for item in c.items
            ]
        })

    write_json(COLLECTIONS_FILE, output)
    _LOGGER.info(f"Saved {len(data.collections)} collections")


def get_collection_by_id(data: CollectionsData, collection_id: str) -> Optional[Collection]:
    """Find collection by ID."""
    for c in data.collections:
        if c.id == collection_id:
            return c
    return None


def create_collection(name: str) -> Collection:
    """Create a new collection and save."""
    data = load_collections()
    collection = Collection(id=_generate_id(), name=name.strip()[:100])
    data.collections.append(collection)
    save_collections(data)
    return collection


def delete_collection(collection_id: str) -> bool:
    """Delete a collection by ID."""
    data = load_collections()
    original_len = len(data.collections)
    data.collections = [c for c in data.collections if c.id != collection_id]
    if len(data.collections) < original_len:
        save_collections(data)
        return True
    return False


def rename_collection(collection_id: str, new_name: str) -> Optional[Collection]:
    """Rename a collection."""
    data = load_collections()
    collection = get_collection_by_id(data, collection_id)
    if collection:
        collection.name = new_name.strip()[:100]
        save_collections(data)
        return collection
    return None


def add_items_to_collection(collection_id: str, items: list[CollectionItem]) -> Optional[Collection]:
    """Add items to a collection, skipping duplicates."""
    data = load_collections()
    collection = get_collection_by_id(data, collection_id)
    if not collection:
        return None

    existing = {_key(item) for item in collection.items}

    # Add new items, skipping duplicates
    added = 0
    for item in items:
        key = _key(item)
        if key and key not in existing:
            existing.add(key)
            collection.items.append(item)
            added += 1

    if added > 0:
        save_collections(data)
        _LOGGER.info(f"Added {added} items to collection {collection_id}")

    return collection


def remove_items_from_collection(collection_id: str, item_keys: list[dict]) -> Optional[Collection]:
    """Remove items from collection by their identifiers."""
    data = load_collections()
    collection = get_collection_by_id(data, collection_id)
    if not collection:
        return None

    to_remove = {key for key in map(_dict_key, item_keys) if key}
    original_len = len(collection.items)
    collection.items = [item for item in collection.items if _key(item) not in to_remove]

    if len(collection.items) < original_len:
        save_collections(data)

    return collection


def reorder_collection_items(collection_id: str, ordered_keys: list[dict]) -> Optional[Collection]:
    """Reorder items in collection to match the given order."""
    data = load_collections()
    collection = get_collection_by_id(data, collection_id)
    if not collection:
        return None

    # Reorder based on provided keys. The items that are not in the order list go to the end
    wanted = {key: position for position, key in reversed(list(enumerate(map(_dict_key, ordered_keys))))}
    collection.items.sort(key=lambda item: wanted.get(_key(item), len(ordered_keys)))

    save_collections(data)
    return collection
