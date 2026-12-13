"""Bind one newest-state CUDA restore and official maintenance-window BO3."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,sha256
from scripts.execute_TR13 import register_config,DEST
ROOT=Path(__file__).resolve().parents[1];state=read_json(ROOT/'research/autonomy/state.json');phase=state['forward_phases']['TR13']
assert not state.get('active_run_id')
rid='20261030T071000Z_tr13-volume-segment-002_7b18a5';source=ROOT/'runs'/rid
audit='20261030T103801Z_tr13-timeout-latest-local-recovery_dfc15a';proof=read_json(ROOT/'runs'/audit/'metrics.json')
assert proof['local_full_state_recovery_verified'] and proof['actual_unique']==123455
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
cfg=read_json(source/'config.json');lease=read_json(source/'remote-job.json');difference=DEST/'timeout-repair/TARGETED_DIFFERENCE.json'
cfg.pop('acceptance_reuse',None)
cfg.update(engineering_only=True,parent_acceptance_only=False,no_training_updates=True,GPU_cursor_difference_required=False,
 hypothesis_id='TR13_TIMEOUT_RECOVERY',training_wall_seconds=5400,source_run_id=rid,source_v2={'index_sha256':proof['source_v2_index_sha256'],'point':proof['latest_point']},
 source_point=proof['latest_point'],source_state_audit=ref(ROOT/'runs'/audit/'metrics.json'),
 existing_restore_source={'run_id':rid,'manifest_sha256':sha256(source/'remote-training-manifest.json'),'identity':lease['identity'],'lease_epoch':lease['lease_epoch'],'cursor':proof['latest_point']['cursor']},
 source_evidence={n:sha256(source/n) for n in ['remote-training-manifest.json','remote-job.json','remote-terminal.json','attempts.json']},
 source_remote_evidence={n:sha256(source/'remote-results'/n) for n in ['recovery-v2.json','payload-config.json','league.json']},
 TR13_timeout_acceptance={'basis_acceptance':phase['acceptance_reuse'],'difference_reference':ref(difference),'difference_document':read_json(difference),
                         'local_recovery_audit':ref(ROOT/'runs'/audit/'metrics.json')},
 primary_change='Only latest v17 full-state CUDA restore and one complete original-rules BO3 validating between-step maintenance.',
 success_criteria='Exact latest model/optimizer/allRNG; same fixed PPO opponent; both DONE; action/total official time limits unchanged; no scientific training.')
cfg['local_archive_sources']=read_json(ROOT/'runs'/audit/'verified-archive-catalog.json')['objects']
path=register_config(cfg,'tr13-timeout-latest-GPU-and-BO3');print(path.relative_to(ROOT).as_posix())
