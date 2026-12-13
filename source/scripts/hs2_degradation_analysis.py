"""Analyze paired HS2 component swaps and seal the diagnosis if no repair is admitted."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,read_series,utcnow
from scripts.hs2_degradation_control import GIB,STUDY,load,publish
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_value_control import LOCK

ARMS=('legacy','continuation','leaf','both')
PAIR=('old','trained')
NAMES={'legacy':'旧续走＋旧估值','continuation':'只换续走','leaf':'只换估值为同叶终局参考','both':'两项都换',
       'recorded':'旧 S2 实际改招'}


def index(row, arm):
    if arm=='A':
        return 0
    if arm=='recorded':
        return row['recorded_index']
    return row['choices'][arm]['index']


def raw_pair(row, left, right, judge):
    i,j=index(row,left),index(row,right)
    values=row['terminal'][judge]
    if i==j:
        # Identical legal choices have zero paired difference even if a game censors.
        return np.asarray([0.,1.,0.,0.])
    aware=0; total=lower=upper=0.
    for a,b in zip(values[i],values[j],strict=True):
        if a is not None and b is not None:
            total+=a-b; aware+=1
        lower+=(a if a is not None else 0.)-(b if b is not None else 1.)
        upper+=(a if a is not None else 1.)-(b if b is not None else 0.)
    return np.asarray([total,aware,lower,upper])/len(values[i])


def contrast(cohort_rows, left, right, bootstrap, judges=PAIR, only_changed=False):
    data=defaultdict(list)
    for row in cohort_rows:
        if row['status']!='complete' or (only_changed and index(row,left)==index(row,right)):
            continue
        key=(row['cohort'],row['opponent'],row['seat'])
        data[key].append(sum(raw_pair(row,left,right,judge) for judge in judges)/len(judges))
    if not data:
        return None
    slots=sum(map(len,data.values()))
    reference=np.zeros(4); samples=np.zeros((bootstrap['bootstrap_replicates'],4))
    rng=np.random.default_rng(bootstrap['bootstrap_seed'])
    for _,rows in sorted(data.items()):
        matrix=np.asarray(rows); n=len(matrix); weight=n/slots
        reference+=weight*matrix.mean(axis=0)
        for start in range(0,len(samples),400):
            idx=rng.integers(0,n,size=(min(400,len(samples)-start),n))
            samples[start:start+len(idx)]+=weight*matrix[idx].mean(axis=1)
    finite=samples[:,1]>0
    lower=float(np.quantile(samples[:,2],.025))
    upper=float(np.quantile(samples[:,3],.975))
    return {'roots':slots, 'point':float(reference[0]/reference[1]) if reference[1] else None,
            'CI95_complete':np.quantile(samples[finite,0]/samples[finite,1],[.025,.975]).tolist() if finite.any() else None,
            'conservative_CI95':[lower,upper], 'independent_pair_coverage':float(reference[1]),
            'identification_bounds':reference[2:].tolist()}


def ranking_signs(rows):
    result={arm:Counter() for arm in ARMS}
    for row in rows:
        if row['status']!='complete':
            continue
        for i in range(len(row['actions'])):
            for j in range(i):
                signs=[]
                for judge in PAIR:
                    scores=row['terminal'][judge]; paired=[a-b for a,b in zip(scores[i],scores[j],strict=True) if a is not None and b is not None]
                    if len(paired)<3 or abs(sum(paired)/len(paired))<.125:
                        break
                    signs.append(1 if sum(paired)>0 else -1)
                if len(signs)!=2 or signs[0]!=signs[1]:
                    continue
                for arm,counter in result.items():
                    values=row['choices'][arm]['scores']; edge=values[i]-values[j]
                    counter['independent_direction_pairs']+=1
                    counter['correct_order']+=edge*signs[0]>1e-7
                    counter['ties']+=abs(edge)<=1e-7
                    counter['opposite_order']+=edge*signs[0]<-1e-7
    return result


def evaluate(rows, cfg):
    valid=[row for row in rows if row['status']=='complete']
    if not valid:
        raise ValueError('No authenticated common-world root was scored')
    baseline=cfg['statistics']
    comps = [(arm,'A') for arm in ARMS]+[('continuation','legacy'),('leaf','legacy'),('both','legacy'),('continuation','leaf')]
    if all(row['cohort']=='S2' for row in rows):
        comps.append(('recorded','A'))
    summary={}
    for left,right in comps:
        res=contrast(rows,left,right,baseline)
        hyp=contrast(rows,left,right,baseline,only_changed=True)
        summary[f'{left}-{right}']={'overall':res,'on_disagreement':hyp,'judge':{
              judge:contrast(rows,left,right,baseline,judges=(judge,)) for judge in PAIR},
              'different_actions':sum(index(r,left)!=index(r,right) for r in valid)}
    matched=Counter()
    for row in rows:
        matched.update(row['fidelity'])
    return {'total_BO3':len(rows),'valid_roots':len(valid),'statuses':Counter(row['status'] for row in rows),
            'effects':summary,'ordering':ranking_signs(valid),'factual_action_fidelity':matched,
            'decision_contexts':Counter(r['context'] for r in valid),'root_turns':Counter(r['turn'] for r in valid),
            'legacy_reproduces_recorded_choice':sum(index(r,'legacy')==index(r,'recorded') for r in valid),
            'selection_tail_coverage':sum(r['suffix_count'] for r in valid)/sum(r['suffix_total'] for r in valid)}


def decision(summary, cfg):
    gates=cfg['gates']; pooled=summary['pooled']; results={}
    for arm in ('continuation','leaf'):
        alt='leaf' if arm=='continuation' else 'continuation'
        delta=pooled['effects'][arm+'-legacy']; against_a=pooled['effects'][arm+'-A']['overall']
        vs_other=pooled['effects']['continuation-leaf']['overall']['point']
        gain=delta['overall']['point']; root=min(summary[k]['valid_roots']/summary[k]['total_BO3'] for k in ('S2','A'))
        pass_={'native_root_coverage':root>=gates['minimum_native_root_coverage'],
              'terminal_pair_coverage':delta['overall']['independent_pair_coverage']>=gates['minimum_independent_terminal_coverage'],
              'tail_coverage':arm=='continuation' or pooled['selection_tail_coverage']>=gates['selection_tail_complete_fraction'],
              'change_count':delta['different_actions']>=gates['minimum_changed_root_count'],
              'minimum_increment':gain is not None and gain>=gates['minimum_gain_over_old'],
              'positive_conservative_lower':delta['overall']['conservative_CI95'][0]>0,
              'both_judges':all(v['point'] is not None and v['point']>0 for v in delta['judge'].values()),
              'minimum_recovery_to_A':against_a['point'] is not None and against_a['point']>=gates['minimum_A_difference_point'],
              'dominates_other_single_change':vs_other is not None and vs_other*(1 if arm=='continuation' else -1)>=gates['dominance_minimum_gap_between_single_replacements']}
        results[arm]={'pass':all(pass_.values()),'gates':pass_}
    selected=[k for k,v in results.items() if v['pass']]
    if len(selected)>1:
        raise ValueError('The preregistered dominance gate cannot admit two repairs')
    return {'selected_component':selected[0] if selected else None,'admission':results}


def text_effect(value):
    x=value['point']; lower,upper=value['conservative_CI95']
    return ('—' if x is None else f'{100*x:+.2f}')+f' [{100*lower:+.2f}, {100*upper:+.2f}]'


def run_analysis():
    start=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='A_complete':
            raise ValueError('Both original and A-based diagnostic cohorts are required')
        cfg=read_json(verify(phase['protocol']))
        for item in cfg['runtime']:
            verify(item)
        records={r['cohort']:r for r in phase['runs'] if r.get('metrics')}
        rows={name:read_series(verify(r['journal'])) for name,r in records.items()}
        all_rows=rows['S2']+rows['A']
        if len(all_rows)!=128 or len({row['trajectory_sha256'] for row in all_rows})!=128:
            raise ValueError('Developing two components requires disjoint complete-source cohorts')
        summary={key:evaluate(value,cfg) for key,value in {**rows,'pooled':all_rows}.items()}
        conclusion=decision(summary,cfg)
        out=STUDY/'DIAGNOSTIC_RESULTS.json'
        atomic_json(out,{'at':utcnow(),'protocol':phase['protocol'],'summary':summary,'decision':conclusion,
            'run_receipts':phase['runs'],'independent_new_validation_BO3':0,'formal_BO3':0})
        phase['result']=ref(out)
        used=state['budget_used']
        used['cpu_job_wall_hours']+=(time.monotonic()-start)/3600
        used['new_workspace_artifacts_gib']+=out.stat().st_size/GIB
        if conclusion['selected_component']:
            publish(state,phase,'repair_admitted','Bind the one best component and preregister a fresh validation')
            print(json.dumps(conclusion),flush=True)
            return

        for run in phase['runs']:
            verify(run['attempt'])
            if run.get('metrics'):
                verify(run['metrics'])
        policy=read_json(AUTONOMY/'policy.json'); budget=policy['budget']
        assert budget['cpu_job_wall_hours_max']-used['cpu_job_wall_hours']>=budget['cpu_job_wall_hours_reserved_final']
        assert budget['executed_research_experiments_max']-used['executed_research_experiments']>=policy['stopping']['new_raw_research_runs_reserved_final']
        cost={key:used[key]-phase['baseline_budget'][key] for key in
              ('cpu_job_wall_hours','gpu_job_wall_hours','executed_research_experiments','new_workspace_artifacts_gib')}
        pooled=summary['pooled']; old=summary['S2']; row_a=summary['A']; effects=pooled['effects']
        title='没有一种单项修正达到预注册门槛。'
        lines=['# HS2 改招后的续走与叶子估值','',title,
            f'从旧 S2 真实首次改招和旧 A 可比较局面各抽 64 场，分别有 {old["valid_roots"]}、{row_a["valid_roots"]} 个可完成的原生根。'
            '每个完整来源只用一个局面。两轴共享候选、短分支预算、原先验、后验和配对随机世界。', '',
            '| 选择策略 | 试验中相对 A 的模拟终局差 | 相对旧搜索的增量 |',
            '|---|---:|---:|']
        for name in ARMS:
            left=text_effect(effects[name+'-A']['overall'])
            right='—' if name=='legacy' else text_effect(effects[name+'-legacy']['overall'])
            lines.append(f'| {NAMES[name]} | {left} | {right} |')
        lines.extend(['','单位为百分点，括号为计入截断的 95% 保守区间。全部共同根均纳入；行动不变时差为零。',
            f'旧 S2 回放实际首改招相对 A 的离线终局差是 {text_effect(old["effects"]["recorded-A"]["overall"])}。'
            f'旧搜索重建后在 {old["legacy_reproduces_recorded_choice"]}/{old["valid_roots"]} 个根与历史实际改招相同。'
            '旧 Linux 原始模拟随机流不可恢复。本地 Windows 使用预注册共用随机流，保留历史动作作为单独对照。',''])
        if pooled['ordering']['legacy']['independent_direction_pairs']:
            n=pooled['ordering']['legacy']['independent_direction_pairs']
            order='、'.join(f'{NAMES[name]} {pooled["ordering"][name]["correct_order"]}/{n}' for name in ARMS)
            lines.append(f'在两套终局评估均支持方向且有足够配对的候选比较中，排序正确数是 {order}。')
        f=row_a['factual_action_fidelity']; opp=pooled['factual_action_fidelity']
        lines.extend([f'在 A 历史轨迹上，旧规则续走与实际 A 的动作一致 {f["ours_legacy_matches_factual"]}/{f["ours_compared"]}。'
                      f'对手的旧规则响应与事实一致 {opp["opponent_legacy_matches_factual"]}/{opp["opponent_compared"]}，'
                      f'固定学习回应一致 {opp["opponent_aligned_matches_factual"]}/{opp["opponent_compared"]}。'
                      '这些比率来自同一已发生的观测，反事实收益另用独立随机世界评估。', '',
                      f'同叶终局用于诊断叶子排序，其完成比例为 {pooled["selection_tail_coverage"]:.2%}。'
                      '候选选择后另开终局世界评分。评估终点为模拟单局，受两套固定续走策略和公开先验制约。','',
                      '按预注册停止。未改变生产策略，新增独立留出 BO3 和正式 BO3 均为 0。', '',
                      f'实际消耗 {cost["cpu_job_wall_hours"]:.3f} CPU 小时、{cost["gpu_job_wall_hours"]:.3f} GPU 小时。'])
        report=STUDY/'REPORT.md'
        with report.open('x',encoding='utf-8',newline='\n') as stream:
            stream.write('\n'.join(lines)+'\n')
        end=STUDY/'CLOSURE.json'
        atomic_json(end,{'at':utcnow(),'status':'no_single_candidate_admitted','results':phase['result'],'report':ref(report),
            'runtime':ref(Path(__file__).resolve()),'preregistration':phase['protocol'],'formal_BO3':0,
            'new_independent_BO3':0,'actual_budget':cost,'preserved_runs':phase['runs']})
        phase.update(closure=ref(end),report=ref(report))
        used['new_workspace_artifacts_gib']+=(end.stat().st_size+report.stat().st_size)/GIB
        publish(state,phase,'closed_no_candidate','The prespecified evidence did not justify one repair')
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8') as file:
            file.write('\nHS2 续走与叶子估值诊断已结案。见 [报告](activations/HS2-scale-prediction-20261116/continuation-value-20261128/REPORT.md)。\n')
        print(json.dumps({'closure':phase['closure'],'paired_native_roots':pooled['valid_roots'],'decision':conclusion}),flush=True)


if __name__=='__main__':
    run_analysis()
