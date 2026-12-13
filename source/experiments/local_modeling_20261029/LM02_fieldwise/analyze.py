"""Frozen complete-BO3 stratified analysis and honest branch reports."""
from pathlib import Path
import sys,json,collections
from fractions import Fraction
from math import lcm
import numpy as np
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,atomic,sha


def comparison(candidate,baseline,seed=20261029,resamples=20000):
    rng=np.random.default_rng(seed);draw=np.zeros(resamples,dtype=np.int64);point=Fraction(0);strata=[];denominator=1
    for opponent in ('lucario','alakazam','archaludon'):
        for seat in (0,1):
            a=np.asarray([x['score'] for x in candidate if x['assignment']['opponent']==opponent and x['learner_seat']==seat])
            b=np.asarray([x['score'] for x in baseline if x['assignment']['opponent']==opponent and x['learner_seat']==seat])
            if not len(a) or not len(b):return {'complete':False,'gain':None,'ci95':None,'reason':'missing_opponent_seat_stratum'}
            if not (np.isin(a,[0,.5,1]).all() and np.isin(b,[0,.5,1]).all()):raise ValueError('Invalid complete-BO3 score')
            a=(a*2).astype(np.int64);b=(b*2).astype(np.int64)
            delta=Fraction(int(a.sum()),2*len(a))-Fraction(int(b.sum()),2*len(b));point+=delta/6
            common=lcm(denominator,len(a),len(b))
            if common>10**12:raise ValueError('Unsupported bootstrap integer denominator')
            draw*=common//denominator;denominator=common
            draw+=a[rng.integers(0,len(a),size=(resamples,len(a)))].sum(1)*(common//len(a))-b[rng.integers(0,len(b),size=(resamples,len(b)))].sum(1)*(common//len(b))
            strata.append({'opponent':opponent,'seat':seat,'candidate_BO3':len(a),'B0_BO3':len(b),'gain':float(delta)})
    return {'complete':True,'gain':float(point),'ci95':np.quantile(draw.astype(np.float64)/(12*denominator),[.025,.975]).tolist(),'resamples':resamples,
            'method':'independent complete BO3 opponent/seat stratified bootstrap','paired_native_games':False,'strata':strata}


def analyze():
    training=[];evals=collections.defaultdict(list);failures=[];usage=[]
    for run in sorted((ROOT/'runs').iterdir()):
        if not (run/'config.json').exists():continue
        config=read(run/'config.json');metrics=read(run/'metrics.json') if (run/'metrics.json').exists() else None
        terminal=read(run/'terminal.json') if (run/'terminal.json').exists() else None
        if terminal:usage.append(terminal)
        if config['mode']=='train':training.append({'run':run.name,'config':config,'metrics':metrics,'terminal':terminal})
        if config['mode']=='evaluate' and not config.get('engineering_only'):
            if (run/'outcomes.json').exists():
                rows=read(run/'outcomes.json');evals[(config['replicate'],config['arm'])].extend(rows)
                failures.extend({'run':run.name,'arm':config['arm'],'replicate':config['replicate'],'summary':r} for r in rows if r['score']==0)
    contrasts={}
    for replicate in sorted({key[0] for key in evals}):
        baseline=evals.get((replicate,'B0'),[])
        for arm in ('M1','M2'):
            candidate=evals.get((replicate,arm),[])
            if candidate:contrasts[f'{replicate}/{arm}']=comparison(candidate,baseline)
    result={'status':'in_progress_or_inconclusive','training':training,
        'evaluation':{f'{seed}/{arm}':{'BO3':len(rows),'score':float(np.mean([r['score'] for r in rows])),'outcomes':rows}
                      for (seed,arm),rows in evals.items()},'contrasts':contrasts,
        'promotion_eligible':False,'final_holdout_accessed':False,'science_claim':'No improvement claim before all frozen samples and replication gates are met.'}
    atomic(ROOT/'reports/results.json',result)
    resource={'runs':usage,'gpu_job_seconds':sum(x['gpu_job_seconds'] for x in usage),'cpu_job_seconds':sum(x['cpu_job_seconds'] for x in usage),
        'peak_RSS_bytes':max([x['peak_RSS_bytes'] for x in usage] or [0]),'peak_GPU_temperature_C':max([x['peak_GPU_temperature_C'] for x in usage] or [0]),
        'charge_to_TR12':False,'local_compute_budget_cap':None,'CPU_temperature_C':None,'CPU_temperature_reason':'not_exposed_by_current_sensor_API'}
    atomic(ROOT/'reports/resource_usage.json',resource)
    lines=['# 本地失败 BO3 审阅\n','以下只使用当时公开观察；选取每个候选前 10 个失败 BO3，不删除任何失败记录。\n']
    for arm in ('M1','M2'):
        cases=[x for x in failures if x['arm']==arm][:10]
        lines.append(f'## {arm}：{len(cases)} 个已记录失败案例\n')
        for x in cases:
            s=x['summary'];lines.append(f"- {x['run']} / series {s['series_id']} / {s['assignment']['opponent']} / seat {s['learner_seat']}：完整 BO3 得分 0；公开时序文件 {s.get('public_trace_path','未生成')}。\n")
        if not cases:lines.append('尚无科学评测失败 BO3；不填造案例。\n')
    (ROOT/'reports/failure_cases.md').write_text('\n'.join(lines),encoding='utf-8')
    return result


if __name__=='__main__':
    result=analyze();print(json.dumps({'training_runs':len(result['training']),'evaluation_counts':{k:v['BO3'] for k,v in result['evaluation'].items()},'contrasts':result['contrasts']},indent=2))
