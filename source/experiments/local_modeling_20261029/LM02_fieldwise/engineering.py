"""Finite local differential acceptance; one protected job at a time."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,atomic,sha
from execute_science import job


def main():
    if not read(ROOT/'reports/FEATURE_AUDIT.json')['passed']:raise ValueError('Feature audit not passed')
    results=read(ROOT/'reports/ARM_CORRECTNESS.json') if (ROOT/'reports/ARM_CORRECTNESS.json').exists() else {}
    cal=read(ROOT/'reports/CALIBRATIONS.json') if (ROOT/'reports/CALIBRATIONS.json').exists() else {}
    for arm in ('M1','M2','B0'):
        if arm in results:continue
        run,m=job(read(ROOT/f'configs/correctness-{arm}.json'),300,f'correctness-{arm}')
        if not m.get('passed'):raise ValueError('Actual model correctness failed')
        results[arm]={'run':run.name,'sha256':sha(run/'metrics.json'),'metrics':m}
    atomic(ROOT/'reports/ARM_CORRECTNESS.json',results)
    for arm in ('M1','M2','B0'):
        if arm in cal:continue
        config=read(ROOT/f'configs/calibration-{arm}.json');segments=[];previous=[]
        for p in sorted((ROOT/'runs').iterdir()):
            c=read(p/'config.json')
            if c.get('mode')=='calibration' and c.get('arm')==arm:previous.append(p)
        if previous:
            p=previous[-1]
            if not (p/'terminal.json').exists():raise ValueError('Prior calibration identity not terminal')
            t=read(p/'terminal.json');m=read(p/'metrics.json')
            if t['reason']!='TR12_local_priority' or t['returncode']!=0:raise ValueError('Prior calibration needs explicit reconciliation')
            ref=read(p/'checkpoints.json')['points'][-1]
            if sha(ROOT/ref['path'])!=ref['sha256']:raise ValueError('Prior calibration full state changed')
            restore=dict(config,mode='restore',resume_checkpoint=ref)
            rr,rm=job(restore,180,f'restore-{arm}-after-priority')
            if not rm.get('passed'):raise ValueError('Interrupted full-state restore failed')
            config['resume_checkpoint']=ref;segments=[p.name for p in previous]
        run,m=job(config,300,f'calibration-{arm}')
        if m.get('new_unique',0)<=0 or not m.get('latest_checkpoint'):raise ValueError('No successful calibration coverage')
        cal[arm]={'run':run.name,'segments':segments+[run.name],'metrics':m,'latest_checkpoint':m['latest_checkpoint']}
        atomic(ROOT/'reports/CALIBRATIONS.json',cal)
    restores={}
    for arm in ('M1','M2','B0'):
        config=read(ROOT/f'configs/correctness-{arm}.json');config.update(mode='restore',resume_checkpoint=cal[arm]['latest_checkpoint'])
        run,m=job(config,180,f'restore-{arm}')
        if not m.get('passed'):raise ValueError('CUDA full-state restore failed')
        restores[arm]={'run':run.name,'metrics':m,'sha256':sha(run/'metrics.json')}
        atomic(ROOT/'reports/CUDA_RESTORES.json',restores)
    assignments=[dict(opponent=o,seat=s,seed=2026102910+i*2+s,sample_index=s,replicate=0) for i,o in enumerate(('lucario','alakazam','archaludon')) for s in (0,1)]
    c=read(ROOT/'configs/correctness-M1.json');c.update(mode='evaluate',engineering_only=True,resume_checkpoint=cal['M1']['latest_checkpoint'],assignments=assignments)
    run,m=job(c,300,'development-mechanism-check')
    if not m.get('complete') or m.get('BO3')!=6:raise ValueError('New development mechanism sample incomplete')
    coverage={}
    for row in read(run/'outcomes.json'):
        c=row['feature_coverage'];n=sum(v for k,v in c.items() if k!='not_manual_attach')
        ratio=c.get('supported',0)/max(1,n)
        if n<10 or ratio<.8:raise ValueError('Fresh development coverage failed')
        coverage[f"{row['assignment']['opponent']}/seat{row['learner_seat']}"]={'candidates':n,'fraction':ratio}
    atomic(ROOT/'reports/FRESH_DEVELOPMENT_COVERAGE.json',dict(passed=True,run=run.name,BO3=6,coverage=coverage,engineering_only=True))
    atomic(ROOT/'reports/ENGINEERING_COMPLETE.json',dict(passed=True,correctness=results,restores=restores,development_run=run.name))
    print(json.dumps({'engineering_complete':True}),flush=True)

if __name__=='__main__':main()
