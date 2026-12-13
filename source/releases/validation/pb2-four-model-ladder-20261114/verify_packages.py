"""Compare each packaged CPU entry with its frozen source on one old BO3."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[2]
CHILD = r'''
import contextlib,json,os,runpy,sys,time
from pathlib import Path
base,role,mode=Path(sys.argv[1]),sys.argv[2],sys.argv[3]
record=json.loads((base/role/'release.json').read_text())
fixtures=json.loads((base/'PUBLIC_OBSERVATIONS.json').read_text())
root=base.parents[2]
started=time.monotonic()
with contextlib.redirect_stdout(sys.stderr):
 import torch
 torch.set_num_threads(1)
 if mode=='package':
  stage=base/role/'contents'
  os.chdir(stage);sys.path.insert(0,str(stage))
  ns=runpy.run_path(str(stage/'main.py'),run_name='submission_entry')
  policy=ns['_POLICY'];choose=ns['agent']
 else:
  os.chdir(root);sys.path.insert(0,str(root))
  from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
  spec=json.loads((root/record['source_spec']).read_text())
  policy=ZoneMemoryAgent(spec,0,0);choose=policy.choose
 from ptcg_lab.agents import validate_action
 actions=[]
 for obs in fixtures:
  action=choose(obs)
  validate_action(obs,action)
  actions.append(action)
 assert sorted({str(p.device) for p in policy.model.parameters()})==['cpu']
result={'role':role,'mode':mode,'actions':actions,'seconds':time.monotonic()-started,
        'calls':len(actions),'model_sha256':record['model_sha256'],'CPU_only':True}
(base/role/(mode+'-parity.json')).write_text(json.dumps(result),encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k!='actions'}))
'''


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    started = time.monotonic()
    replay = ROOT / 'research/autonomy/activations/PB2-coverage-20261111/final-native-v1/C/episode-03400.json.gz'
    with gzip.open(replay, 'rt', encoding='utf-8') as stream:
        episode = json.load(stream)
    observations = []
    for step in episode['steps'][:-1]:
        item = step[0]
        if item['status'] == 'ACTIVE':
            obs = item['observation']
            observations.append({k: obs.get(k) for k in ('current', 'select', 'logs')})
    assert any(o['select'] is None for o in observations)
    assert len({o['current']['round'] for o in observations if o['select']}) >= 2
    (BASE / 'PUBLIC_OBSERVATIONS.json').write_text(json.dumps(observations), encoding='utf-8')
    labels = json.loads((BASE / 'FOUR_MODEL_LABELS.json').read_text())
    results = []
    for record in labels['models']:
        role = record['role']
        stage = BASE / role / 'contents'
        manifest = json.loads((stage / 'package-manifest.json').read_text())
        assert sha(Path(record['archive'])) == record['archive_sha256']
        for name, expected in manifest['files'].items():
            assert sha(stage / name) == expected, name
        env = dict(os.environ, CUDA_VISIBLE_DEVICES='', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1',
                   OPENBLAS_NUM_THREADS='1', PYTHONDONTWRITEBYTECODE='1')
        # One bounded CPU process at a time; no new simulator games or training.
        for mode in ('source', 'package'):
            with (BASE / role / (mode + '-parity.stderr.log')).open('w', encoding='utf-8') as err:
                process = subprocess.run([sys.executable, '-I', '-B', '-c', CHILD, str(BASE), role, mode],
                                         env=env, cwd=BASE, capture_output=False,
                                         stderr=err, timeout=150)
            assert process.returncode == 0, (role, mode)
        source = json.loads((BASE / role / 'source-parity.json').read_text())
        packaged = json.loads((BASE / role / 'package-parity.json').read_text())
        assert source['actions'] == packaged['actions'], role
        proof = {'role': role, 'complete': True, 'actions_exact': True, 'legal_calls': source['calls'],
                 'round_reset_checked': True, 'CPU_only': True, 'new_BO3': 0, 'optimizer_steps': 0,
                 'model_sha256': record['model_sha256'], 'archive_sha256': record['archive_sha256'],
                 'packaged_seconds': packaged['seconds'], 'source_seconds': source['seconds']}
        (BASE / role / 'PACKAGE_PARITY_ACCEPTED.json').write_text(json.dumps(proof, indent=2), encoding='utf-8')
        results.append(proof)
        print(json.dumps(proof), flush=True)
    report = {'complete': True, 'source_replay': str(replay), 'source_replay_sha256': sha(replay),
              'whole_existing_BO3_actor_sequence': True, 'new_BO3': 0, 'optimizer_steps': 0,
              'wall_seconds': time.monotonic() - started, 'models': results}
    (BASE / 'FOUR_PACKAGES_ACCEPTED.json').write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
