"""Launch the same unstarted evaluation after a verified sandbox-only failure."""
from pathlib import Path
import datetime,os,subprocess,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
BASE=ROOT/'research/autonomy/activations/TR16-volume-600000-20261102';DEST=BASE/'v107-endpoint-evaluation-20261104'
s=read_json(ROOT/'research/autonomy/state.json');p=s['forward_phases']['TR16']
assert not s.get('active_job') and not s.get('active_run_id') and not p['evaluation_run_ids']
assert p['endpoint_evaluation_only'] and p['no_further_training'] and not (BASE/'executor.lock').exists()
old=read_json(DEST/'FINITE_EVALUATION_LAUNCHED.json')['process']
try:assert abs(psutil.Process(old['pid']).create_time()-old['created'])>1
except psutil.NoSuchProcess:pass
prior=read_json(DEST/'CPU_PREPARATION_CONTROLLER_ANALYSIS_ACCOUNTING.json')
assert prior['charged'] and not (DEST/'CONTROLLER_RESTARTED_002.json').exists()
ended=datetime.datetime.fromisoformat(prior['at']).timestamp()
atomic_json(DEST/'CONTROLLER_RESTARTED_002.json',{'at':utcnow(),'monotonic':time.monotonic()-max(0,time.time()-ended),
 'original_launcher_failure':'Sandbox access denial in full-capacity scan before any evaluation raw allocation',
 'original_evaluation_raw_count':0,'original_research_raw_count':s['budget_used']['executed_research_experiments'],
 'actual_original_capacity_scan_passed_GiB':160.04307949822396,
 'no_ACL_capacity_threshold_or_scientific_input_change':True,
 'prior_CPU_accounting':{'path':str((DEST/'CPU_PREPARATION_CONTROLLER_ANALYSIS_ACCOUNTING.json').relative_to(ROOT)).replace('\\','/'),'sha256':sha256(DEST/'CPU_PREPARATION_CONTROLLER_ANALYSIS_ACCOUNTING.json')}})
command=[sys.executable,'-B','-X','utf8',str(ROOT/'scripts/TR16_v107_evaluation_only.py')]
flags=subprocess.CREATE_NO_WINDOW|subprocess.DETACHED_PROCESS if os.name=='nt' else 0
process=subprocess.Popen(command,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=flags,close_fds=True,env=dict(os.environ,PYTHONUTF8='1'))
identity={'pid':process.pid,'created':psutil.Process(process.pid).create_time()}
receipt={'at':utcnow(),'process':identity,'command':command,'controller_source_sha256':sha256(ROOT/'scripts/TR16_v107_evaluation_only.py'),
 'CPU_only':True,'frozen_evaluation_BO3':2450,'scientific_training_stays_stopped':True,'no_new_Goal_chat_agent_heartbeat':True}
atomic_json(DEST/'FINITE_EVALUATION_LAUNCHED_002.json',receipt)
atomic_json(DEST/'ACTIVE_FINITE_EVALUATION.json',receipt)
time.sleep(2);print({'controller':identity,'alive':psutil.pid_exists(process.pid)})
