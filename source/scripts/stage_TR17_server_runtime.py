"""Isolate a prospective TR17 transport/worker; retain closed-stage bytes."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr17_scope import AUTH
DEST=ROOT/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
def translate(text):
 text=text.replace('TR16','TR17').replace('tr16','tr17').replace('1007152','939120')
 text=text.replace('research/autonomy/authorizations/TR17-volume-600000-capacity-20261102.json',AUTH['path'])
 text=text.replace('d30418f228ef487ce43adc4bff13d186022e77d8db3b91f3088ab3df2dfbaee3',AUTH['sha256'])
 return text
records={}
def create(target,basis,transform=lambda x:x):
 source=ROOT/basis;path=ROOT/target;assert not path.exists()
 text=transform(translate(source.read_text(encoding='utf-8')));compile(text,target,'exec')
 path.write_text(text,encoding='utf-8');records[target]={'basis':basis,'basis_sha256':sha256(source),'candidate_sha256':sha256(path)}
def server(text):
 text=text.replace('from .ssh_stream import','from .tr17_ssh_stream import')
 text=text.replace('server_trial_agent','tr17_server_agent').replace('server_trial_worker','tr17_server_worker')
 text=text.replace('from .clock_health import','from .tr17_clock_health import')
 # Actual inputs are a new explicit fork blob or the latest arm-native graph;
 # never a fabricated legacy numeric capsule or a parent league import.
 start=text.index("    elif mode=='derived_scientific':")
 end=text.index("\n    elif mode==",start+10)
 block="""    elif mode=='derived_scientific':
        from .tr17_prepare import validate_local
        validate_local(project,config,deadline,current_run_id=output.name)
        originals,mapping,training,audit=input_objects(project,source,config)
        fork=config.get('TR17_fork_input')
        if fork:
            path=project/fork['path']
            if sha256(path)!=fork['sha256'] or path.stat().st_size!=fork['bytes']:raise ValueError('Exact fork blob changed')
            originals[fork['sha256']]=path
            mapping.append({'path':'inputs/TR17-fork.pt','sha256':fork['sha256'],'bytes':fork['bytes']})
        manifest={'schema_version':1,'mode':mode,'files':[{'file':digest+'.blob','sha256':digest,'bytes':path.stat().st_size,'expanded_bytes':0} for digest,path in originals.items()],
            'file_map':mapping,'training_config':training,'TR17_arm':config['TR17_arm'],
            'TR17_fork_input':fork,'existing_restore_source':config.get('existing_restore_source'),
            'source_v2':config.get('source_v2'),'TR17_frozen_start':config.get('TR17_frozen_start'),
            'TR17_engineering_case':config.get('TR17_engineering_case'),
            'online_archive_enabled':True,'archive_storage_codec':'gzip','cooperative_resource_control':True,
            'reserved_future_bytes':config['reserved_future_bytes'],'engineering_only':config['engineering_only'],
            'TR17_native_acceptance':config['engineering_only'],
            'require_exact_restored_GPU_state':True}
        if config.get('TR17_input_capsule'):
            manifest['input_capsule']=config['TR17_input_capsule'];manifest['files']=[]
"""
 text=text[:start]+block+text[end:]
 needle="'maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':60}"
 assert needle in text;text=text.replace(needle,"'maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':60,'arm':config['TR17_arm']}",1)
 # No legacy retained-numeric transfer path applies to this explicit fork.
 text=text.replace("if config.get('retained_numeric_reference'):","if False and config.get('retained_numeric_reference'):")
 return text
create('ptcg_lab/tr17_server.py','ptcg_lab/server_trial.py',server)
def agent(text):
 text=text.replace('SOURCE_ENVELOPE_MAX=1024*1024','SOURCE_ENVELOPE_MAX=2*1024*1024')
 text=text.replace('SOURCE_ENVELOPE_MAX = 1024*1024','SOURCE_ENVELOPE_MAX = 2*1024*1024')
 text=text.replace('SOURCE_ENVELOPE_MAX=2**20','SOURCE_ENVELOPE_MAX=2**21')
 text=text.replace('SOURCE_ENVELOPE_MAX = 2**20','SOURCE_ENVELOPE_MAX = 2**21')
 return text
create('ptcg_lab/tr17_server_agent.py','ptcg_lab/server_trial_agent.py',agent)
def worker(text):
 start=text.index("        elif mode=='derived_scientific':")
 end=text.index("\n        elif mode==",start+10)
 block="""        elif mode=='derived_scientific':
            if manifest.get('new_diagnostic_identity')!='TR17':raise ValueError('New worker is TR17-only')
            from .tr17_prepare import prepare
            config=prepare(root,job,ticket,manifest,engine_hash)
            execute([python,'-B','-m','ptcg_lab.tr17_train','--config',str(job/'payload-config.json'),'--output',str(job)],deadline-600)
            execute([python,'-B','-m','ptcg_lab.tr17_cold_recovery','--ticket',str(ticket_path)],deadline-30)
            training=read_json(job/'metrics.json');cold=read_json(job/'framework-v2-cold-recovery.json')
            restored=read_json(job/'latest-exact-GPU-restore.json')
            if not restored['complete'] or not cold['complete']:raise ValueError('Actual current-architecture GPU/cold restore incomplete')
            metrics={**training,'at':utcnow(),'complete':bool(training.get('complete')),
                'engineering_only':manifest['engineering_only'],'scientific_training':not manifest['engineering_only'],
                'scientific_decision_credit':0 if manifest['engineering_only'] else training.get('new_unique_PPO_trained_decisions',0),
                'derived_inheritance':read_json(job/'derived-inheritance.json'),'actual_config':config,
                'last_training_progress':read_json(job/'progress.json'),'fresh_cold_recovery':cold,
                'gpu_index':ticket['gpu_index'],'gpu_uuid':ticket['gpu_uuid'],'engine':engine,'promotion_eligible':False}
"""
 return text[:start]+block+text[end:]
create('ptcg_lab/tr17_server_worker.py','ptcg_lab/server_trial_worker.py',worker)
create('ptcg_lab/tr17_ssh_stream.py','ptcg_lab/ssh_stream.py',lambda text:text.replace('server_trial_agent','tr17_server_agent'))
create('ptcg_lab/tr17_transport.py','ptcg_lab/tr16_transport.py')
create('ptcg_lab/tr17_clock_health.py','ptcg_lab/clock_health.py')
# Shared kernel enforcement gains an explicit new-stage branch. No old ticket's
# numbers, identifier handling or deadline semantics are changed.
path=ROOT/'ptcg_lab/systemd_job.py';text=path.read_text(encoding='utf-8')
needle="        if ticket.get('new_diagnostic_identity')=='TR16':\n            from .tr16_scope import validate_remote"
assert needle in text;text=text.replace(needle,"        if ticket.get('new_diagnostic_identity')=='TR17':\n            from .tr17_scope import validate_remote\n        elif ticket.get('new_diagnostic_identity')=='TR16':\n            from .tr16_scope import validate_remote",1)
compile(text,str(path),'exec');path.write_text(text,encoding='utf-8')
path=ROOT/'ptcg_lab/active_clock.py';text=path.read_text(encoding='utf-8')
text=text.replace("('TR16','tr16_native')","('TR16','tr16_native'),('TR17','tr17_native')",1)
needle='            from .clock_health import ReservedHealthPublisher'
assert needle in text;text=text.replace(needle,"            if read_json(self.job/'ticket.json').get('new_diagnostic_identity')=='TR17':\n                from .tr17_clock_health import ReservedHealthPublisher\n            else:\n                from .clock_health import ReservedHealthPublisher",1)
compile(text,str(path),'exec');path.write_text(text,encoding='utf-8')
path=ROOT/'ptcg_lab/server_trial.py';text=path.read_text(encoding='utf-8');needle='def run(config,output):\n'
assert needle in text;text=text.replace(needle,needle+"    if config.get('forward_phase')=='TR17':\n        from .tr17_server import run as tr17_run\n        return tr17_run(config,output)\n",1)
compile(text,str(path),'exec');path.write_text(text,encoding='utf-8')
atomic_json(DEST/'SERVER_RUNTIME_CANDIDATE_STAGED.json',{'at':utcnow(),'candidates':records,
 'old_server_agent_and_worker_unchanged':True,'TR17_new_scope_only_shared_dispatch':True,
 'source_map_decoded_bound_intended_bytes':2**21,'control_frame_bound_unchanged_bytes':2**20,
 'native_GPU_not_yet_admitted':True})
print({'staged_new_modules':len(records),'old_scope_numbers_unchanged':True,'GPU_acceptance_pending':True})
