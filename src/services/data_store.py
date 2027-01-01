"""The writable data folder of the app."""
import json
import os
import secrets
from pathlib import Path
from typing import Any

DATA_DIR = Path(os.environ.get("DATA_DIR", "/app/data"))


def write_file(path: Path, data: bytes) -> None:
    """Write a file in one step, so that nobody can read a half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_file = path.parent / f".{secrets.token_hex(8)}.tmp"
    try:
        temp_file.write_bytes(data)
        os.replace(temp_file, path)
    except BaseException:
        temp_file.unlink(missing_ok=True)
        raise


def write_json(path: Path, data: Any) -> None:
    write_file(path, json.dumps(data, indent=2).encode())
