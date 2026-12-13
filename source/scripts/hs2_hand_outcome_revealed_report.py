"""Use the same pre-registered primary readout with the common revealed-hand heads."""
from collections import Counter, defaultdict
import gzip
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from scripts import hs2_hand_outcome_report as base
from scripts.hs2_hand_outcome_revealed_fit import load_heads, predictions
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_register import ref, verify


def revealed_readout(result_path):
    receipt=read_json(result_path)
    report=read_json(verify(receipt['prediction_report']))
    counts=Counter()
    cells=defaultdict(list)
    with gzip.open(verify(report['raw_paired_frames']),'rt',encoding='utf-8') as reader:
        for line in reader:
            source=json.loads(line)
            for frame in source['frames']:
                revealed=frame['public_revealed_count']
                counts.update(frames=1,with_public_identities=bool(revealed),truth_audit_mismatch=frame['public_revealed_mismatch'])
                unknown=frame['public_hand_count']-revealed
                group='0' if unknown==0 else '1–2' if unknown<=2 else '3–5' if unknown<=5 else '6+'
                y=frame['relative_wdl']
                a,b=(frame['WDL'][arm] for arm in ('off','truth'))
                brier=sum((z-float(i==y))**2-(w-float(i==y))**2 for i,(z,w) in enumerate(zip(a,b,strict=True)))
                log=math.log(max(b[y],1e-12))-math.log(max(a[y],1e-12))
                cells[group].append((source['episode_id'],frame['weight'],brier,log))
    out=result_path.parent/'PUBLIC_REVEALED_AUDIT.json'
    values=[]
    for group,rows in sorted(cells.items()):
        total=sum(r[1] for r in rows)
        values.append({'unseen_current_card_count':group,'frames':len(rows),'BO3':len({r[0] for r in rows}),
          'Brier_gain':sum(r[1]*r[2] for r in rows)/total,'log_loss_gain':sum(r[1]*r[3] for r in rows)/total})
    atomic_json(out,{'at':utcnow(),'paired_forecast':receipt['prediction_report'],'counts':counts,
        'exploratory_buckets':values,'audit_truth_never_changes_public_inputs_or_case_admission':True})
    receipt['public_revealed_audit']=ref(out)
    atomic_json(result_path,receipt)


if __name__=='__main__':
    base.load_heads=load_heads
    base.predictions=predictions
    cfg=Path(sys.argv[1]).resolve()
    base.run(cfg)
    revealed_readout(cfg.parent/'RESULT.json')
