"""NV01 frozen analysis: six equal-weight paired training seeds, honest branches."""
import json,sys,collections
from pathlib import Path
from fractions import Fraction
import numpy as np
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,atomic

T_CRIT_DF5_975=2.570582
OPPONENTS=('lucario','alakazam','archaludon')


def collect():
    evals=collections.defaultdict(list);failures=[];usage=[]
    for run in sorted((ROOT/'runs').iterdir()):
        if not (run/'config.json').exists():continue
        config=read(run/'config.json');terminal=read(run/'terminal.json') if (run/'terminal.json').exists() else None
        if terminal:usage.append(terminal)
        if config.get('mode')=='evaluate' and not config.get('engineering_only') and (run/'outcomes.json').exists():
            rows=read(run/'outcomes.json')
            evals[(config['replicate'],config['arm'])].extend(rows)
            failures.extend({'run':run.name,'arm':config['arm'],'seed_index':config['replicate'],
                'opponent':r['assignment']['opponent'],'sample_index':r['assignment']['sample_index'],
                'series_id':r.get('series_id')} for r in rows if r['score']==0)
    return evals,failures,usage


def validate(evals,seeds,S=300):
    problems=[]
    for seed_index in seeds:
        for arm in ('B0','M1'):
            counts={}
            rows=evals.get((seed_index,arm),[])
            if len(rows)!=S:problems.append(f'seed{seed_index}/{arm}: {len(rows)} BO3 != {S}')
            for row in rows:
                a=row['assignment']
                if row['score'] not in (0.,0.5,1.):problems.append(f'seed{seed_index}/{arm}: invalid score {row["score"]}')
                key=(a['opponent'],a['sample_index'])
                if key in counts:problems.append(f'seed{seed_index}/{arm}: duplicate identity {key}')
                counts[key]=1
            for opponent in OPPONENTS:
                n=[r for r in rows if r['assignment']['opponent']==opponent]
                if len(n)!=100:problems.append(f'seed{seed_index}/{arm}/{opponent}: {len(n)} != 100')
                seats=collections.Counter(r['learner_seat'] for r in n)
                if seats[0]!=50 or seats[1]!=50:problems.append(f'seed{seed_index}/{arm}/{opponent}: seats {dict(seats)}')
    return problems


def seed_mean(rows):
    return Fraction(sum(int(r['score']*2) for r in rows),2*len(rows))


def stratified_bootstrap(evals,seeds,resamples=20000,bootstrap_seed=20261031):
    rng=np.random.default_rng(bootstrap_seed)
    strata=[]
    for seed_index in seeds:
        for opponent in OPPONENTS:
            for seat in (0,1):
                a=np.asarray([int(r['score']*2) for r in evals[(seed_index,'M1')] if r['assignment']['opponent']==opponent and r['learner_seat']==seat],dtype=np.int64)
                b=np.asarray([int(r['score']*2) for r in evals[(seed_index,'B0')] if r['assignment']['opponent']==opponent and r['learner_seat']==seat],dtype=np.int64)
                if not len(a) or not len(b):return {'complete':False,'reason':'missing_stratum',**{'stratum':(seed_index,opponent,seat)}}
                strata.append((seed_index,a,b))
    seeds_unique=sorted({s for s,_,_ in strata})
    draws=np.zeros(resamples,dtype=np.float64)
    for si,seed_index in enumerate(seeds_unique):
        s_strata=[(a,b) for s,a,b in strata if s==seed_index]
        per=np.zeros(resamples,dtype=np.float64)
        for a,b in s_strata:
            ia=rng.integers(0,len(a),size=(resamples,len(a)));ib=rng.integers(0,len(b),size=(resamples,len(b)))
            # a stores 2*score; divide by 2 for score units, then mean over the
            # 6 strata of the seed and equal weight across seeds.
            per+=((a[ia].mean(1)-b[ib].mean(1))/2)/6
        draws+=per/len(seeds_unique)
    lo,hi=np.quantile(draws,[.025,.975])
    point=float(np.mean([float(np.mean([np.mean([r['score'] for r in evals[(s,'M1')]] )-np.mean([r['score'] for r in evals[(s,'B0')]]) for s in seeds_unique]))]))
    return {'complete':True,'gain':point,'ci95':[float(lo),float(hi)],'resamples':resamples,'unit':'complete BO3 within seed/opponent/seat strata; equal weight per seed; SCORE units (2x-scale bug of the first night run fixed 20261031)',
        'method':'independent-arm stratified bootstrap, 36 strata, equal training-seed weighting','paired_native_games':False}


def analyze(seeds):
    evals,failures,usage=collect()
    problems=validate(evals,seeds)
    complete=not problems
    per_seed={};point=Fraction(0);t_ds=[]
    if complete:
        for seed_index in seeds:
            m1=seed_mean(evals[(seed_index,'M1')]);b0=seed_mean(evals[(seed_index,'B0')])
            d=m1-b0;per_seed[seed_index]={'M1':float(m1),'B0':float(b0),'diff':float(d),'diff_fraction':[d.numerator,d.denominator]}
            point+=d/len(seeds);t_ds.append(float(d))
    t_ds=np.asarray(t_ds) if t_ds else np.asarray([0.0,0.0])
    t_mean=float(t_ds.mean());t_sd=float(t_ds.std(ddof=1)) if len(t_ds)>1 else 0.0
    t_half=T_CRIT_DF5_975*t_sd/(max(len(t_ds),2)**.5)
    boot=stratified_bootstrap(evals,seeds) if complete else {'complete':False,'reason':'validation_problems'}
    per_opp={};per_seat={0.:0.,1.:0.}
    if complete:
        for opponent in OPPONENTS:
            for seat in (0,1):
                a=Fraction(0);b=Fraction(0)
                for seed_index in seeds:
                    a+=seed_mean([r for r in evals[(seed_index,'M1')] if r['assignment']['opponent']==opponent and r['learner_seat']==seat])/len(seeds)
                    b+=seed_mean([r for r in evals[(seed_index,'B0')] if r['assignment']['opponent']==opponent and r['learner_seat']==seat])/len(seeds)
                per_seat[float(seat)]+=float(a-b)/len(OPPONENTS)
            a=Fraction(0);b=Fraction(0)
            for seed_index in seeds:
                a+=seed_mean([r for r in evals[(seed_index,'M1')] if r['assignment']['opponent']==opponent])/len(seeds)
                b+=seed_mean([r for r in evals[(seed_index,'B0')] if r['assignment']['opponent']==opponent])/len(seeds)
            per_opp[opponent]=float(a-b)
    directions=sum(1 for v in per_seed.values() if v['diff']>0)
    # Seed-level cluster bootstrap: resample the six seed diffs; honest view of
    # training-seed uncertainty that many-BO3 stratification cannot show.
    rng2=np.random.default_rng(20261031+1);dv=np.asarray(t_ds)
    cluster=np.array([dv[rng2.integers(0,len(dv),len(dv))].mean() for _ in range(20000)])
    clo,chi=np.quantile(cluster,[.025,.975])
    result={'complete':complete,'problems':problems,'seeds':seeds,
        'mean_diff':float(point),'mean_diff_fraction':[point.numerator,point.denominator],
        'per_seed':per_seed,'per_opponent_diff':per_opp,'per_seat_diff':per_seat,
        'bootstrap':boot,'t_interval':{'mean':t_mean,'sd':t_sd,'half_width':t_half,'ci95':[t_mean-t_half,t_mean+t_half],'df':len(t_ds)-1},
        'seed_cluster_bootstrap':{'ci95':[float(clo),float(chi)],'note':'resampled 6 seed diffs'},
        'positive_direction_seeds':directions,'total_BO3':sum(len(v) for v in evals.values()),
        'failure_BO3_count':len(failures)}
    if complete:
        lo_b,hi_b=result['bootstrap']['ci95'];lo_t,hi_t=result['t_interval']['ci95']
        reliability=True
        if lo_b>0 and lo_t>0 and directions>=5 and reliability:
            verdict='positive_confirmed_recommend_integration'
        elif hi_b<0 and hi_t<0:
            verdict='regression_do_not_integrate'
        elif lo_b<=0<=hi_b or lo_t<=0<=hi_t or directions<3:
            verdict='not_established_do_not_integrate_tomorrow'
        else:
            verdict='not_established_do_not_integrate_tomorrow'
        result['verdict']=verdict
    else:
        result['verdict']='experiment_incomplete_or_invalid_no_valid_conclusion'
    atomic(ROOT/'reports/NV01_RESULTS.json',result)
    return result,failures,usage


def md_report(result,failures,usage):
    lines=['# NV01 夜间验证报告：M1 逐字段附能后果建模 vs B0\n']
    lines.append(f"结论判定：**{result['verdict']}**\n")
    if result['complete']:
        lines.append(f"六种子等权平均差 M1−B0：**{result['mean_diff']:+.4f}**（BO3 得分，满分1）\n")
        b=result['bootstrap'];t=result['t_interval']
        lines.append(f"分层 bootstrap 95% CI：[{b['ci95'][0]:+.4f}, {b['ci95'][1]:+.4f}]；六种子差 t 区间（df=5）：[{t['ci95'][0]:+.4f}, {t['ci95'][1]:+.4f}]\n")
        lines.append('| 种子 | M1 | B0 | 差 |方向|\n|---:|---:|---:|---:|:--:|')
        for s,v in result['per_seed'].items():
            lines.append(f"| {s} | {v['M1']:.4f} | {v['B0']:.4f} | {v['diff']:+.4f} |{'+' if v['diff']>0 else '0' if v['diff']==0 else '-'}|")
        lines.append(f"\n正向种子数：{result['positive_direction_seeds']}/6\n")
        lines.append('| 对手 | M1−B0 |\n|---|---:|')
        for o,v in result['per_opponent_diff'].items():lines.append(f"| {o} | {v:+.4f} |")
        lines.append(f"\n失败（得0）BO3 数：{result['failure_BO3_count']}（全部保留）\n")
    else:
        lines.append(f"未完成/存在问题：{result['problems'][:10]}\n")
    lines.append('\n限制：本实验无法完全拆分“特征语义”与“新增可训练分支”的贡献；B0 为残差禁用而非等容量无语义对照；开发面板为历史复用对手；native 环境无 seed 接口，不宣称逐局配对复现。\n')
    return '\n'.join(lines)


def main():
    protocol=read(ROOT/'PROTOCOL.json')
    # Evaluation configs key replicates by seed index 1..6, not the raw seed value.
    seeds=list(range(1,len(protocol['seeds'])+1))
    result,failures,usage=analyze(seeds)
    result['seed_values']={str(i+1):s for i,s in enumerate(protocol['seeds'])}
    (ROOT/'reports/NV01_REPORT.md').write_text(md_report(result,failures,usage),encoding='utf-8')
    atomic(ROOT/'reports/NV01_RESULTS.json',result)
    atomic(ROOT/'reports/resource_usage.json',{'runs':usage,'gpu_job_seconds':sum(x['gpu_job_seconds'] for x in usage),
        'cpu_job_seconds':sum(x['cpu_job_seconds'] for x in usage),'peak_RSS_bytes':max([x['peak_RSS_bytes'] for x in usage] or [0]),
        'peak_GPU_temperature_C':max([x['peak_GPU_temperature_C'] for x in usage] or [0]),'charge_to_mainline':False})
    print(json.dumps({'verdict':result['verdict'],'complete':result['complete'],'mean_diff':result.get('mean_diff')},ensure_ascii=False))


if __name__=='__main__':main()
