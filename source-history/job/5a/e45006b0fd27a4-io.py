import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path


def utcnow():
    return datetime.now(timezone.utc).isoformat()


def read_json(path):
    if os.environ.get('PTCG_PROJECT_ROOT'):
        from .bounded_read import environment_read_context
        with environment_read_context().open(path) as stream:return json.loads(stream.read().decode('utf-8'))
    return json.loads(Path(path).read_text(encoding="utf-8"))


def atomic_json(path, value):
    path = Path(path)
    if os.environ.get('PTCG_PROJECT_ROOT'):
        from .bounded_io import environment_context
        context=environment_context()
        encoder=json.JSONEncoder(ensure_ascii=False,indent=2,allow_nan=False)
        def serialize(stream):
            for block in encoder.iterencode(value):stream.write(block.encode('utf-8'))
            stream.write(b'\n')
        return context.atomic_write(path,serialize)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
    with temporary.open("x", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporary, path)


def sha256(path):
    if os.environ.get('PTCG_PROJECT_ROOT'):
        from .bounded_read import environment_read_context
        return environment_read_context().sha256(path)
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_series(path, recover_tail=False):
    """Recover only an unfinished last append, never hide invalid complete rows."""
    path = Path(path)
    if not path.exists():
        return []
    data = path.read_bytes()
    if data and not data.endswith(b"\n"):
        if not recover_tail:
            raise ValueError("Incomplete final JSONL append")
        end = data.rfind(b"\n") + 1
        atomic_json(path.with_suffix(".recovery.json"), {
            "at": utcnow(), "discarded_uncommitted_bytes": len(data) - end})
        with path.open("r+b") as f:
            f.truncate(end)
        data = data[:end]
    rows = [json.loads(line) for line in data.splitlines()]
    ids = [r["series_id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate series IDs: do not silently double-count")
    return rows


def append_series(path, value):
    with Path(path).open("a", encoding="utf-8") as f:
        f.write(json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n")
        f.flush()
        os.fsync(f.fileno())

