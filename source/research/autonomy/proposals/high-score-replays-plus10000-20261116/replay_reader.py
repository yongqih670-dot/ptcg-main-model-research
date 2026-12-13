"""Read one indexed original without expanding the official corpus to disk."""
import hashlib
import json
from pathlib import Path
import zipfile


def read_replay_bytes(root, source):
    root = Path(root).resolve()
    archive = (root / source['path']).resolve()
    assert archive.is_relative_to(root)
    assert source['storage_kind'] == 'official_zip_member'
    with zipfile.ZipFile(archive) as z:
        raw = z.read(source['archive_member'])
    assert len(raw) == source['raw_bytes']
    assert hashlib.sha256(raw).hexdigest() == source['raw_sha256']
    return raw


def read_replay(root, source):
    episode = json.loads(read_replay_bytes(root, source))
    assert str(episode['info']['EpisodeId']) == source['episode_id']
    return episode
