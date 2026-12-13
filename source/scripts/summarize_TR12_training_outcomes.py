"""Descriptive training outcomes only; never an independent strength test."""
import json,sys,time
from collections import Counter,defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_compressed import verify_archive

def main():
    start=time.monotonic();s=read_json(ROOT/'research/autonomy/state.json');series={}
    for member in s['forward_phases']['TR12']['training_run_ids']:
        archive=ROOT/'runs'/member/'online-archive'
        for p in (archive/member/'acks').glob('*.json'):
            ack=read_json(p)
            if not ack['object'].startswith('series/'):continue
            row=json.loads(verify_archive(archive,ack,collect=True));sid=row['series_id']
            if sid in series:assert series[sid]['trajectory_sha256']==row['trajectory_sha256']
            else:series[sid]=row
    assert len(series)==366 and 472 not in series
    groups=defaultdict(list)
    for row in series.values():groups[int(row['policy_version'])].append(row)
    results=[]
    for version,rows in sorted(groups.items()):
        rewards=[r['rewards'][r['learner_seat']] for r in rows]
        wins=sum(x>0 for x in rewards);draws=sum(x==0 for x in rewards);losses=sum(x<0 for x in rewards)
        assert wins+draws+losses==len(rows)
        results.append({'policy_version_during_collection':version,'BO3':len(rows),'games':sum(r['rounds'] for r in rows),
            'sampled_decisions':sum(r['learner_decisions'] for r in rows),'wins':wins,'draws':draws,'losses':losses,
            'descriptive_BO3_score':(wins+.5*draws)/len(rows),'learner_seat_counts':dict(Counter(r['learner_seat'] for r in rows)),
            'opponents':dict(Counter(r['opponent_identity']['id'] for r in rows))})
    out=ROOT/'research/autonomy/TR12-training-outcomes-descriptive.json';assert not out.exists()
    atomic_json(out,{'at':utcnow(),'unique_new_complete_BO3':366,'policy_versions':results,
        'independent_evaluation':False,'strength_or_checkpoint_selection_claim':False,
        'limitations':['The same fixed opponent provided training feedback. These varying small batches are on-policy training observations.',
            'Version15 outcomes come from37 pending BO3 whose6807 decisions were not optimized.',
            'Do not treat changing batch win rates as independent gain or select among checkpoints.'],
        'CPU_seconds':time.monotonic()-start})
    process=ROOT/'research/autonomy/TR12-process-analysis.json';m=read_json(process)
    m['descriptive_training_outcomes']={'path':out.relative_to(ROOT).as_posix(),'sha256':sha256(out)};atomic_json(process,m)
    print({'report':str(out),'versions':results})
if __name__=='__main__':main()
