"""Derive a named PB2 route; reuse the accepted numerical/transport algorithms."""
from pathlib import Path
import ast,hashlib,re,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow

def one(text,old,new):
    if text.count(old)!=1:raise ValueError('Expected one reviewed source site: '+old[:100])
    return text.replace(old,new,1)

def main():
    folder=ROOT/'research/autonomy/activations/PB2-coverage-20261111/runtime';folder.mkdir(exist_ok=False)
    auth=ROOT/'research/autonomy/authorizations/PB2-coverage-and-automatic-budget-20261111.json'
    names={'pb1_server','pb1_server_agent','pb1_server_worker','pb1_runtime','pb1_scope','pb1_prepare','pb1_framework','pb1_bc_train','pb1_train','pb1_archive_audit','pb1_support','pb1_dataset','pb1_parent'}
    while True:
        extra=set()
        for name in names:
            for dependency in re.findall(r'pb1_[a-z_]+',(ROOT/'ptcg_lab'/(name+'.py')).read_text(encoding='utf-8')):
                if (ROOT/'ptcg_lab'/(dependency+'.py')).exists():extra.add(dependency)
        if extra<=names:break
        names|=extra
    sources={}
    for name in sorted(names):
        source=ROOT/'ptcg_lab'/(name+'.py');target=ROOT/'ptcg_lab'/(name.replace('pb1_','pb2_')+'.py')
        if target.exists():raise FileExistsError('Do not replace an existing executed PB2 candidate')
        value=source.read_text(encoding='utf-8').replace('PB1','PB2').replace('pb1_','pb2_')
        if name=='pb1_scope':
            value=value.replace('PB2-public-replay-route-20261109.json',auth.name).replace('deff156484f69196b5a13e1ded84740ddb328c51d9ceaebea04b9833e56bd0d7',sha256(auth))
            value=value.replace('SERVER_BASELINE_BYTES + 12*2**30','SERVER_BASELINE_BYTES + 32*2**30')
            value=value.replace("handoffs/PB2-controller-transfer-20261109/CLAIM.json","handoffs/PB1-controller-transfer-20261109/CLAIM.json")
            value=value.replace("!= 12*2**30","!= 32*2**30")
        if name=='pb1_prepare':
            value=value.replace('from .pb2_data_contract import deck_digest','from .pb1_data_contract import deck_digest')
        if name=='pb1_server':
            value=value.replace('total_new_server_growth_ceiling_bytes=12*2**30','total_new_server_growth_ceiling_bytes=32*2**30')
        if name=='pb1_framework':
            begin=value.index('REQUIRED=');end=value.index('\ndef validate_report',begin)
            value=value[:begin]+"REQUIRED=('changed_public_support_CPU_gradient_and_cold_verified',\n 'actual_changed_support_GPU_optimizer_and_cold_verified',\n 'unchanged_native_PPO_transport_and_archive_evidence_reused')\nSUPERVISED_REQUIRED=REQUIRED\n"+value[end:]
        if name=='pb1_dataset':
            # No date/teacher isolation claim for opponent construction. Its
            # holdout is explicitly BO3-only; independent strength is measured
            # later against separately held policies/configurations.
            value=value.replace("not value['contract']['date_isolation']\n            or not value['contract']['teacher_alias_isolation']","not value['contract']['whole_BO3_isolation']\n            or not value['contract']['actor_only']")
        ast.parse(value);target.write_text(value,encoding='utf-8')
        sources[target.relative_to(ROOT).as_posix()]={'source':source.relative_to(ROOT).as_posix(),'source_sha256':sha256(source),'derived_sha256':sha256(target)}
    changes={}
    def patch(relative,transform):
        path=ROOT/relative;old=path.read_text(encoding='utf-8-sig');new=transform(old)
        if new==old:raise ValueError('Dispatch patch made no change: '+relative)
        ast.parse(new);backup=folder/(path.name+'.before');backup.write_bytes(path.read_bytes());path.write_text(new,encoding='utf-8')
        changes[relative]={'before':sha256(backup),'after':sha256(path)}
    def runner(t):
        t=one(t,"    from ptcg_lab.pb1_scope import validate_stage as pb1_stage","    from ptcg_lab.pb2_scope import validate_stage as pb2_stage\n    if pb2_stage(root,config,policy,state,research,final,**kw):return\n    from ptcg_lab.pb1_scope import validate_stage as pb1_stage")
        t=one(t,"    from ptcg_lab.pb1_scope import register as pb1_register","    from ptcg_lab.pb2_scope import register as pb2_register\n    if pb2_register(ROOT,config,policy,state,research,final,run_id):return\n    from ptcg_lab.pb1_scope import register as pb1_register")
        t=one(t,"    from ptcg_lab.pb1_scope import validate as pb1_validate","    from ptcg_lab.pb2_scope import validate as pb2_validate\n    if config and pb2_validate(ROOT,config,state):return\n    from ptcg_lab.pb1_scope import validate as pb1_validate")
        t=t.replace("PB1_inputs=(config.get('forward_phase')=='PB1'", "PB1_inputs=(config.get('forward_phase') in ('PB1','PB2')")
        t=t.replace("if config.get('forward_phase')=='PB1' and config.get('engineering_only') is True:","if config.get('forward_phase') in ('PB1','PB2') and config.get('engineering_only') is True:")
        t=t.replace("'TR18','NT1','PB1')) and attempt_id", "'TR18','NT1','PB1','PB2')) and attempt_id")
        # PB2 training preparation is billed by the same established terminal
        # path; it is neither excluded nor charged as GPU work.
        t=t.replace("if preparation_config.get('forward_phase')=='PB1':","if preparation_config.get('forward_phase') in ('PB1','PB2'):")
        return t
    patch('scripts/run_experiment.py',runner)
    patch('ptcg_lab/volume_scope.py',lambda t:one(t,"    from .pb1_scope import limits as pb1_limits","    from .pb2_scope import limits as pb2_limits\n    result=pb2_limits(root,config,kind,policy,state)\n    if result is not None:return result\n    from .pb1_scope import limits as pb1_limits"))
    patch('ptcg_lab/shared_server_safety.py',lambda t:one(t,"        from .pb1_scope import validate_shared as validate_PB1","        from .pb2_scope import validate_shared as validate_PB2\n        if validate_PB2(root,config,state):return\n        from .pb1_scope import validate_shared as validate_PB1"))
    patch('ptcg_lab/server_trial.py',lambda t:one(t,"    if config.get('forward_phase')=='PB1':","    if config.get('forward_phase')=='PB2':\n        from .pb2_server import run as pb2_run\n        return pb2_run(config,output)\n    if config.get('forward_phase')=='PB1':"))
    def clock(t):
        t=t.replace("('PB1','pb1_native')):","('PB1','pb1_native'),('PB2','pb2_native')):")
        t=t.replace("if read_json(Path(job)/'ticket.json').get('new_diagnostic_identity')=='PB1':", "if read_json(Path(job)/'ticket.json').get('new_diagnostic_identity')=='PB2':\n            from .pb2_live_clock import read_live_record\n        elif read_json(Path(job)/'ticket.json').get('new_diagnostic_identity')=='PB1':")
        t=t.replace("if read_json(self.job/'ticket.json').get('new_diagnostic_identity')=='PB1':", "if read_json(self.job/'ticket.json').get('new_diagnostic_identity')=='PB2':\n                from .pb2_clock_health import ReservedHealthPublisher\n            elif read_json(self.job/'ticket.json').get('new_diagnostic_identity')=='PB1':")
        return t
    patch('ptcg_lab/active_clock.py',clock)
    atomic_json(folder/'DERIVATION.json',{'at':utcnow(),'authority':{'path':auth.relative_to(ROOT).as_posix(),'sha256':sha256(auth)},'new_source_namespaces':sources,'shared_dispatch_changes':changes,
        'unchanged_algorithms':['tr17_rl_core','tr17_policy_extensions','tr17_transaction','tr17_sampling','tr17_reference_core','tr17_fp32_norm','framework_v2_training','training_checkpoint'],
        'old_executed_snapshots_and_models_untouched':True,'new_runtime_not_yet_GPU_accepted':True,'no_per_deck_GPU_acceptance_required':True})
    print({'derived_modules':len(sources),'shared_dispatch_sites':len(changes),'original_PPO_math_changed':False})

if __name__=='__main__':main()
