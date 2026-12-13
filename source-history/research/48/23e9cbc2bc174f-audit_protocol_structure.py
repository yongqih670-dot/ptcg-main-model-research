"""Exercise complete freeze assembly locally; never create real authority."""
import copy,json,pathlib,sys,time
R=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R.parents[4]))
import performance as p
from round_scope import read,sha,save,sources
from shared_gpu_policy import GPU
original=(p.authority,p.read,p.sha,p.save);captured={};began=time.monotonic()
def fixture_read(path):
 path=pathlib.Path(path)
 if path==R/'reports/FRESH_SHARED_LOAD.json':return {'status':'READ_ONLY_LOAD_OBSERVED','samples':300,'elapsed_seconds':300,'identities':{},'coverage':1.,'maximum_gap_seconds':1.,'foreign_process_count_max':0,'GPU':GPU,'at_unix':time.time(),'CPU_fixture_only':True}
 value=read(path)
 if path==R/'reports/FRESH_ROUND_CAPACITY.json':value=copy.deepcopy(value);value['observed_unix']=time.time();value['CPU_fixture_only']=True
 return value
def fixture_sha(path):return '0'*64 if pathlib.Path(path)==R/'B4_AUTHORITY.json' else sha(path)
def fixture_save(path,value):
 if pathlib.Path(path)!=R/'PERFORMANCE_PROTOCOL.json':raise ValueError('CPU protocol audit cannot write activation or measurement')
 captured.update(value)
try:
 p.authority=lambda:True;p.read=fixture_read;p.sha=fixture_sha;p.save=fixture_save;result=p.freeze()
finally:p.authority,p.read,p.sha,p.save=original
assert not (R/'PERFORMANCE_PROTOCOL.json').exists() and not (R/'B4_AUTHORITY.json').exists()
assert [r['variant'] for r in result['order']]==['baseline','candidate','candidate','baseline'] and len(result['historical_A_rows'])==4
assert result['timing_contract']['B_required_CPU_original_archive_in_primary'] and result['timing_contract']['both_B_variants_identical_boundaries']
assert len(result['required_artifacts'])==23 and result['qualification']['B']['expected_successful_first_epoch_unique']==8335
assert result['cost_forecast']['B']['bounded_case_seconds']==9960 and result['new_ticket_policy']['GPU_whole_seconds']==10200
packet_bytes=sum(r['bytes'] for r in result['source_files'].values())+len(json.dumps(result,indent=2).encode())+4096
assert packet_bytes<8*2**20 and len(result['source_files'])+2<=650
report={'status':'PASS_LOCAL_COMPLETE_PROTOCOL_ASSEMBLY_NOT_A_MEASUREMENT_FREEZE','at':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),'checks':['complete fixed ABBA order and all historical A','full8335 batch and original complete-state consumer fields','23 required full-update/snapshot/cold/native/parity artifact producers','same complete CPU-original-archival E2E timing boundary for both B variants','unchanged GPU9960 runtime plus240 whole reserve','same original-input-only initial archive cache','packet fits original8MiB/650 files including4096byte future authority reserve','actual primary authority and resource admission bypassed only in this explicit local fixture; no files activated'],'future_full_packet_upper_estimate_bytes':packet_bytes,'future_files_upper_estimate':len(result['source_files'])+2,'real_GPU_or_activation_started':False,'actual_authority_file_exists':False,'real_protocol_file_exists':False,'source_hashes':{q.name:sha(q) for q in R.glob('*.py')},'wall_seconds':time.monotonic()-began,'cost':'covered by precharged final-plan-audit60seconds'}
save(R/'reports/PROTOCOL_STRUCTURE_ACCEPTANCE.json',report);print(json.dumps({k:v for k,v in report.items() if k not in ['checks','source_hashes']}))
