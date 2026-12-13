"""Finite preregistered local experiment, called only by the current chat.

No scheduler, Goal, remote action or shared-state mutation. Stops on any failed
or safety-stopped job; positive updates resume only from the exact full state.
"""
import datetime,json,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[2]
sys.path.insert(0,str(ROOT/'source'));from lm.control import read,atomic,sha,authority,conflicts
from analyze import analyze


def job(config,seconds,label):
    authority()
    waiting=False
    while True:
        conflict=conflicts()
        if not conflict:break
        authority()
        if time.time()>=authority()['stop_new_unix']:raise RuntimeError('Safety window expired while yielding to TR12')
        atomic(ROOT/'control/resource-wait.json',dict(stage=label,at=time.time(),reason='TR12_local_priority',conflicts=conflict,new_ticket_created=False))
        if not waiting:print(json.dumps({'stage':label,'waiting_for_TR12':True}),flush=True)
        waiting=True;time.sleep(10)
    if waiting:atomic(ROOT/'control/resource-wait.json',dict(stage=label,at=time.time(),waiting=False))
    if time.time()>=authority()['stop_new_unix']:raise RuntimeError('07:30 no-new-work boundary')
    config_path=ROOT/'configs'/f'{label}.json';atomic(config_path,config)
    before={p.name for p in (ROOT/'runs').iterdir()}
    command=[str(PROJECT/'.venv/Scripts/python.exe'),'-B',str(ROOT/'run_local.py'),'--config',str(config_path),'--seconds',str(seconds)]
    completed=subprocess.run(command,cwd=PROJECT,capture_output=True,text=True,encoding='utf-8')
    new=[p for p in (ROOT/'runs').iterdir() if p.name not in before]
    if len(new)!=1:raise RuntimeError('Exactly one identity-bound job expected')
    run=new[0];(run/'controller-launch.stdout').write_text(completed.stdout,encoding='utf-8');(run/'controller-launch.stderr').write_text(completed.stderr,encoding='utf-8')
    if completed.returncode or not (run/'terminal.json').exists():raise RuntimeError(f'Launch failed: {run.name}')
    terminal=read(run/'terminal.json');metrics=read(run/'metrics.json') if (run/'metrics.json').exists() else {}
    atomic(ROOT/'control/workflow-progress.json',{'stage':label,'at':time.time(),'run':run.name,'terminal':terminal,'metrics':{k:v for k,v in metrics.items() if k!='opportunity_samples'}})
    print(json.dumps({'stage':label,'run':run.name,'reason':terminal['reason'],'complete':metrics.get('complete'),'new_unique':metrics.get('new_unique'),'BO3':metrics.get('BO3')},ensure_ascii=False),flush=True)
    if terminal['reason']!='complete' or terminal['returncode']!=0:raise RuntimeError(f'Job failure/safety stop: {run.name}: {terminal["reason"]}')
    return run,metrics


def train(arm,replicate,protocol):
    config=dict(mode='train',arm=arm,target_new_unique=protocol['N'],minibatch=protocol['minibatch'],
        parent_league_sha256=protocol['parent_league_sha256'],replicate=replicate)
    if replicate==2:config['replication_seed']=2026102902
    endpoint=ROOT/'control'/f'r{replicate}-{arm}-endpoint.json'
    if endpoint.exists():
        ref=read(endpoint)
        if sha(ROOT/ref['path'])!=ref['sha256']:raise ValueError('Frozen endpoint changed')
        return ref
    existing=[]
    for previous in (ROOT/'runs').iterdir():
        if not (previous/'config.json').exists():continue
        cfg=read(previous/'config.json')
        if cfg.get('mode')=='train' and cfg.get('arm')==arm and cfg.get('replicate')==replicate:existing.append(previous)
    if existing:
        previous=sorted(existing)[-1]
        if not (previous/'terminal.json').exists():raise RuntimeError('Prior scientific identity not terminal; no relaunch')
        ref=read(previous/'checkpoints.json')['points'][-1]
        config['resume_checkpoint']=ref
        if (previous/'metrics.json').exists():
            m=read(previous/'metrics.json')
            if m.get('complete') and m.get('new_unique',0)>=protocol['N']:
                atomic(endpoint,ref);return ref
    for segment in range(3):
        run,m=job(config,1800,f'r{replicate}-{arm}-train-{segment}')
        if m.get('complete') and m['new_unique']>=protocol['N']:
            atomic(ROOT/'control'/f'r{replicate}-{arm}-endpoint.json',m['latest_checkpoint']);return m['latest_checkpoint']
        if m.get('stopped')!='soft_deadline_checkpoint_reserve':raise RuntimeError('Training health stop; no automatic restart')
        ref=m.get('latest_checkpoint')
        if not ref:raise RuntimeError('Incomplete train lacks a full checkpoint')
        config['resume_checkpoint']=ref
    raise RuntimeError('Three bounded segments did not complete fixed dose; retain evidence')


def evaluate(arms,replicate,protocol,endpoints):
    count=protocol['S']*(2 if replicate==2 else 1);block=protocol['evaluation_block_BO3']
    for start in range(0,count,block):
        for oi,opponent in enumerate(protocol['development_panel']):
            for arm in arms:
                assignments=[{'opponent':opponent,'seat':index%2,'seed':2026102903+replicate*100000+oi*1000+index,
                              'sample_index':index,'replicate':replicate} for index in range(start,min(start+block,count))]
                done=set()
                for previous in (ROOT/'runs').iterdir():
                    if not (previous/'config.json').exists():continue
                    cfg=read(previous/'config.json')
                    if cfg.get('mode')!='evaluate' or cfg.get('replicate')!=replicate or cfg.get('arm')!=arm:continue
                    if not (previous/'terminal.json').exists():raise RuntimeError('Evaluation predecessor not terminal')
                    if (previous/'outcomes.json').exists():
                        for row in read(previous/'outcomes.json'):
                            if row['assignment']['opponent']==opponent:
                                index=row['assignment']['sample_index']
                                if index in done:raise ValueError('Duplicate complete BO3 sample identity')
                                done.add(index)
                assignments=[a for a in assignments if a['sample_index'] not in done]
                if not assignments:continue
                config=dict(mode='evaluate',arm=arm,target_new_unique=0,minibatch=protocol['minibatch'],
                    resume_checkpoint=endpoints[arm],parent_league_sha256=protocol['parent_league_sha256'],
                    assignments=assignments,replicate=replicate)
                _,m=job(config,protocol['evaluation_job_seconds'],f'r{replicate}-{arm}-{opponent}-{start:03d}')
                if not m.get('complete') or m['BO3']!=len(assignments):raise RuntimeError('Frozen evaluation sample incomplete; no post-hoc resizing')


def main():
    protocol=read(ROOT/'PROTOCOL.json');started=time.time();endpoints={}
    atomic(ROOT/'control/workflow-progress.json',{'stage':'starting_science','at':started,'protocol_sha256':sha(ROOT/'PROTOCOL.json')})
    try:
        for arm in protocol['training_order']:endpoints[arm]=train(arm,1,protocol)
        evaluate(protocol['training_order'],1,protocol,endpoints)
        results=analyze();contrasts=results['contrasts'];qualified=[]
        for arm in protocol['training_order']:
            if arm=='B0':continue
            row=contrasts.get(f'1/{arm}',{})
            if row.get('complete') and row['gain']>0:qualified.append((arm,row['gain']))
        selection=None
        if qualified:
            qualified.sort(key=lambda x:x[1],reverse=True);selection=qualified[0][0]
            scores=dict(qualified)
            if 'M1' in scores and scores[selection]-scores['M1']<=.01:selection='M1'
        if (ROOT/'reports/SELECTION.json').exists():selection=read(ROOT/'reports/SELECTION.json')['selected_once']
        else:atomic(ROOT/'reports/SELECTION.json',{'selected_once':selection,'exploratory_contrasts':contrasts,'selection_rule':protocol['selection_rule'],'at':time.time()})
        replicated=False
        if selection and protocol['route']=='two_rounds':
            endpoints={}
            for arm in (selection,'B0'):endpoints[arm]=train(arm,2,protocol)
            evaluate([selection,'B0'],2,protocol,endpoints);replicated=True
        results=analyze();supported=False
        if replicated:
            row=results['contrasts'][f'2/{selection}'];supported=row['gain']>=.05 and row['ci95'][0]>0
        atomic(ROOT/'reports/workflow-result.json',{'complete':True,'selected':selection,'replicated':replicated,'replicated_signal':supported,'seconds':time.time()-started,'promotion_eligible':False})
    except Exception as exc:
        atomic(ROOT/'reports/workflow-result.json',{'complete':False,'error':repr(exc),'seconds':time.time()-started,'promotion_eligible':False})
        analyze();raise


if __name__=='__main__':main()
