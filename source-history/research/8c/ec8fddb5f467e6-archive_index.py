"""Existing exact local original bytes and fenced full-hash ACKs, read only."""
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def extended(path):
 value=str(Path(path).resolve())
 return Path('\\\\?\\'+value) if os.name=='nt' and not value.startswith('\\\\?\\') else Path(value)
def existing_sources():
 result={}
 prior=ROOT.parent/'v8_20261108_idle_GPU4'
 for digest,proof in json.loads((prior/'reports/VERIFIED_LOCAL_ORIGINAL_HASHES.json').read_text(encoding='utf-8')).items():
  if proof['kind']=='original_full_hash_ACK':result[digest]={'archive_root':Path(proof['source']),'ack':proof['ACK']}
  elif proof['kind']=='exact_retained_original_file':result[digest]=Path(proof['source'])
  else:raise ValueError('Unknown sealed original proof')
 inputs=json.loads((ROOT/'INPUT_SOURCES.json').read_text(encoding='utf-8'))
 project=ROOT.parents[4]
 for spec in inputs.values():
  archive=project/'runs'/spec['run_id']/'online-archive'
  for path in sorted((archive/spec['run_id']/'acks').glob('*.json')):
   ack=json.loads(path.read_text(encoding='utf-8-sig'));target=extended(archive)/ack['archive_relative']
   if target.is_file() and not target.is_symlink():result[ack['sha256']]={'archive_root':archive,'ack':ack}
 for path in sorted((ROOT/'reports').glob('job-*/actual-archive-ACKs.jsonl')):
  archive=path.parent/'full-archive'
  for line in path.read_text(encoding='utf-8').splitlines():
   ack=json.loads(line)
   target=extended(archive)/ack['archive_relative']
   if not target.is_file() or target.is_symlink():raise ValueError('Previously acknowledged local original missing')
   result[ack['sha256']]={'archive_root':archive,'ack':ack}
 # Exact provided source bytes are also retained. Future closeout freshly
 # verifies these hashes and every reused compressed object independently.
 for p in ROOT.rglob('*.py'):
  if any(x in p.relative_to(ROOT).parts for x in ('reports','__pycache__')):continue
  result[hashlib.sha256(p.read_bytes()).hexdigest()]=p
 for name in ('INPUT_SOURCES.json','NATIVE_INPUTS.json','AUTHORITY.json','baseline/ptcg_lab/public_cg/metadata.json','candidate/ptcg_lab/public_cg/metadata.json'):
  p=ROOT/name
  if p.exists():result[hashlib.sha256(p.read_bytes()).hexdigest()]=p
 return result
def sizes(index):
 return [{'sha256':digest,'bytes':source['ack']['bytes'] if isinstance(source,dict) else source.stat().st_size} for digest,source in sorted(index.items())]
