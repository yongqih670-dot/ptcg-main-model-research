"""Build the forward-use capsule only after the real frozen and archive gates."""
import argparse,datetime,difflib,hashlib,json,shutil
from pathlib import Path
from performance import ROOT,read,sha,check_sources
FLAGS=('action_map','replay_layout','sequence_index','outbox_index','checkpoint_reference_plan','reference_core_parameters','source_restore_transaction','immutable_staging','archive_delta_transport')
def build():
 protocol=read(ROOT/'PERFORMANCE_PROTOCOL.json');check_sources(protocol);performance=read(ROOT/'reports/FINAL_PERFORMANCE.json');archive=read(ROOT/'reports/FINAL_ARCHIVE.json')
 if performance.get('status')!='PERFORMANCE_PASS' or performance.get('passed') is not True or not all(performance['gates'].values()):raise ValueError('Every frozen performance/resource gate must pass')
 if archive.get('all_original_bytes_retained_both_sides') is not True or archive.get('complete') is not True:raise ValueError('Full original-byte independent archival closeout incomplete')
 if not read(ROOT/'reports/SHARED_TRACE_RECONSTRUCTION.json')['passed']:raise ValueError('Independent raw shared-load trace verification failed')
 digest=sha(ROOT/'PERFORMANCE_PROTOCOL.json');release=ROOT.parent/('framework-v13-release-'+digest[:16])
 release.mkdir()
 shutil.copytree(ROOT/'candidate/ptcg_lab',release/'ptcg_lab',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 shutil.copyfile(ROOT/'GPU_SHARED_AUTHORITY.json',release/'ENGINEERING_GPU_SHARED_AUTHORITY.json')
 shutil.copyfile(ROOT/'GPU_SHARED_PROPOSAL.json',release/'ENGINEERING_GPU_SHARED_POLICY.json')
 sources={p.relative_to(release).as_posix():sha(p) for p in sorted((release/'ptcg_lab').rglob('*')) if p.is_file()}
 patches=[]
 for p in sorted((ROOT/'candidate/ptcg_lab').rglob('*.py')):
  relative=p.relative_to(ROOT/'candidate');baseline=ROOT/'baseline'/relative
  old=baseline.read_text(encoding='utf-8').splitlines(keepends=True) if baseline.exists() else []
  new=p.read_text(encoding='utf-8').splitlines(keepends=True)
  if old!=new:patches.extend(difflib.unified_diff(old,new,fromfile='baseline/'+relative.as_posix(),tofile='candidate/'+relative.as_posix()))
 (release/'FORWARD.patch').write_text(''.join(patches),encoding='utf-8')
 common={'shared_GPU_qualification_conditions':protocol['shared_GPU_policy'],'shared_GPU_authority_sha256':protocol['shared_GPU_authority_sha256'],'engineering_evidence_scope':'Historical A/GPU6 and all NEW B/same fixed idle GPU4; no universal uncontended speedup claim. Future source/model/native drift requires actual necessary acceptance.', 'schema':1,'evidence_mix':{'historical_A_reused':4,'new_B_measured':4,'period_disclosure':performance['period_disclosure'],'old_V4_protocol_remains_invalid':True},'scope':'new controlled prospective jobs only; original science controller retains authority','required_controller_thread_id':'00000000-0000-0000-0000-eae5e339ca7f',
         'protocol_sha256':digest,'performance_report_sha256':sha(ROOT/'reports/FINAL_PERFORMANCE.json'),'full_archive_report_sha256':sha(ROOT/'reports/FINAL_ARCHIVE.json'),
         'runtime_sources':sources,'parent_rule':'Same latest complete original scientific state, including every positive partial optimizer step, all RNG, league, pending and cursor. Disposable engineering states are forbidden as scientific parents.',
         'model_scope':{'A_parameters':4465812,'B_parameters':6210454,'B_extensions':'zone-gru-v2 memory128 heads4','precision':'FP32/noAMP','original_model_source_sha256':'5ee2d02fa4ac987339456026d356823b614f34da8f1159a1e1f1e7f454b973ee'},
         'future_new_model_or_source_drift':'Reject stale certificate and require necessary exact-input difference acceptance before use.'}
 enabled=dict(common,status='FORMALLY_QUALIFIED_FORWARD_ENABLEMENT_PROFILE',framework_candidate_switches=dict.fromkeys(FLAGS,True),framework_candidate_archive_storage_codec='gzip',paired_local_controller_and_remote_runtime_required=True,engineering_shared_authority_does_not_authorize_future_jobs=True)
 fallback=dict(common,status='FALLBACK_PROFILE',framework_candidate_switches=dict.fromkeys(FLAGS,False))
 for name,value in [('ENABLED_PROFILE.json',enabled),('FALLBACK_PROFILE.json',fallback)]:
  (release/name).write_text(json.dumps(value,indent=2,ensure_ascii=False),encoding='utf-8')
 text=('The explicitly approved new protocol combines ALL four historical A observations with four NEW B observations. Period differences and the safety-only successful-path proof are in the performance report. The old V4 protocol remains INVALID with all failures and costs retained. Full input parity, original native compatibility, two independent cold points per case, full final state comparison, hash ACKs and original-byte retention passed.\n'
       'Use ENABLED_PROFILE.json only through the original controller and its newly authorized bounded job. Copy this source capsule to a new immutable runtime package and bind every runtime_sources hash in that job. Do not overwrite any old runtime or point old tickets at these bytes.\n'
       'Use this SAME paired source capsule for the local controller receiver and remote runtime. archive_outbox.receive_one/drain_available bind the acknowledged lossless-wire base and keep the original gzip/ACK schema. tr17_train requires framework_candidate_archive_storage_codec=gzip for the new wire flag.\n'
       'tr17_candidate_switches.install_model configures model metadata; tr17_train connects sequence/outbox/checkpoint switches; tr17_prepare routes the default-OFF source restore transaction. Shared generic NativeCheckpoints users set the explicit backend/bridge flags from the same validated profile.\n'
       'This round-only fixed idle GPU4 authority covers the four engineering B cases. It is retained as evidence and is not standing permission for future jobs. A future job needs its own authority, equal-or-stricter resource protections and necessary source/model/native/hardware difference acceptance.\n'
       'No training or scientific-state switch was started by this engineering task. Changed architectures, native binaries or source hashes need their normal difference acceptance.\n'
       'For rollback set FALLBACK_PROFILE.json on a new controlled continuation from the same latest full scientific state. Keep all costs, failed cases, positive steps, pending inputs and archive references.\n')
 (release/'INTEGRATION.txt').write_text(text,encoding='utf-8')
 result={'status':'FORMALLY_QUALIFIED_FORWARD_PACKAGE_READY','released_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'release_path':str(release),
         'enabled_profile_sha256':sha(release/'ENABLED_PROFILE.json'),'fallback_profile_sha256':sha(release/'FALLBACK_PROFILE.json'),'all_performance_gates_passed':True,'scientific_training_launched':False,'global_science_state_modified':False,
         'files':{p.relative_to(release).as_posix():sha(p) for p in sorted(release.rglob('*')) if p.is_file()}}
 (ROOT/'DELIVERY.json').write_text(json.dumps(result,indent=2),encoding='utf-8');return result
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--build',action='store_true');args=parser.parse_args()
 print(json.dumps(build() if args.build else {'mode':'PLAN_ONLY','requires':'all8 performance gates and complete original-byte archival proof'}))
