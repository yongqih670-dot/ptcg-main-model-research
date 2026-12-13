"""Small, fixed public pilot; use existing Kaggle authentication, never print it."""
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,utcnow

SLUG='kaggle/the-pokemon-company-ptcg-ai-battle-challenge-playground-episodes-2026-10-20'
folder=ROOT/'research/public_sources/replays/2026-10-20'
manifest=list(csv.DictReader((folder/'manifest.csv').open(encoding='utf-8')))
selected=sorted(manifest,key=lambda r:-float(r['avg_score']))[:5]
assert sum(int(r['size_bytes']) for r in selected)<64*2**20
from kaggle.api.kaggle_api_extended import KaggleApi
api=KaggleApi();api.authenticate()
records=[]
for row in selected:
    filename=str(int(row['episode_id']))+'.json';target=folder/filename
    if not target.exists():
        api.dataset_download_file(SLUG,filename,path=str(folder),quiet=True)
    if not target.exists(): raise RuntimeError('Expected uncompressed single replay file missing')
    if target.stat().st_size!=int(row['size_bytes']):raise RuntimeError('Replay length does not match manifest')
    records.append({**row,'filename':filename,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()})
    print(json.dumps({'downloaded_or_present':filename,'bytes':target.stat().st_size}),flush=True)
atomic_json(folder/'pilot-download.json',{'at':utcnow(),'source':SLUG,'license':'CC0-1.0 (Kaggle CLI dataset response)',
    'selection':'top five avg_score in official manifest, for schema/compatibility audit only',
    'max_uncompressed_bytes':64*2**20,'episodes':records})
