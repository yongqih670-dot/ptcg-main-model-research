"""NV02 diagnostic corpus builder — the frozen sampling rule for endpoint
mechanism diagnostics.

Rule (frozen before training): for each scientific training run of NV02, take
the LAST 4 complete (DONE/DONE) series by series_id; from each series take
decisions at stride ceil(n/250), i.e. at most 250 decisions per series; all
steps of each selected decision enter the corpus. Balance: 6 seeds x 3 arms x
4 series. The corpus is built AFTER training from the run trajectories; this
module (its code hash) and the rule are frozen BEFORE training, and the
instantiated manifest is hashed when built.

Historical reference: the identical rule instantiated on NV01 runs is
`nv01_m1_overnight_20261031/revision2_20261031/CORPUS_MANIFEST.json`
(sha256 recorded there), whose per-stratum metrics were used in the revision
reports. The corpus is reused development material, never an independent
generalization set.
"""
import gzip,json,hashlib
from pathlib import Path
import torch
NV02=Path(__file__).resolve().parent
SERIES_PER_RUN=4
MAX_PER_SERIES=250
RULE={'last_complete_series_per_run':SERIES_PER_RUN,'max_decisions_per_series':MAX_PER_SERIES,
    'selection':'highest series_id with statuses DONE/DONE','stride':'ceil(n/max) positions from 0',
    'balance':'6 seeds x 3 arms x 4 series','steps':'all steps of each selected decision'}


def build_corpus(runs_root,seeds,arms):
    entries=[];corpus=[]
    for si in seeds:
        for arm in arms:
            cands=[r for r in sorted((runs_root).iterdir()) if (r/'config.json').exists()]
            chosen=None
            for r in cands:
                cp=r/'config.json'
                try:c=json.loads(cp.read_text(encoding='utf-8-sig'))
                except Exception:continue
                if c.get('mode')=='train' and not c.get('engineering_only') and c.get('arm')==arm and c.get('replicate')==si:
                    chosen=r  # keep last matching (sorted order)
            if chosen is None:raise ValueError(f'no training run for {arm}/seed{si}')
            series=sorted(chosen.glob('series-*.pt.gz'))[-SERIES_PER_RUN:]
            if len(series)<SERIES_PER_RUN:raise ValueError(f'insufficient series for {arm}/seed{si}')
            for f in series:
                with gzip.open(f,'rb') as s:data=torch.load(s,map_location='cpu',weights_only=False)
                if data['summary']['statuses']!=['DONE','DONE']:raise ValueError('incomplete series in corpus window')
                dec=data['decisions'];n=len(dec)
                stride=max(1,int(-(-n//MAX_PER_SERIES)))
                picked=list(range(0,n,stride))[:MAX_PER_SERIES]
                entries.append({'run':chosen.name,'arm':arm,'seed_index':si,'series_file':f.name,
                    'series_id':int(dec[0]['series_id']),'series_len':n,'stride':stride,'picked':picked})
                for i in picked:corpus.append(dec[i])
    manifest={'rule':RULE,'entries':entries,'corpus_decision_count':len(corpus)}
    blob=json.dumps(manifest,sort_keys=True).encode()
    manifest['manifest_sha256']=hashlib.sha256(blob).hexdigest()
    return corpus,manifest


if __name__=='__main__':
    blob=json.dumps(RULE,sort_keys=True).encode()
    print(json.dumps({'rule_sha256':hashlib.sha256(blob).hexdigest(),'rule':RULE}))
