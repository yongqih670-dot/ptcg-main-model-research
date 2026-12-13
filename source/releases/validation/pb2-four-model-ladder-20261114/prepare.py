"""User-requested four-model ladder trial; isolated release artifacts only."""
import gzip
import hashlib
import json
import shutil
import tarfile
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[2]
ROLES = [
    ('parent', 'TR17B-parent', 'pb2-shared-support-v1'),
    ('BC', 'BC960', 'pb2-main-bc-inherited-public-v1'),
    ('C', 'C-directPPO', 'pb2-C-PPO-endpoint'),
    ('D', 'D-BC960-PPO', 'pb2-D-PPO-endpoint'),
]
MODULES = ('__init__ agents public_agent rl_agent rl_core token_features bc_features '
           'replay_data io tr17_policy_extensions tr17_memory_agent tr17_rl_core '
           'tr17_fp32_norm tr17_reference_core phase_timing tensor_io bounded_io '
           'bounded_read io_pacing server_workspace').split()
ENTRY = '''"""Frozen PB2 public-observation CPU policy. No training or search."""
import json
import os
import sys
from pathlib import Path
os.environ.setdefault('OMP_NUM_THREADS', '1')
os.environ.setdefault('MKL_NUM_THREADS', '1')
try:
    ROOT = Path(__file__).resolve().parent
except NameError:
    ROOT = Path('/kaggle_simulations/agent')
if not (ROOT / 'agent-spec.json').exists():
    ROOT = Path('/kaggle_simulations/agent')
if not (ROOT / 'agent-spec.json').exists():
    ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
import torch
torch.set_num_threads(1)
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
with (ROOT / 'agent-spec.json').open(encoding='utf-8') as f:
    _SPEC = json.load(f)
_POLICY = ZoneMemoryAgent(_SPEC, 0, 0)
def agent(observation):
    return _POLICY.choose(observation)
'''


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    rows = []
    for role, label, name in ROLES:
        source = ROOT / 'agents/learned' / name
        spec = json.loads((source / 'spec.json').read_text(encoding='utf-8'))
        assert spec['kind'] == 'zone_memory_rl'
        assert digest(source / 'model.pt') == spec['model_sha256']
        destination = BASE / role
        assert not (destination / 'KAGGLE_SUBMISSION_RECEIPT.json').exists()
        destination.mkdir(exist_ok=True)
        stage = destination / 'contents'
        stage.mkdir(exist_ok=True)
        shutil.copytree(source, stage / 'bundle', dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        shutil.copy2(ROOT / 'agents/frozen/ppo-zero-anchor/LICENSE', stage / 'LICENSE.public-ppo')
        # BC's spec contains its full historical optimizer/archive receipt. Keep
        # those provenance records locally; inference only needs these fields.
        packaged = {k: spec[k] for k in ('id', 'kind', 'model_sha256', 'model_extensions', 'parameters')}
        packaged['path'] = 'bundle'
        write(stage / 'agent-spec.json', packaged)
        bundled_spec = stage / 'bundle/spec.json'
        if bundled_spec.exists():
            write(bundled_spec, packaged)
        (stage / 'main.py').write_text(ENTRY, encoding='utf-8')
        shutil.copy2(source / 'deck.csv', stage / 'deck.csv')
        (stage / 'ptcg_lab').mkdir(exist_ok=True)
        for module in MODULES:
            shutil.copy2(ROOT / 'ptcg_lab' / (module + '.py'), stage / 'ptcg_lab' / (module + '.py'))
        shutil.copytree(ROOT / 'ptcg_lab/public_cg', stage / 'ptcg_lab/public_cg',
                        dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        marker = 'PB2-' + label + '-20261114-' + spec['model_sha256'][:12]
        manifest = {'role': role, 'label': label, 'marker': marker,
                    'model_sha256': spec['model_sha256'], 'deck_sha256': digest(source / 'deck.csv'),
                    'files': {p.relative_to(stage).as_posix(): digest(p)
                              for p in sorted(stage.rglob('*')) if p.is_file() and p.name != 'package-manifest.json'},
                    'scope': 'User-authorized leaderboard trial; fixed inference weights, no training.'}
        write(stage / 'package-manifest.json', manifest)
        archive = destination / 'submission.tar.gz'
        with archive.open('wb') as raw, gzip.GzipFile(fileobj=raw, mode='wb', mtime=0, filename='') as gz, tarfile.open(fileobj=gz, mode='w') as tf:
            for path in sorted(stage.rglob('*')):
                if not path.is_file():
                    continue
                assert not path.is_symlink()
                item = tf.gettarinfo(str(path), arcname=path.relative_to(stage).as_posix())
                item.mtime = 0
                item.uid = item.gid = 0
                item.uname = item.gname = ''
                item.mode = 0o644
                with path.open('rb') as stream:
                    tf.addfile(item, stream)
        row = {'role': role, 'label': label, 'marker': marker,
               'source_spec': (source / 'spec.json').relative_to(ROOT).as_posix(),
               'source_spec_sha256': digest(source / 'spec.json'),
               'model_sha256': spec['model_sha256'], 'archive_sha256': digest(archive),
               'archive_bytes': archive.stat().st_size, 'archive': str(archive)}
        write(destination / 'release.json', row)
        rows.append(row)
        print(json.dumps(row))
    assert len({r['model_sha256'] for r in rows}) == 4
    write(BASE / 'FOUR_MODEL_LABELS.json', {'at': datetime.now(timezone.utc).isoformat(),
          'user_instruction': '把这四个模型都上榜看看，做好标记',
          'parent_is_same_expanded_TR17B_used_in_PB2_comparison': True,
          'new_training': False, 'models': rows})


if __name__ == '__main__':
    main()
