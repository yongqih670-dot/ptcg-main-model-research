"""Freeze LM02 after mechanism/calibration gates; fixed same-dose comparison."""
from pathlib import Path
import datetime,gzip,sys,time,zipfile,unittest
import numpy as np
import torch
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,atomic,sha,authority


def main():
    if (ROOT/'PROTOCOL.json').exists():raise RuntimeError('Never overwrite a frozen protocol')
    torch.set_num_threads(2);auth=authority();acceptance=read(ROOT/'reports/ENGINEERING_COMPLETE.json')
    with (ROOT/'reports/FINAL_UNIT_TESTS.txt').open('w',encoding='utf-8') as stream:
        tests=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.discover(str(ROOT/'tests')))
    atomic(ROOT/'reports/FINAL_UNIT_TESTS.json',dict(passed=tests.wasSuccessful(),tests_run=tests.testsRun))
    if not tests.wasSuccessful():raise ValueError('Final differential tests failed')
    audit=read(ROOT/'reports/FEATURE_AUDIT.json');fresh=read(ROOT/'reports/FRESH_DEVELOPMENT_COVERAGE.json')
    if not all(x['passed'] for x in (acceptance,audit,fresh)):raise ValueError('Mechanism acceptance missing')
    if audit['source_sha256']!=sha(ROOT/'source/lm/features.py'):raise ValueError('Feature implementation changed after coverage audit')
    core_fields=('before_gap_a0','after_gap_a0','delta_gap_a0','newly_affordable_a0','before_printed_retreat_gap','after_printed_retreat_gap','delta_printed_retreat_gap','effective_added_units')
    field_fractions={}
    for key,counts in audit['known_field_counts'].items():
        n=audit['coverage'][key]['manual_candidates'];field_fractions[key]={name:counts[name]/n for name in core_fields}
        if any(v<.8 for v in field_fractions[key].values()):raise ValueError('Individual core field coverage insufficient')
    atomic(ROOT/'reports/CORE_FIELD_COVERAGE.json',dict(passed=True,fractions=field_fractions,full_legality_fields_intentionally_unknown=True))
    numerical_files=('lm/features.py','lm/model.py','lm/verification.py','lm/worker.py','ptcg_lab/rl_core.py','ptcg_lab/rl_sampling.py','ptcg_lab/rl_collector.py','ptcg_lab/ppo_accounting.py')
    for row in acceptance['correctness'].values():
        manifest=read(ROOT/'runs'/row['run']/'source_manifest.json')
        if any(manifest[name]!=sha(ROOT/'source'/name) for name in numerical_files):raise ValueError('Numerical correctness evidence no longer matches code')
    calibrations=read(ROOT/'reports/CALIBRATIONS.json');rates=[];total=nonconstant=0
    for arm,row in calibrations.items():
        run=ROOT/'runs'/row['run'];m=row['metrics'];terminal=read(run/'terminal.json')
        if terminal['reason']!='complete' or terminal['returncode']!=0 or (not m.get('complete') and m.get('stopped')!='soft_deadline_checkpoint_reserve'):
            raise ValueError('Calibration health/priority stop is not a completed timing trial')
        segments=[ROOT/'runs'/n for n in row.get('segments',[row['run']])]
        wall=sum(max(read(p/'terminal.json')['job_seconds'],(p/'terminal.json').stat().st_mtime-(p/'ticket.json').stat().st_mtime) for p in segments)
        rate=m['new_unique']/wall;rates.append(rate);row.update(wall_seconds=wall,rate=rate)
        counts=m['coverage'];n=sum(v for k,v in counts.items() if k!='not_manual_attach')
        if counts.get('supported',0)<100 or counts.get('supported',0)/max(1,n)<.8:raise ValueError('Training coverage insufficient')
        if arm!='M2':continue
        for file in [f for p in segments for f in p.glob('series-*.pt.gz')]:
            with gzip.open(file,'rb') as stream:payload=torch.load(stream,map_location='cpu',weights_only=False)
            for d in payload['decisions']:
                step=d['steps'][0];extra=step['rows'][:,-4096:].reshape(-1,64,64);rows=[]
                for chunk,mapping in zip(extra,step['mapping']):
                    rows.extend(chunk[j,21:28] for j,k in enumerate(mapping) if 0<=k<step['n'] and chunk[j,0])
                if rows:
                    total+=1;nonconstant+=int(np.ptp(np.asarray(rows),axis=0).max()>0)
    if nonconstant/max(1,total)<.1:raise ValueError('M2 opportunity signal missing')
    development=ROOT/'runs'/acceptance['development_run'];outcomes=read(development/'outcomes.json')
    worst_bo3=max(x['seconds'] for x in outcomes);remaining=auth['stop_new_unix']-time.time()-600
    # Same N and S as LM01, all three arms trained anew. Time estimates may
    # stop the experiment, never select a more favorable dose/sample size.
    required=1.5*(5*16384/min(rates)+(3*3*32+2*3*64)*worst_bo3+1000)
    if required>remaining:raise ValueError('Fixed same-dose experiment cannot fit safety window')
    old=read(ROOT.parent/'PROTOCOL.json')
    if sha(ROOT/'checkpoints/TR11_parent.pt')!=old['parent_full_state_sha256'] or sha(ROOT/'checkpoints/TR11_parent_league.json')!=old['parent_league_sha256']:
        raise ValueError('Original parent or league copy changed')
    for key in ('calibrations','correctness','CUDA_restore','coverage_gate','planning','source_sha256','controller_sha256','input_sha256','fits','required_seconds_with_1_5_margin'):old.pop(key,None)
    protocol={**old,'scope_id':auth['scope_id'],'frozen_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'N':16384,'S':32,'route':'two_rounds','training_order':['M1','B0','M2'],
        'old_protocol_sha256':sha(ROOT.parent/'PROTOCOL.json'),'old_experiment_included_in_new_statistics':False,
        'feature_schema':'lm02-fieldwise-attach-v1','main_scientific_variable':'Fieldwise manual-attachment consequence representation; same TR11 parent, PPO and fixed dose. Fresh B0 control.',
        'feature_scope_limitation':'Printed-cost gaps, not complete attack/retreat legality. Unknown marginal effects mask dependent fields. Relevant catalog effects reviewed; all development panels already exposed.',
        'coverage_acceptance':{'historical_public_trace_report':sha(ROOT/'reports/FEATURE_AUDIT.json'),'fresh_development_report':sha(ROOT/'reports/FRESH_DEVELOPMENT_COVERAGE.json'),
            'train_calibration':calibrations,'M2_candidate_decisions':total,'M2_nonconstant_decisions':nonconstant},
        'correctness':acceptance['correctness'],'CUDA_restores':acceptance['restores'],
        'planning':dict(slowest_unique_rate=min(rates),max_BO3_seconds=worst_bo3,required_seconds_with_margin=required,remaining_seconds=remaining),
        'evaluation_job_seconds':max(180,min(600,int(8*worst_bo3*2+70))),
        'source_sha256':{p.relative_to(ROOT).as_posix():sha(p) for folder in ('source','tests') for p in (ROOT/folder).rglob('*') if p.is_file()},
        'controller_sha256':{n:sha(ROOT/n) for n in ('run_local.py','execute_science.py','analyze.py','freeze_protocol.py','engineering.py')},
        'input_sha256':{n:sha(ROOT/n) for n in ('configs/opponents.json','control/official_runtime.json','reports/catalog-review.json','reports/catalog-attack-history-review.json','ENGINEERING_PLAN.json')},
        'deadline_unix':auth['deadline_unix'],'stop_new_unix':auth['stop_new_unix'],'compute_budget_cap':None,'charge_TR12':False}
    with zipfile.ZipFile(ROOT/'reports/frozen-scientific-source.zip','x',compression=zipfile.ZIP_DEFLATED) as z:
        for name in list(protocol['source_sha256'])+list(protocol['controller_sha256']):z.write(ROOT/name,name)
    atomic(ROOT/'PROTOCOL.json',protocol)
    atomic(ROOT/'reports/CUDA_RESTORE.json',{'passed':True,'arms':acceptance['restores']})
    atomic(ROOT/'activation.json',dict(scope_id=auth['scope_id'],protocol_sha256=sha(ROOT/'PROTOCOL.json'),authorization_sha256=sha(ROOT/'authorization.json'),
        frozen_source_archive_sha256=sha(ROOT/'reports/frozen-scientific-source.zip'),new_scientific_updates=0,TR12_control_transferred=False))
    state=read(ROOT/'state.json');state['status']='protocol_frozen';atomic(ROOT/'state.json',state)
    print({'protocol_sha256':sha(ROOT/'PROTOCOL.json'),'N':16384,'S':32,'M2_nonconstant_fraction':nonconstant/total})

if __name__=='__main__':main()
