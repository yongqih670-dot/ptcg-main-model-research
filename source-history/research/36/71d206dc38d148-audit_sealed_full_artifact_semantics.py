"""Read only the sealed original bytes; validate the full phase contract."""
import datetime,json,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(PROJECT))
from lifecycle_scope import read,sha,validate_single_result
from performance_legacy import read_job_report
from shared_trace_check import original_bytes
def main():
 began=time.monotonic();final=read(ROOT/'FINAL_ACCEPTANCE.json')
 if final['status']!='B_FULL_LIFECYCLE_PASS_PERFORMANCE_UNMEASURED':raise ValueError('No completed single full lifecycle to accept')
 if (PROJECT/'research/autonomy/job.lock').exists():raise ValueError('Controlled job remains active')
 archive=read(ROOT/'reports/FINAL_ARCHIVE.json');verified=read(ROOT/'reports/VERIFIED_LOCAL_ORIGINAL_HASHES.json');case=final['case'];folder=ROOT/'reports'/('job-'+case);raw=read_job_report(folder);s=validate_single_result(raw)
 source=archive['original_cases'][case];archival=read_job_report(ROOT/'reports'/('job-'+source['archive_case']))['summary'];ref=archival['catalog_reference'];catalog=json.loads(original_bytes(verified[ref['sha256']]))
 if catalog['source_case']!=case or catalog['original_source_manifest_sha256']!=raw['ticket']['manifest_sha256']:raise ValueError('Original catalog binding differs')
 files={x['path']:x for x in catalog['files']};prefix='packet/'+case+'/'
 def j(name):
  row=files[prefix+name];data=original_bytes(verified[row['sha256']])
  if len(data)!=row['bytes']:raise ValueError('Original byte size differs')
  return json.loads(data)
 contract=read(ROOT/'reports/FULL_ARTIFACT_CONTRACT.json');required=contract['required_files']
 for item in required:
  row=files[prefix+item['name']]
  if row['sha256'] not in verified or row['bytes']==0 and not item['allow_empty']:raise ValueError('Required original absent or illegally empty')
 full=j('full-update.json')
 if (full['version'],full['decisions'],full['unique_PPO_trained_decisions'],full['positive_optimizer_steps'])!=(111,8335,8335,54) or sum(not step['skipped_for_kl'] for step in full['steps'])!=54:raise ValueError('Genuine full update semantic contract differs')
 audit=j('TR17-selfplay-snapshot-audit.json');event=audit['events'][-1]
 if not audit['opponent_fixed_for_whole_BO3'] or not audit['refresh_only_after_complete_PPO_commit'] or event['version']!=111 or event['event']!='full_PPO_commit_snapshot_refresh' or not event['snapshot_matches_committed_actor']:raise ValueError('Real complete-update snapshot publication missing')
 league=j('league.json');snapshot_matches=[r for p,r in files.items() if p.startswith(prefix) and r['sha256']==event['snapshot_sha256'] and r['bytes']>0]
 if not snapshot_matches or event['snapshot_sha256'] not in json.dumps(league):raise ValueError('Snapshot bytes/league references differ')
 cold=[j('cold-'+str(i)+'.json') for i in (0,1)]
 if len({x['fresh_process_pid'] for x in cold})!=2 or any(x['status']!='PASS' or not x['full_state_exact'] or not x['all_RNG_exact'] or x['next_step_max_error']>5e-6 for x in cold):raise ValueError('Sealed actual independent cold states differ')
 for i,c in enumerate(cold):
  if j('cold-source-point-'+str(i)+'.json')['commit_id']!=c['commit_id']:raise ValueError('Cold source commit binding differs')
 parity=j('TR17-real-input-parity.json')
 if parity['real_decisions']!=8335 or parity['conditional_steps']!=9170 or not parity['complete'] or any(parity[k]>1e-4 for k in ['all_action_probability_max_abs','selected_logp_max_abs','value_max_abs']):raise ValueError('Sealed full parity failed')
 native=j('native-replay.json')
 if not native['all_actions_features_trajectories_sampler_RNG_exact'] or len(native['BO3'])!=2 or not all(x['complete_BO3'] for x in native['BO3']):raise ValueError('Actual native replay differs')
 binding=j('ticket.json')
 if binding['run_id']!=case or binding['unit']!=raw['ticket']['unit'] or binding['source_manifest_sha256']!=raw['ticket']['manifest_sha256'] or binding['parent_ticket_sha256']!=files['ticket.json']['sha256']:raise ValueError('Original unit/manifest/ticket chain differs')
 if raw['terminal']['MainPID']!='0' or raw['terminal']['ControlGroup'] or raw['terminal']['ExecMainStatus']!='0':raise ValueError('Natural empty-cgroup terminal proof missing')
 if max(s['completed_full_ACK_gaps_seconds'])>800 or not raw['watchdog']['no_clock_reset_during_cold_restore']:raise ValueError('Reliable checkpoint clock differs')
 if read(ROOT/'reports/SINGLE_TRACE_RECONSTRUCTION.json')['status']!='PASS':raise ValueError('Full original sensor frame replay missing')
 result={'status':'PASS_SEALED_FULL_PHASE_ARTIFACT_SEMANTICS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'case':case,'catalog_sha256':ref['sha256'],'all23_required_originals_present_and_independently_verified':True,'required_original_refs':{x['name']:files[prefix+x['name']] for x in required},'actual_full_update':{'version':full['version'],'decisions':full['decisions'],'successful_first_epoch_unique':full['unique_PPO_trained_decisions'],'positive_optimizer_steps':full['positive_optimizer_steps']},'real_snapshot_publication':event,'snapshot_original_byte_refs':snapshot_matches,'two_distinct_real_cold_processes_and_exact_states_RNG':True,'normal_native0_and_empty_cgroup':True,'source_unit_ticket_and_manifest_chain_exact':True,'all_original_XML_frames_replayed':True,'maximum_reliable_ACK_gap_seconds':max(s['completed_full_ACK_gaps_seconds']),'no_synthetic_full_update_or_placeholder_or_missing_artifact_substitution':True,'performance_unmeasured':True,'formal_enablement':False,'science_credit':0,'wall_seconds':time.monotonic()-began,'cost':'covered by precharged final120second audit allowance; no duplicate charge'}
 with (ROOT/'reports/SEALED_FULL_ARTIFACT_SEMANTICS_ACCEPTANCE.json').open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
 print(json.dumps({k:v for k,v in result.items() if k not in ['required_original_refs','snapshot_original_byte_refs']}))
if __name__=='__main__':main()
