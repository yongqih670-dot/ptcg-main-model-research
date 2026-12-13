"""Diagnosed zero-update repair from received v2 objects, never original restart."""
import time
START=time.monotonic()
import copy
import io
from pathlib import Path
import sys
import torch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.ppo_accounting import checkpoint_decisions
from ptcg_lab.tr13_scope import AUTH
from execute_TR13 import idle_state,register_config,reference,DEST

rid=sys.argv[1];source=ROOT/'runs'/rid;state=idle_state()
attempts=read_json(source/'attempts.json')
if attempts[-1]['status']!='failed':raise ValueError('Repair requires the retained failed attempt')
driver=read_json(source/'remote-results/metrics.json');index=read_json(source/'remote-results/recovery-v2.json')
fresh=read_json(source/'remote-results/derived-gpu-restore.json')
failure_log=(source/'remote-results/logs/payload.log').read_text(encoding='utf-8')
if 'Two reliable recovery points required' not in failure_log:
    raise ValueError('Actual original failure differs; diagnose before repair')
if driver.get('optimizer_steps_executed')!=0 or driver.get('new_sampled_decisions')!=0 or not fresh.get('same_GPU_fresh_process_rng_and_outputs_exact'):
    raise ValueError('Only the diagnosed zero-update two-point publication defect is admitted')
if len(index['points'])!=1:raise ValueError('Unexpected recovery-point count; diagnose before repair')
archive=source/'online-archive';by_object={};catalog={}
for p in sorted((archive/rid/'acks').glob('*.json')):
    ack=read_json(p);by_object[ack['object']]=ack
    if ack['sha256'] not in catalog:
        verify_archive(archive,ack)
        catalog[ack['sha256']]={'storage':'gzip_ack','sha256':ack['sha256'],
            'archive_root':archive.relative_to(ROOT).as_posix(),'ack':ack}
point=index['points'][-1]
def load(ref):
    ack=by_object.get(ref['path'])
    if not ack or (ack['sha256'],ack['bytes'])!=(ref['sha256'],ref['bytes']):raise ValueError('Missing complete original-byte archive ACK')
    return torch.load(io.BytesIO(verify_archive(archive,ack,collect=True)),map_location='cpu',weights_only=False)
model=load(point['model']['object']);tail=load(point['tail']);value={**model,**tail};value.pop('v2_reference_map')
expected=value.pop('state_semantic_sha256')
if semantic_digest(value)!=expected or checkpoint_decisions(value)!=106935 or value['version']!=15 or value.get('partial_ppo') is not None:
    raise ValueError('Repair source is not the complete unchanged scientific v15 state')
parent=torch.load(ROOT/'agents/learned/tr12-early-stop-v15/model.pt',map_location='cpu',weights_only=True)
if semantic_digest(value['model'])!=semantic_digest(parent):raise ValueError('Scientific parent weights changed')
for ref in [*point['references'],point['manifest']]:
    ack=by_object.get(ref['path'])
    if not ack or (ack['sha256'],ack['bytes'])!=(ref['sha256'],ref['bytes']):raise ValueError('Missing full graph ACK')
diagnosis={'at':utcnow(),'authority':AUTH,'failed_run_id':rid,'actual_failure':'Zero-update branch published only one v2 recovery point when pending was already in the source checkpoint.',
    'mitigation':'Unconditionally ensure two reliable points; tested real object-store helper. Resume only the fully received unchanged v2 state.',
    'two_point_acceptance':False,'engineering_repair_source_verified':True,'optimizer_steps_executed':0,
    'sampled_decisions':0,'actual_unique':106935,'model_optimizer_all_RNG_semantic_sha256':expected,
    'full_original_byte_objects_verified':len(catalog),'failed_costs_and_identity_preserved':True,
    'source_v2_index':reference(source/'remote-results/recovery-v2.json'),
    'attempts':reference(source/'attempts.json')}
diag_path=DEST/'zero-point-count-repair-diagnosis.json'
if diag_path.exists():raise FileExistsError(diag_path)
atomic_json(diag_path,diagnosis)
phase=state['forward_phases']['TR13'];previous=phase['latest_full_state_source']
phase.update(latest_full_state_source=rid,native_zero_repair=reference(diag_path))
phase['raw_limits']['engineering_run_ids']=7
phase.setdefault('engineering_failures',[]).append({'run_id':rid,'diagnosis':reference(diag_path)})
state.update(current_phase='TR13_zero_update_two_point_difference_repair',updated_at=utcnow())
atomic_json(ROOT/'research/autonomy/state.json',state)
config=read_json(ROOT/'research/autonomy/TR13-native-GPU-acceptance.config.json');lease=read_json(source/'remote-job.json')
config.update(source_run_id=rid,source_state_audit=reference(diag_path),source_point=point,
    source_v2={'index_sha256':sha256(source/'remote-results/recovery-v2.json'),'point':point},
    existing_restore_source={'run_id':rid,'manifest_sha256':sha256(source/'remote-training-manifest.json'),
        'identity':lease['identity'],'lease_epoch':lease['lease_epoch'],'cursor':point['cursor']},
    source_remote_evidence={n:sha256(source/'remote-results'/n) for n in ['recovery-v2.json','payload-config.json','league.json','derived-gpu-restore.json']},
    source_evidence={n:sha256(source/n) for n in ['remote-training-manifest.json','remote-job.json','remote-terminal.json','attempts.json']},
    source_inflight=None,complete_postcheckpoint_tail=None,
    primary_change='Diagnosed zero-update second-point publication repair from the already received complete v2 state; no optimizer step or sampling.')
numeric=config['numeric_reference'];config['retained_numeric_reference']={'path':f"jobs/{rid}/stage/{numeric['sha256']}.blob",'sha256':numeric['sha256'],'bytes':numeric['bytes']}
existing={x['sha256']:x for x in config.get('local_archive_sources',[])};existing.update(catalog)
config['local_archive_sources']=list(existing.values())
path=register_config(config,'tr13-native-v15-two-point-repair')
elapsed=time.monotonic()-START
state=idle_state();state['budget_used']['cpu_job_wall_hours']+=elapsed/3600
atomic_json(DEST/'zero-repair-preparation-CPU-charge.json',{'at':utcnow(),'CPU_job_seconds_charged':elapsed,'command':'scripts/prepare_TR13_zero_repair.py','source_run_id':rid})
atomic_json(ROOT/'research/autonomy/state.json',state)
goal=ROOT/'research/autonomy/CURRENT_GOAL.md'
with goal.open('a',encoding='utf-8') as stream:
    stream.write('\n\nTR13 已诊断一次零更新工程失败：源 checkpoint 已含 pending 时只形成一个 v2 恢复点。按本线程完成该阶段授权修复，保留失败及全部费用，只从已完整接收且科学状态不变的 v2 点补齐两点差异验收；工程登记上限由6调整为7以容纳该次已诊断失败，GPU24/CPU8/合计32小时、训练4/评测3 raw及项目/最终保护额度继续执行。诊断与实际原字节证据见 `activations/TR13-volume-100000-20261030/zero-point-count-repair-diagnosis.json`。\n')
atomic_json(DEST/'zero-repair-registration.json',{'at':utcnow(),'authority':AUTH,'previous_scientific_source':previous,
    'repair_source_run_id':rid,'configuration':reference(path),'GPU_CPU_project_and_final_reserve_limits_preserved':True})
print({'configuration':path.relative_to(ROOT).as_posix(),'same_v15_unique':106935,'verified_objects_reused':len(catalog),'preparation_CPU_seconds':elapsed})
