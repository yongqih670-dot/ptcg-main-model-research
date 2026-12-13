"""Accept the actual CPU repair evidence without renewing scientific scope."""
import copy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';state=read_json(sp)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect actual check first')
validate_no_unreconciled_remote(root,state);before=copy.deepcopy(state)
run=root/'runs/20261025T195918Z_post-tr05-journal-io-acceptance_b09c17';m=read_json(run/'metrics.json');a=m['audit']
if not m.get('complete') or not m.get('actual_journal_and_checkpoint_IO_passed') or not a.get('passed'):
    raise ValueError('Actual complete component check missing')
if (a['GPU_visible_devices'],a['optimizer_steps'],a['training_samples_collected'])!=(0,0,0):raise ValueError('Engineering check exceeded no-training scope')
j=a['journal_capacity'];reads=a['retained_reference_read_measurements'];commits=a['CPU_serialization_commits']
if j['records_written_and_read_back']!=724 or not 512*1024<j['actual_bytes']<8*2**20 or not j['record_payloads_losslessly_reconstructed']:
    raise ValueError('Actual journal record capacity incomplete')
for field in ['retained_indexes_and_protected_hashes_equal','full127_model_97_optimizer_and_RNG_payloads_exact','Python_numpy_CPU_RNG_unchanged','changed_file_rejected_within_same_cache','source_files_unchanged']:
    if a.get(field) is not True:raise ValueError('Actual correctness acceptance missing '+field)
if commits[0]['checkpoint']!=commits[1]['checkpoint'] or reads['one_transaction_cache']['full_hash_input_bytes']*2!=reads['uncached']['full_hash_input_bytes']:
    raise ValueError('Actual identical full payload/read reduction differs')
if m['kernel_final']['cpu.max']!='200000 100000' or int(m['kernel_final']['memory.max'])!=4*2**30 or m['cgroup_memory_peak_bytes']>4*2**30 or m['peak_workspace_bytes']>10*2**30 or m['minimum_free_bytes']<20*2**30:
    raise ValueError('Actual hard resource profile differs')
critical=['ptcg_lab/resource_journal.py','ptcg_lab/server_trial_worker.py','ptcg_lab/checkpoint_refs.py','ptcg_lab/training_checkpoint.py','ptcg_lab/rl_resume.py','ptcg_lab/archive_outbox.py','ptcg_lab/train_ppo.py','ptcg_lab/server_io_check.py']
frozen=read_json(run/'remote-source.json')
if any(sha256(root/name)!=frozen[name] for name in critical):raise ValueError('Accepted server repair source changed since actual run')
def evidence(p):return {'path':p.relative_to(root).as_posix(),'sha256':sha256(p)}
receipt={'at':utcnow(),'status':'actual_CPU_repair_acceptance_passed','run_id':run.name,
    'metrics':evidence(run/'metrics.json'),'audit':evidence(run/'remote-results/journal-io-audit.json'),
    'terminal':evidence(run/'remote-terminal.json'),'accepted_server_source_hashes':{n:frozen[n] for n in critical},
    'actual_journal_records':724,'actual_journal_bytes':j['actual_bytes'],'record_capacity_not_two_hour_elapsed_training':True,
    'actual_hash_read_bytes':reads,'full_payload_and_sampling_RNG_exact':True,'changed_file_rejection_exercised':True,
    'GPU_used':0,'optimizer_steps':0,'scientific_attempts_renewed':0,'TR04_TR05_remain_invalid':True,
    'all_numeric_budgets_and_final_qualification_unchanged':True}
rp=root/'research/autonomy/engineering/post-TR05-journal-IO-actual-acceptance-20261026.json'
if rp.exists():raise RuntimeError('Actual acceptance receipt already exists')
atomic_json(rp,receipt)
state['shared_server_safety'].update(future_long_training_requires_journal_capacity_and_IO_acceptance=False,
    journal_and_checkpoint_IO_runtime_evidence=evidence(rp))
state['hybrid_execution'].update(resource_log_capacity_runtime_verified=True,checkpoint_hash_transaction_reuse_runtime_verified=True)
state['research_stage']['engineering_tasks']['POST_TR05_JOURNAL_IO_ACCEPTANCE'].update(status='completed',result_evidence=evidence(rp))
state.update(updated_at=utcnow(),current_phase='POST_TR05_CPU_REPAIRS_ACTUALLY_ACCEPTED_LOCAL_CAPACITY_NEXT',
    next_action='Restore local artifact margin by exact validated redundant-installcache retirement; run actual localLinuxCPU probe. Future genuinely distinct research requires new exact preregistration/route/source review, unchanged final gates and no TR04/TR05 attempt renewal.')
for key in ['budget_used','champion_run_id','release_anchor_run_id','consecutive_valid_runs_without_promotion']:
    if state[key]!=before[key]:raise ValueError('Acceptance changed historical ledger '+key)
if state['research_stage']['hypotheses']!=before['research_stage']['hypotheses']:raise ValueError('Engineering acceptance changed scientific results')
atomic_json(sp,state)
print({'accepted_actual_CPU_check':run.name,'hash_read_reduction':.5,'GPU_used':0,'optimizer_steps':0,'training_attempts_renewed':0})
