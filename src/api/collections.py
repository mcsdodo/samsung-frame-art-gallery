from urllib.parse import quote
import asyncio
import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from src.services.collections import (
    load_collections,
    create_collection,
    delete_collection,
    rename_collection,
    get_collection_by_id,
    add_items_to_collection,
    remove_items_from_collection,
    reorder_collection_items,
    CollectionItem,
)
from src.services.local_images import is_valid_image, resolve_image
from src.services.museums import MUSEUMS
from src.services.thumbnails import get_image_dimensions
from src.services.tv_client import keys_on_tv

_LOGGER = logging.getLogger(__name__)

router = APIRouter()


class CreateCollectionRequest(BaseModel):
    name: str


class RenameCollectionRequest(BaseModel):
    name: str


class AddItemsRequest(BaseModel):
    items: list[dict]  # [{"type": "local", "path": "..."} or {"type": "<museum id>", "object_id": 123}]


class RemoveItemsRequest(BaseModel):
    items: list[dict]  # Same format as AddItemsRequest


class ReorderItemsRequest(BaseModel):
    order: list[dict]  # Items in desired order


async def cover_thumbnail(collection) -> Optional[str]:
    """Thumbnail URL of the first item, or None."""
    if not collection.items:
        return None
    item = collection.items[0]
    if item.type == "local":
        return f"/api/images/{quote(item.path, safe='')}/thumbnail"
    museum = MUSEUMS.get(item.type)
    if not museum:
        return None
    try:
        # One try only: a cover must not make the list slow
        artwork = await asyncio.to_thread(museum.get, item.object_id, 1)
    except Exception:
        return None
    return artwork["image_url_small"] if artwork else None


@router.get("")
async def list_collections():
    """List all collections with item counts."""
    data = load_collections()
    covers = await asyncio.gather(*(cover_thumbnail(c) for c in data.collections))
    return {
        "collections": [
            {
                "id": c.id,
                "name": c.name,
                "item_count": len(c.items),
                "created_at": c.created_at,
                "preview_thumbnail": cover
            }
            for c, cover in zip(data.collections, covers)
        ]
    }


@router.post("")
async def create_new_collection(request: CreateCollectionRequest):
    """Create a new collection."""
    name = request.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Collection name cannot be empty")

    collection = create_collection(name)
    return {
        "id": collection.id,
        "name": collection.name,
        "item_count": 0,
        "created_at": collection.created_at
    }


@router.get("/{collection_id}")
async def get_collection(collection_id: str):
    """Get collection details (without resolved items - see /items endpoint)."""
    data = load_collections()
    collection = get_collection_by_id(data, collection_id)
    if not collection:
        raise HTTPException(status_code=404, detail="Collection not found")

    return {
        "id": collection.id,
        "name": collection.name,
        "item_count": len(collection.items),
        "created_at": collection.created_at
    }


@router.patch("/{collection_id}")
async def update_collection(collection_id: str, request: RenameCollectionRequest):
    """Rename a collection."""
    name = request.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Collection name cannot be empty")

    collection = rename_collection(collection_id, name)
    if not collection:
        raise HTTPException(status_code=404, detail="Collection not found")

    return {
        "id": collection.id,
        "name": collection.name,
        "item_count": len(collection.items),
        "created_at": collection.created_at
    }


@router.delete("/{collection_id}")
async def delete_existing_collection(collection_id: str):
    """Delete a collection."""
    if delete_collection(collection_id):
        return {"success": True, "deleted": collection_id}
    raise HTTPException(status_code=404, detail="Collection not found")


def museum_artworks(items: list[CollectionItem]) -> dict[tuple[str, int], dict]:
    """The artworks of the museum items, by type and object id. An item that does not load is not in it."""
    artworks = {}
    for museum in MUSEUMS.values():
        ids = [item.object_id for item in items if item.type == museum.id and item.object_id]
        if not ids:
            continue
        try:
            found, _ = museum.get_many(ids)
        except Exception:  # One museum must not stop the others
            _LOGGER.exception(f"Failed to load the artworks of {museum.name}")
            continue
        on_tv = keys_on_tv(museum.id)
        artworks |= {(museum.id, i): {**artwork, "on_tv": str(i) in on_tv} for i, artwork in found.items()}
    return artworks


# Without "async" it runs in a thread: a slow network folder must not stop the other requests
@router.get("/{collection_id}/items")
def get_collection_items(collection_id: str):
    """Get collection with resolved item details."""
    data = load_collections()
    collection = get_collection_by_id(data, collection_id)
    if not collection:
        raise HTTPException(status_code=404, detail="Collection not found")

    resolved_items = []
    unavailable_count = 0
    local_on_tv = keys_on_tv("local")
    artworks = museum_artworks(collection.items)

    for item in collection.items:
        if item.type == "local" and item.path:
            # Resolve local image
            try:
                full_path = resolve_image(item.path)
            except PermissionError:
                full_path = None
            if full_path and is_valid_image(full_path):
                width, height = get_image_dimensions(full_path)
                resolved_items.append({
                    "type": "local",
                    "path": item.path,
                    "name": full_path.name,
                    "width": width,
                    "height": height,
                    "on_tv": item.path in local_on_tv,
                    "added_at": item.added_at
                })
            else:
                unavailable_count += 1

        elif (item.type, item.object_id) in artworks:
            resolved_items.append({
                "type": item.type, **artworks[item.type, item.object_id], "added_at": item.added_at
            })
        else:
            unavailable_count += 1

    return {
        "id": collection.id,
        "name": collection.name,
        "items": resolved_items,
        "item_count": len(resolved_items),
        "unavailable_count": unavailable_count
    }


@router.post("/{collection_id}/items")
async def add_items(collection_id: str, request: AddItemsRequest):
    """Add items to a collection."""
    items = []
    for item_data in request.items:
        item_type = item_data.get("type")
        if item_type == "local" and item_data.get("path"):
            items.append(CollectionItem(type="local", path=item_data["path"]))
        elif item_type in MUSEUMS and isinstance(item_data.get("object_id"), int):
            items.append(CollectionItem(type=item_type, object_id=item_data["object_id"]))

    if not items:
        raise HTTPException(status_code=400, detail="No valid items provided")

    collection = add_items_to_collection(collection_id, items)
    if not collection:
        raise HTTPException(status_code=404, detail="Collection not found")

    return {
        "id": collection.id,
        "name": collection.name,
        "item_count": len(collection.items)
    }


@router.delete("/{collection_id}/items")
async def remove_items(collection_id: str, request: RemoveItemsRequest):
    """Remove items from a collection."""
    collection = remove_items_from_collection(collection_id, request.items)
    if not collection:
        raise HTTPException(status_code=404, detail="Collection not found")

    return {
        "id": collection.id,
        "name": collection.name,
        "item_count": len(collection.items)
    }


@router.put("/{collection_id}/items/order")
async def reorder_items(collection_id: str, request: ReorderItemsRequest):
    """Reorder items in a collection."""
    collection = reorder_collection_items(collection_id, request.order)
    if not collection:
        raise HTTPException(status_code=404, detail="Collection not found")

    return {
        "id": collection.id,
        "name": collection.name,
        "item_count": len(collection.items)
    }
