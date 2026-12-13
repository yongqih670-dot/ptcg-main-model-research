"""Freeze once using engineering throughput/coverage, before scientific outcomes."""
from pathlib import Path
import datetime,gzip,json,math,sys,time,hashlib
import numpy as np
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,atomic,sha,authority


def main():
    if (ROOT/'PROTOCOL.json').exists():raise RuntimeError('Protocol already frozen; never overwrite')
    a=authority();calibrations={};correctness={};evaluation_calibration=None;restore=None
    for run in sorted((ROOT/'runs').iterdir()):
        if not (run/'config.json').exists() or not (run/'metrics.json').exists():continue
        c=read(run/'config.json');m=read(run/'metrics.json')
        if c['mode']=='calibration':
            terminal=read(run/'terminal.json');wall=max(terminal['job_seconds'],(run/'terminal.json').stat().st_mtime-(run/'ticket.json').stat().st_mtime)
            calibrations[c['arm']]={'run':run.name,'wall_seconds':wall,'actual_unique':m['new_unique'],'rate':m['new_unique']/wall,'coverage':m['coverage']}
        if c['mode']=='correctness' and m.get('passed'):correctness[c['arm']]={'run':run.name,'sha256':sha(run/'metrics.json'),'metrics':m}
        if c['mode']=='evaluate' and c.get('engineering_only') and m.get('complete'):evaluation_calibration=run
        if c['mode']=='restore' and m.get('passed'):restore={'run':run.name,'sha256':sha(run/'metrics.json'),'metrics':m}
    if set(calibrations)!=set(('B0','M1','M2')) or set(correctness)!=set(('B0','M1','M2')) or restore is None:raise RuntimeError('Mandatory arm/calibration/recovery evidence missing')
    for arm,row in calibrations.items():
        if row['actual_unique']<=0:raise RuntimeError('Calibration has no actual optimization')
    m1=calibrations['M1']['coverage'];supported=m1.get('supported',0);denom=sum(v for k,v in m1.items() if k!='not_manual_attach')
    if supported<100 or supported/max(1,denom)<.8:raise RuntimeError('M1 support coverage gate failed')
    # Inspect the first conditional state of complete real M2 trajectories.
    opportunity_total=opportunity_nonconstant=0
    m2_run=ROOT/'runs'/calibrations['M2']['run']
    import torch
    torch.set_num_threads(2)
    for file in m2_run.glob('series-*.pt.gz'):
        with gzip.open(file,'rb') as stream:payload=torch.load(stream,map_location='cpu',weights_only=False)
        for decision in payload['decisions']:
            step=decision['steps'][0];extra=step['rows'][:,-4096:].reshape(-1,64,64);rows=[]
            for chunk,mapping in zip(extra,step['mapping']):
                rows.extend(chunk[j,21:28] for j,k in enumerate(mapping) if 0<=k<step['n'] and chunk[j,0])
            if rows:
                opportunity_total+=1
                if np.ptp(np.asarray(rows),axis=0).max()>0:opportunity_nonconstant+=1
    opportunity_fraction=opportunity_nonconstant/max(1,opportunity_total)
    arms=['M1','B0']+(['M2'] if opportunity_fraction>=.1 else [])
    if evaluation_calibration is None:raise RuntimeError('Developer-panel BO3 timing calibration missing')
    outcomes=read(evaluation_calibration/'outcomes.json');native_seconds=[x['seconds'] for x in outcomes]
    bo3_seconds=max(native_seconds);rate=min(x['rate'] for x in calibrations.values())
    # Conservative maximum observed BO3 time; warm startup bounded at >=5sec
    # by measured child lifetime minus collected BO3 time.
    t=read(evaluation_calibration/'terminal.json');child_lifetime=(evaluation_calibration/'terminal.json').stat().st_mtime-t['identity']['created']
    warm=max(5.,child_lifetime-sum(native_seconds));remaining=a['stop_new_unix']-time.time()-600
    choices=[]
    for N in (16384,8192,4096):
        for S in (64,32):
            train=(len(arms)+2)*N/rate;games=(len(arms)*3*S+2*3*2*S)
            jobs=math.ceil(games/8);estimated=train+games*bo3_seconds+jobs*warm
            # Include a full project storage walk per10min, plus reporting.
            storage=math.ceil(estimated/600)*30;required=(estimated+storage)*1.5
            choices.append({'N':N,'S':S,'route':'two_rounds','required_seconds_with_1_5_margin':required,'fits':required<=remaining})
    selected=next((x for x in choices if x['fits']),None)
    if selected is None:
        for N in (16384,8192,4096):
            for S in (64,32):
                required=(len(arms)*N/rate+len(arms)*3*S*bo3_seconds+math.ceil(len(arms)*3*S/8)*warm)*1.5
                if required<=remaining:selected={'N':N,'S':S,'route':'first_round_only','required_seconds_with_1_5_margin':required};break
            if selected:break
    if selected is None:raise RuntimeError('Minimum fixed dose and sample cannot fit; mechanism-only delivery')
    protocol={'scope_id':a['scope_id'],'frozen_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),**selected,
        'training_order':arms,'minibatch':256,'rollout':2048,'parent_full_state_sha256':a['parent_checkpoint_sha256'],
        'parent_actual_unique':49173,'parent_updates':8,'parent_league_sha256':'66c67638414999df9a286dbd0d5787ff0c347e5071cd9cd34be6d3921a949c11',
        'PPO':{'gamma':1,'lambda':1,'actor_lr':1e-5,'value_lr':1e-4,'clip':.2,'epochs':2,'entropy':.01,'value_coef':.5,'max_grad_norm':.5,'target_kl':.02},
        'head_init_seed':2026102901,'replicate_1_rng':'inherited complete TR11 RNG and CPU sampler state','replicate_2_seed':2026102902,
        'development_panel':['lucario','alakazam','archaludon'],'opponent_weights':[1/3]*3,'evaluation_block_BO3':8,
        'evaluation_order':'block_start, opponent listed order, arm listed order; seats alternate 0/1',
        'evaluation_job_seconds':max(180,min(600,math.ceil(8*bo3_seconds*2+warm+60))),
        'native_seed_exposed':False,'paired_game_claim':False,'all_failed_matches_retained':True,
        'bootstrap':{'samples':20000,'seed':20261029,'unit':'complete_BO3','strata':['opponent','seat'],'independent_arms':True},
        'selection_rule':'Once, highest positive exploratory mean gain vs B0; within0.01 prefer M1; no winner means no replicate.',
        'confirmation_rule':'selected-vs-B0 fresh second seed: gain>=0.05,95%CI lower>0,same first-round direction,no reliability errors',
        'first_round_CI_exploratory_multiple_comparisons':True,'dose_mismatch_over_5_percent_prevents_strict_equal_dose_claim':True,
        'intermediate_checkpoint_evaluation':False,'promotion':False,'Kaggle_submission':False,'final_pool_access':False,
        'B0_capacity_limitation':'Same interface and parameter count; residual disabled, not a trainable no-semantic same-capacity control.',
        'feature_scope_limitation':'Conservative known parent board/stadium catalog; unverified opponent modifiers disable consequences, full legality always unknown.',
        'calibrations':calibrations,'correctness':correctness,'CUDA_restore':restore,'coverage_gate':{'M1_supported_candidates':supported,'M1_fraction':supported/max(1,denom),
            'M2_supported_decisions':opportunity_total,'M2_nonconstant_decisions':opportunity_nonconstant,'M2_fraction':opportunity_fraction},
        'planning':{'slowest_unique_rate':rate,'max_observed_BO3_seconds':bo3_seconds,'warm_startup_seconds':warm,'remaining_usable_seconds':remaining,'choices':choices},
        'source_sha256':{p.relative_to(ROOT).as_posix():sha(p) for folder in ('source','tests') for p in (ROOT/folder).rglob('*') if p.is_file()},
        'controller_sha256':{n:sha(ROOT/n) for n in ('run_local.py','execute_science.py','analyze.py')},
        'input_sha256':{'opponents':sha(ROOT/'configs/opponents.json'),'official_runtime_manifest':sha(ROOT/'control/official_runtime.json')},
        'deadline_unix':a['deadline_unix'],'stop_new_unix':a['stop_new_unix'],'compute_budget_cap':None,'charge_TR12':False}
    atomic(ROOT/'PROTOCOL.json',protocol)
    atomic(ROOT/'activation.json',{'scope_id':a['scope_id'],'status':'complete','authorization_sha256':sha(ROOT/'authorization.json'),
        'protocol_sha256':sha(ROOT/'PROTOCOL.json'),'kernel_protection':read(ROOT/'reports/KERNEL_PROTECTION.json'),
        'correctness_arms':list(correctness),'CUDA_restore':restore,'new_scientific_updates_at_activation':0,'TR12_control_transferred':False})
    atomic(ROOT/'reports/CUDA_RESTORE.json',restore['metrics'])
    state=read(ROOT/'state.json');state['status']='correctness_passed';atomic(ROOT/'state.json',state)
    print(json.dumps({'selected':selected,'coverage':protocol['coverage_gate'],'planning':protocol['planning']},indent=2))


if __name__=='__main__':main()
