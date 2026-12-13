"""Build a minimal opt-in CPU route atop journal_io; no live file mutation."""
from pathlib import Path
import ast,difflib,hashlib,json,sys,time
V2=Path(__file__).resolve().parents[1];ROOT=V2.parents[2]
sys.path[:0]=[str(ROOT),str(V2/'source')]
from fo_v2.durable import full_hash,atomic_json

def change(text,old,new):
    if text.count(old)!=1:raise ValueError('Expected unique integration point: '+old[:80])
    return text.replace(old,new)

def main():
    outputs={}
    # P0-only and broader route patches are separate review units.
    path='ptcg_lab/server_trial.py';before=(ROOT/path).read_text(encoding='utf-8');text=(V2/'patches'/path).read_text(encoding='utf-8')
    text=change(text,"    return files\n",'''    if config.get('framework_v2_acceptance'):
        from .framework_v2_scope import admit
        admit(project,config,read_json(project/'research/autonomy/state.json'))
        work=project/'research/framework_optimization/v2'
        for name in ('__init__.py','durable.py','checkpoint.py','bridge.py','transactional.py','io_budget.py'):
            files['ptcg_lab/fo_v2/'+name]=(work/'source/fo_v2'/name).read_bytes()
        # These independent audit/other-role entrypoints are never imported by
        # this exact CPU checkpoint payload. Keep the request below1MiB.
        for name in ('compact_audit.py','shared_server_safety.py','framework_v2_scope.py','server_resource_worker.py','server_environment_worker.py','boundary_worker.py','rl_audit.py','cpu_sampling_check.py'):
            files.pop('ptcg_lab/'+name,None)
        worker=(work/'benchmarks/server_checkpoint_acceptance.py').read_text(encoding='utf-8')
        worker=worker.replace('from fo_v2.','from .fo_v2.')
        files['ptcg_lab/framework_v2_checkpoint.py']=worker.encode()
    return files
''')
    needle="    from .resource_profile import bind_manifest\n"
    text=change(text,needle,'''    if config.get('framework_v2_acceptance'):
        from .framework_v2_scope import admit
        admit(project,config,read_json(project/'research/autonomy/state.json'))
        manifest['framework_v2_acceptance']=config['framework_v2_acceptance']
        manifest['framework_v2_approved']=True
    from .resource_profile import bind_manifest
''')
    text=change(text,"                    if mode=='journal_io_check':\n", "                    if manifest.get('framework_v2_acceptance'):archive_small('framework-v2-result.json','framework-v2-result.json')\n                    if mode=='journal_io_check':\n")
    # Old journal audit JSON is not emitted by the new explicitly typed payload.
    text=text.replace("                    if mode=='journal_io_check':\n                        for name", "                    if mode=='journal_io_check' and not manifest.get('framework_v2_acceptance'):\n                        for name")
    outputs[path]=(before,text)
    path='ptcg_lab/server_trial_agent.py';before=(ROOT/path).read_text(encoding='utf-8');text=before
    text=change(text,"            if p['mode']=='journal_io_check':\n", "            if p['mode']=='journal_io_check' and not self.manifest.get('framework_v2_acceptance'):\n")
    text=change(text,"            atomic(self.job/'ticket.json',self.ticket)\n            signal.alarm",'''            if self.manifest.get('framework_v2_acceptance'):
                spec=self.manifest['framework_v2_acceptance']
                if (p['mode']!='journal_io_check' or self.manifest.get('framework_v2_approved') is not True
                        or spec.get('engineering_only') is not True or spec.get('kind')!='checkpoint_difference'
                        or spec.get('write_read_MiB_per_second')!=4):raise ValueError('V2 engineering role differs')
                expected=2*sum(r['bytes'] for r in spec['required_references'])+spec['full_parent_bytes']+386*2**20
                if type(spec.get('forecast_growth_bytes')) is not int or spec['forecast_growth_bytes']<expected:raise ValueError('V2 full transaction/canonical-path reserve missing')
                self.admit(root,spec['forecast_growth_bytes']);self.reserved_future=spec['forecast_growth_bytes']
                self.ticket['framework_v2_approved']=True
            atomic(self.job/'ticket.json',self.ticket)
            signal.alarm''');outputs[path]=(before,text)
    path='ptcg_lab/server_trial_worker.py';before=(ROOT/path).read_text(encoding='utf-8');text=before
    old="        elif mode=='journal_io_check':\n            execute([python,'-B','-m','ptcg_lab.server_io_check','--ticket',str(ticket_path)],deadline-80)"
    new="""        elif mode=='journal_io_check' and manifest.get('framework_v2_acceptance'):
            if ticket.get('framework_v2_approved') is not True:raise ValueError('V2 route not admitted')
            execute([python,'-B','-m','ptcg_lab.framework_v2_checkpoint','--ticket',str(ticket_path)],deadline-80)
            report=read_json(job/'framework-v2-result.json')
            if not report.get('complete') or report.get('optimizer_steps')!=0 or report.get('scientific_decisions')!=0 or not report.get('full_state_exact') or report.get('two_points_restored') is not True:
                raise ValueError('V2 full-state differential acceptance failed')
            metrics={'at':utcnow(),'complete':True,'engineering_only':True,'framework_v2_checkpoint_accepted':True,
                'audit':report,'training_updates_executed':0,'model_selection_forbidden':True,'promotion_eligible':False}
        elif mode=='journal_io_check':
            execute([python,'-B','-m','ptcg_lab.server_io_check','--ticket',str(ticket_path)],deadline-80)"""
    text=change(text,old,new);outputs[path]=(before,text)
    path='scripts/run_experiment.py';before=(ROOT/path).read_text(encoding='utf-8');text=before
    anchor="def compute_kind(config):\n"
    helpers='''_legacy_validate_stage_job=validate_stage_job
_legacy_register_stage_run=register_stage_run
def validate_stage_job(root,config,policy,state,research,final,**kw):
    from ptcg_lab.framework_v2_scope import validate_stage
    if validate_stage(root,config,state,research,final,**kw):return
    return _legacy_validate_stage_job(root,config,policy,state,research,final,**kw)
def register_stage_run(config,policy,state,research,final,run_id):
    from ptcg_lab.framework_v2_scope import record_registration
    if record_registration(ROOT,config,state,research,final,run_id):return
    return _legacy_register_stage_run(config,policy,state,research,final,run_id)

'''
    text=change(text,anchor,helpers+anchor)
    text=change(text,"def validate_cycle_open(state):\n    validate_no_unreconciled_remote(ROOT,state)\n",'''def validate_cycle_open(state,config=None):
    validate_no_unreconciled_remote(ROOT,state)
    from ptcg_lab.framework_v2_scope import admit
    if config and admit(ROOT,config,state):return
''')
    text=change(text,"def allowed_seconds(policy, state, final, requested, kind='cpu', config=None):\n    b=policy['budget']\n",'''def allowed_seconds(policy, state, final, requested, kind='cpu', config=None):
    from ptcg_lab.framework_v2_scope import seconds
    forward=seconds(ROOT,config,state,requested) if config else None
    if forward is not None:return forward
    b=policy['budget']
''')
    text=change(text,"            validate_cycle_open(state)\n            validate_stage_job", "            validate_cycle_open(state,config)\n            validate_stage_job")
    text=change(text,"        else:\n            validate_cycle_open(state)\n            if not args.config:\n                parser.error('--config required for a new run')\n            config=read_json(args.config)\n", "        else:\n            if not args.config:\n                parser.error('--config required for a new run')\n            config=read_json(args.config)\n            validate_cycle_open(state,config)\n")
    old="        seconds=min(seconds,experiment['max_compute_seconds']-sum(charged_attempt_seconds(run.name,a,state) for a in attempts))"
    new="        from ptcg_lab.framework_v2_scope import admit as framework_admit\n        if not framework_admit(ROOT,config,state):\n            seconds=min(seconds,experiment['max_compute_seconds']-sum(charged_attempt_seconds(run.name,a,state) for a in attempts))"
    text=change(text,old,new);outputs[path]=(before,text)
    path='ptcg_lab/shared_server_safety.py';before=(ROOT/path).read_text(encoding='utf-8');text=before
    text=change(text,"        if config.get('check_variant')=='journal_io':\n",'''        if config.get('framework_v2_acceptance'):
            from .framework_v2_scope import admit
            receipt=admit(root,config,state)
            if not receipt or config.get('engineering_only') is not True or config.get('no_training_updates') is not True or config.get('workers')!=1:
                raise RuntimeError('V2 route must be a registered zero-science engineering payload')
            if config.get('gpu_index') is not None or config.get('gpu_uuid') is not None:raise RuntimeError('First v2 acceptance hides GPU')
            environment=_evidence(root,receipt['actual_environment_evidence'])
            if not environment.get('complete') or not environment.get('remote_environment_installed_and_cpu_smoke_verified'):
                raise RuntimeError('Actual complete private server environment required for v2 CPU gate')
            parent=_evidence(root,config['parent_terminal_evidence']);source=config['existing_restore_source']
            from .systemd_job import terminal,identity
            if (parent.get('run_id'),parent.get('lease_epoch'),parent.get('identity'))!=(source['run_id'],source['lease_epoch'],source['identity']):
                raise RuntimeError('V2 parent terminal lease/identity differs')
            props=parent.get('service_properties',{})
            if (not terminal(props) or identity(props,parent.get('host_boot_id'))!=source['identity']
                    or any(props.get(k)!=v for k,v in {'Result':'success','ExecMainStatus':'0','ControlGroup':''}.items())):
                raise RuntimeError('V2 original parent invocation is not terminal')
            return
        if config.get('check_variant')=='journal_io':
''');outputs[path]=(before,text)
    manifest=__import__('json').loads((V2/'baseline/manifest.json').read_text(encoding='utf-8'))
    diff=[]
    for name,(before,after) in outputs.items():
        ast.parse(after);target=V2/'patches/route'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(after,encoding='utf-8')
        baseline=V2/'baseline'/name
        if not baseline.exists():baseline.parent.mkdir(parents=True,exist_ok=True);baseline.write_bytes((ROOT/name).read_bytes())
        if full_hash(baseline)[0]!=full_hash(ROOT/name)[0]:raise ValueError('Baseline differs: '+name)
        manifest['baseline'][name]=dict(sha256=full_hash(ROOT/name)[0],bytes=(ROOT/name).stat().st_size)
        diff.append(''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='a/'+name,tofile='b/'+name)))
    scope=V2/'source/framework_v2_scope.py';target=V2/'patches/route/ptcg_lab/framework_v2_scope.py';target.write_bytes(scope.read_bytes())
    diff.append(''.join(difflib.unified_diff([],scope.read_text(encoding='utf-8').splitlines(True),fromfile='/dev/null',tofile='b/ptcg_lab/framework_v2_scope.py')))
    (V2/'patches/V2-CPU-route.diff').write_text(''.join(diff),encoding='utf-8');atomic_json(V2/'baseline/manifest.json',manifest)
    print('Opt-in CPU journal route patch generated; no production application or job registration')
if __name__=='__main__':main()
