"""Filesystem primitives and persisted run state."""

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import uuid

from filelock import FileLock

REPO = Path(__file__).resolve().parents[1]


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def digest(values):
    return sha256(json.dumps(values, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


@contextmanager
def new_directory(path):
    """Expose a directory only after all of its contents have been written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".staging-", dir=path.parent) as temp:
        staging = Path(temp) / "ready"
        staging.mkdir()
        yield staging
        staging.rename(path)


def writer_lock(root):
    root.mkdir(parents=True, exist_ok=True)
    return FileLock(root / ".writer.lock", timeout=60)


def current_snapshot(root):
    pointer = root / "latest.json"
    if pointer.exists():
        return root / "published" / read_json(pointer)["run_id"]
    return None
