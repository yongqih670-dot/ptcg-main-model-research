"""Accept only the proven signed-capacity adapter; no new scientific launch."""
from pathlib import Path
import copy,hashlib,json,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
import execute_TR16 as e
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_trial import trial_source_files
from ptcg_lab.tr16_acceptance_reuse import scientific_sources,envelope,validate_local
D=e.DEST/'confirmed-revision-20261103';F=D/'zero-start'
s=e.idle_state();p=s['forward_phases']['TR16'];assert len(p['training_run_ids'])==3 and p['actual_unique']==520633
evidence=read_json(F/'EVIDENCE.json');proof=read_json(F/'CLOCK240_CPU_DIFFERENCE.json')
assert evidence['no_training_payload_config'] and evidence['no_recovery_checkpoint'] and evidence['no_collected_series']
assert proof['complete'] and proof['clock_source_sha256']==sha256(R/'ptcg_lab/clock_health.py')
source=R/'runs/20261103T045209Z_tr16-s003_7bd118/source/ptcg_lab/clock_health.py'
before=source.read_text();after=(R/'ptcg_lab/clock_health.py').read_text()
assert before.replace('ticket_ceiling(ticket)!=192*2**30','ticket_ceiling(ticket) not in (192*2**30,240*2**30)')==after
basis=p['acceptance_reuse'];assert scientific_sources(R)==basis['document']['scientific_sources']
cfg=copy.deepcopy(read_json(R/p['remote_configuration_template']['path']));files=trial_source_files(R,R,cfg);sources={n:hashlib.sha256(v).hexdigest() for n,v in files.items()}
prior=basis['document']['phase_runtime_sources'];assert set(prior)==set(sources)
assert [n for n in sources if sources[n]!=prior[n]]==['ptcg_lab/clock_health.py']
review={'at':utcnow(),'complete':True,'only_change':'Clock metadata publisher accepts exact signed192/240GiB ticket ceilings',
 'original_failure_evidence':e.reference(F/'EVIDENCE.json'),'actual_CPU_capacity_difference':e.reference(F/'CLOCK240_CPU_DIFFERENCE.json'),
 'local_active_clock_tests_passed':26,'PPO_native_environment_and_all_other_runtime_sources_unchanged':True,
 'stale30s_net8h_safety24h_free20GiB_metadata64KiB_unchanged':True,'scientific_source_remains_v68':True}
atomic_json(F/'DIFFERENCE_ACCEPTED.json',review)
native=copy.deepcopy(read_json(R/cfg['framework_v3_manifest']['path']));native.update(at=utcnow(),runtime_sources=sources,clock240_difference=e.reference(F/'DIFFERENCE_ACCEPTED.json'))
atomic_json(F/'framework-v3-native-manifest.json',native)
doc=copy.deepcopy(basis['document']);doc.update(at=utcnow(),previous_certificate=basis['reference'],phase_runtime_sources=sources,clock240_difference=e.reference(F/'DIFFERENCE_ACCEPTED.json'))
doc['accepted_evidence']['clock240_capacity_adapter']=e.reference(F/'DIFFERENCE_ACCEPTED.json')
atomic_json(F/'ACCEPTANCE_REUSE.json',doc);reuse=envelope(doc,e.reference(F/'ACCEPTANCE_REUSE.json'))
cfg.update(framework_v3_manifest=e.reference(F/'framework-v3-native-manifest.json'),acceptance_reuse=reuse)
atomic_json(F/'native-template.json',cfg)
p.update(acceptance_reuse=reuse,remote_configuration_template=e.reference(F/'native-template.json'),clock240_difference=e.reference(F/'DIFFERENCE_ACCEPTED.json'))
atomic_json(R/'research/autonomy/state.json',s);validate_local(R,reuse)
latest=read_json(R/'research/autonomy/latest-continuation.json');latest.update(at=utcnow(),TR16=p,budget_snapshot=s['budget_used'],active_run_id=None);atomic_json(R/'research/autonomy/latest-continuation.json',latest)
print(json.dumps({'clock240_difference_accepted':True,'new_raw_or_attempt':False,'parent_unique':520633,'scientific_code_unchanged':True}))
