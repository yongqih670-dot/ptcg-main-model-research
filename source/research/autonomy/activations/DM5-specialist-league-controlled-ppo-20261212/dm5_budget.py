"""Prospective only. Keep historical ledger bytes, costs, pause states and final reserves."""
from dm5_base import *
import math
def amend(basis,*,eng=0,evals=0,train=0,gpu=0,cpu=0,local=0,server=0,evidence=()):
    with exclusive(LOCK):
        s=idle();h=phase(s);validate_no_unreconciled_remote(ROOT,s)
        p=load(PP);b=p['budget'];hy=p['execution']['hybrid'];used=s['budget_used'];base=h['baseline_budget_used']
        check(s['current_phase'].startswith('DM5_') and h['authority']==p['forward_authorizations']['DM5'] and h['status']!='archived','unregistered')
        verify(h['authority'])
        for k in evidence:verify(k)
        index=len(h['budget_amendments'])
        def snap():return dict(budget=copy.deepcopy(b),server_policy_gib=hy['server_workspace_hard_max_gib'],raws=h['raw_limits'].copy(),total=h['total_raw_max'],
                    cpu=h['CPU_hours_max'],gpu=h['GPU_hours_max'],server_bytes=h.get('last_server_cap',load(R/'DM4_CONFIG.json')['server_logical_hard_max_bytes']))
        before=snap()
        for key,target in zip(('engineering','evaluation','training'),(eng,evals,train)):
            h['raw_limits'][key]=max(h['raw_limits'][key],target)
        h['total_raw_max']=max(h['total_raw_max'],sum(h['raw_limits'].values()))
        h['CPU_hours_max']=max(cpu,h['CPU_hours_max']);h['GPU_hours_max']=max(gpu,h['GPU_hours_max'])
        for k,number,reserve in [('gpu_job_wall_hours',h['GPU_hours_max'],8),('cpu_job_wall_hours',h['CPU_hours_max'],12),('executed_research_experiments',h['total_raw_max'],6)]:
            b[k+'_max']=max(b[k+'_max'],math.ceil(base[k]+number+reserve))
        b['new_workspace_artifacts_gib_max']=max(b['new_workspace_artifacts_gib_max'],local)
        if server:
            hy['server_workspace_hard_max_gib']=max(hy['server_workspace_hard_max_gib'],math.ceil(before['server_bytes']/GIB),server)
            h['last_server_cap']=hy['server_workspace_hard_max_gib']*GIB
        after=snap();check(before!=after,'no increase needed')
        backup=M/'budget'/f'before_{index:02d}';backup.mkdir(parents=True)
        for f in [SP,PP,LP]:
            shutil.copyfile(f,backup/f.name);check(digest(f)==digest(backup/f.name),'concurrent ledger change')
        rec=put(M/f'BUDGET_AMENDMENT_{index:02d}.json',dict(at=utcnow(),basis=basis,used=used,authority=h['authority'],before=before,after=after,evidence=evidence,previous=[ref(x) for x in sorted(backup.iterdir())],protected=[8,12,6,20]))
        h['budget_amendments'].append(rec);p['updated_at']=utcnow()
        p['forward_authorizations'][f'DM5_amendment_{index:02d}']=rec
        save(PP,p);publish(s,s['next_action'])
        print(rec,'after',after['raws'],after['total'],after['gpu'],after['cpu'],after['server_policy_gib'])
def before_services():
    h=phase(load(SP));binding=load(verify(h['parent']))
    check(h['status']=='BC_ready' and len(h['datasets'])==3,'Staging ACKs required')
    prev=sum(entry['bytes'] for entry in binding['archives'].values())/GIB
    history=sum(item['ref']['bytes'] for item in binding['checks']['history'])/GIB
    forecast=math.ceil(binding['logical']/GIB+1.3*(2*(prev+2*history)+3*2+5+2+19))
    remain=5
    amend('Original DM4 actual two-segment retained GiB %.3f, history %.3f. Two arms with two initial history mounts each, three specialist exports/checkpoints, one engineering verification, immutable staging and final ticket headroom. Measured HDD4 logical GiB %.3f. The older 304 GiB policy field predated the DM4 per-ticket caps. Five remaining engineering activities include independent cold acceptance, incumbent parity, analysis, release and final audit. 30 percent margin.'%(prev,history,binding['logical']/GIB),
          eng=len(h['engineering_run_ids'])+math.ceil(1.3*remain),server=forecast,evidence=[h['parent'],h['compiled_receipt'],*h['datasets'].values()])
if __name__=='__main__':before_services()
