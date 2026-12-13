"""Seal the HS2 perspective diagnosis once both complete-source audits agree."""
from collections import Counter
import gzip
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def verify_training_label_route(protocol, old_file, independent_file):
    """Exercise the archived training label generator against authenticated winners."""
    from hs2_perspective_audit import load_json, verified

    cfg = load_json(protocol)
    sys.path.insert(0,str(ROOT/cfg['snapshot_root']))
    from ptcg_lab.hs1_replay_labels import extract_aligned

    result = {}
    for label, sources in (('old', old_file), ('independent', independent_file)):
        subjects = load_json(sources)['subjects']
        sample = [next(row for row in subjects if row['candidate_seat']==seat and row['opponent_id']==opponent)
                  for opponent in sorted({row['opponent_id'] for row in subjects})[:2] for seat in (0,1)]
        counts = Counter()
        for subject in sample:
            source = verified(subject['source'])
            with gzip.open(source,'rt',encoding='utf-8') as stream:
                replay = json.load(stream)
            ident = subject['source']['sha256']
            replay['info'] = {**replay.get('info',{}),'EpisodeId':ident}
            labels, summary = extract_aligned(replay,ident)
            winners = {game['round']:game['winner'] for game in subject['games']}
            assert [game['winner'] for game in summary['complete_games']] == list(winners.values())
            for actor, target in labels:
                seat = actor['observation']['current']['yourIndex']
                winner = winners[actor['round']]
                expected = 1 if winner==2 else 2 if winner==seat else 0
                counts[str(seat)+'/'+str(expected)] += 1
                if target['game_outcome']!=expected or actor['seat']!=seat:
                    raise ValueError('Original HS2 data preparation uses a different class convention')
        result[label] = {'complete_BO3':len(sample),'actor_relative_class_counts':counts,'mismatches':0}
    print(json.dumps(result))


def main():
    sys.path.insert(0,str(ROOT))
    from ptcg_lab.fo_v2.durable import exclusive
    from ptcg_lab.io import atomic_json, read_json, read_series, utcnow
    from scripts.hs2_perspective_control import STUDY, load, publish
    from scripts.hs4_register import AUTONOMY, ref, verify
    from scripts.hs4_value_control import LOCK

    start=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='independent_complete':
            raise ValueError('The independent perspective audit is incomplete')
        cfg=read_json(verify(phase['protocol']))
        support=read_json(verify(phase['support_runtime'])) if phase.get('support_runtime') else {'files':[]}
        for item in [*(entry['copy'] for entry in cfg['original_files']),*support['files']]:
            verify(item)
        runs={row['mode']:row for row in phase['runs'] if row.get('metrics')}
        audits={mode:read_json(verify(detail['metrics'])) for mode,detail in runs.items()}
        old,ind=audits['old'],audits['independent']
        counts={mode:len(data['chronological_source_sha256']) for mode,data in audits.items()}
        assert counts=={'old':64,'independent':64}
        old_keys=set(old['chronological_source_sha256']); independent_keys=set(ind['chronological_source_sha256'])
        assert len(old_keys)==len(independent_keys)==64 and not old_keys&independent_keys
        assert not (old_keys|independent_keys)&set(cfg['training_validation_test_trajectory_exclusions'])
        cells={'0/ours','0/opponent','1/ours','1/opponent'}
        for mode,data in audits.items():
            journal=read_series(verify(runs[mode]['source_checks']))
            assert {r['chronological_source_sha256'] for r in journal}==set(data['chronological_source_sha256'])
            assert len(journal)==64 and set(data['cells'])==cells
            assert all(c['actual_terminal']>0 and c['factual_nonterminal']>0 and c['native_nonterminal']>0 for c in data['cells'].values())
            assert data['ranking']['completed_grids']>=100
            assert data['ranking']['S2_wrong_view_would_change_action']>0
            errors={key:value for item in [data['ranking'],*data['cells'].values()] for key,value in item.items() if key.endswith('_mismatch') and value}
            if errors or data['first_mismatches']:
                raise ValueError(f'Quarantine a possible reproduced perspective defect before changing any scorer: {errors}')
        independent_subjects=verify(runs['independent']['new_sources'])
        independent=read_json(independent_subjects)
        for key in ('official_manifest','official_archive','official_journal'):
            verify(independent[key])
        assert ind['ranking']['parity_calls_original_A']>0
        env={**__import__('os').environ,'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','PYTHONDONTWRITEBYTECODE':'1'}
        args=[sys.executable,'-B',str(Path(__file__).resolve()),'labels',str(verify(phase['protocol'])),
              str(verify(cfg['original_S2_sources'])),str(independent_subjects)]
        label_result=subprocess.run(args,cwd=ROOT,env=env,check=True,capture_output=True,timeout=120,encoding='utf-8')
        labels=json.loads(label_result.stdout)
        history=read_json(verify(cfg['original_search_result']))
        limits=read_json(AUTONOMY/'policy.json'); budget=limits['budget']; used=state['budget_used']
        assert budget['cpu_job_wall_hours_max']-used['cpu_job_wall_hours']>=budget['cpu_job_wall_hours_reserved_final']
        assert budget['executed_research_experiments_max']-used['executed_research_experiments']>=limits['stopping']['new_raw_research_runs_reserved_final']
        for run in phase['runs']:
            verify(run['attempt'])
        cost={key:used[key]-phase['baseline_budget'][key] for key in
              ('cpu_job_wall_hours','gpu_job_wall_hours','executed_research_experiments','new_workspace_artifacts_gib')}
        cost['cpu_job_wall_hours']+=(time.monotonic()-start)/3600
        lines=['# HS2 搜索的胜负视角复核','',
               '结论为未复现胜负视角错误。用原 S2 的权重、原叶子评分和动作比较字节，复核 64 场旧 S2 及 64 场新采集的独立 A 对局。每批包含八个原面板对手，两席等量。', '',
               '| 我方物理席位 | 叶子行动方 | 真实终局（旧／新） | 回放非终局（旧／新） | 原生搜索非终局（旧／新） | 错误数 |',
               '|---:|---|---:|---:|---:|---:|']
        for seat in (0,1):
            for role,name in (('ours','我方'),('opponent','对手')):
                key=f'{seat}/{role}'
                a,b=old['cells'][key],ind['cells'][key]
                lines.append(f'| {seat} | {name} | {a["actual_terminal"]}／{b["actual_terminal"]} | '
                             f'{a["factual_nonterminal"]}／{b["factual_nonterminal"]} | '
                             f'{a["native_nonterminal"]}／{b["native_nonterminal"]} | 0 |')
        a,b=old['ranking'],ind['ranking']
        lines.extend(['', f'原代码完成 {a["completed_grids"]} 个旧来源和 {b["completed_grids"]} 个新来源原生搜索网格。'
            '真实终局按引擎给出的物理胜者计分。非终局模型输出按当前行动方定义输、平、赢。当前行动方为对手时交换输赢，平局不变。'
            '独立重算用同一候选、分支概率和权重核对均匀及后验两种比较，均与原动作相符。', '',
            f'故意把叶子留在当前行动方视角，会令后验搜索在 {a["S2_wrong_view_would_change_action"]} 个旧网格和 '
            f'{b["S2_wrong_view_would_change_action"]} 个新网格中改选。还用真实终局构造行动方交换和和局探针，核对终局不依赖当前行动方。'
            f'原训练标签生成器在两批各四个认证完整来源上复算，所有标签均与各自行动方的事实胜负一致。', '',
            f'旧／新分别有 {a.get("incompatible_prior",0)}／{b.get("incompatible_prior",0)} 个抽样根缺少合法公共先验，'
            '这些根按原代码回退。离线原生分支由本机 Windows 引擎重建。旧正式作业在 Linux 运行，缺少原始原生 RNG 与逐分支日志。', '',
            '按授权条件结案。视角代码和权重保持原字节，新增正式强度 BO3 为 0。', '',
            f'实际消耗 {cost["cpu_job_wall_hours"]:.3f} CPU 小时、{cost["gpu_job_wall_hours"]:.3f} GPU 小时。'])
        report=STUDY/'REPORT.md'
        with report.open('x',encoding='utf-8',newline='\n') as stream:
            stream.write('\n'.join(lines)+'\n')
        proof=STUDY/'CLOSURE.json'
        atomic_json(proof,{'at':utcnow(),'status':'no_reproducible_perspective_error','inputs':phase['protocol'],
            'report':ref(report),'runtime':ref(Path(__file__).resolve()),'original_and_independent_disjoint':True,
            'training_label_replay_probe':labels,'old_audit':phase['old_audit'],'independent_audit':phase['independent_audit'],
            'original_development_comparison':{arm:{k:v[k] for k in ('wins','draws','losses','score_with_errors_counted_as_losses')}
                                               for arm,v in history['summaries'].items()},
            'original_S2_minus_A':history['comparisons']['S2_minus_S0'],'original_S1_minus_A':history['comparisons']['S1_minus_S0'],
            'job_attempts':phase['runs'],'patched_weights_or_scoring':False,'new_formal_BO3':0,'actual_budget':cost})
        phase.update(report=ref(report),closure=ref(proof))
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-start)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=(report.stat().st_size+proof.stat().st_size)/2**30
        publish(state,phase,'closed_no_error','Independent and historical stages reproduced no perspective defect')
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8') as stream:
            stream.write('\nHS2 视角核查结案，未复现错误。见 [报告](activations/HS2-scale-prediction-20261116/perspective-20261128/REPORT.md)。\n')
        print(json.dumps({'closure':phase['closure'],'actual_cost':cost},ensure_ascii=False))


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='labels':
        verify_training_label_route(*(Path(s) for s in sys.argv[2:]))
    else:
        main()
