"""Stop only the manifest-bound owned unit; no replacement GPU attempt."""
import datetime,json,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,save_new,sha
from execution_boundaries import latch_failure
from fenced_terminal_support import finish_failed_exchange
started=time.monotonic();reg=read(ROOT/'reports/PREACCEPT_REGISTRATION.json');case=reg['run_case'];folder=ROOT/'reports'/('job-'+case)
reason='Static end-to-end contract defect: short partial PPO path does not generate TR17-selfplay-snapshot-audit.json, while unchanged full-update closeout requires it. Stop before waste; no replacement or long batch.'
latch_failure(ROOT,case,reason)
save_new(ROOT/'reports/PREACCEPT_CONTRACT_DEFECT.json',{'status':'PROVEN_SOURCE_CONTRACT_DEFECT','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'case':case,'reason':reason,'short_worker_sha256':sha(ROOT/'control_preaccept_worker.py'),'closeout_sha256':sha(ROOT/'closeout_bundle.py'),'required_file':'TR17-selfplay-snapshot-audit.json','producer':'TR17League.freeze after complete PPO update; deliberately absent from this partial-only cut','not_an_observed_native_FileNotFoundError':True,'original_failure_and_all_fees_retained':True,'long_batch_started':False,'automatic_replacement':False,'science_credit':0})
try:
 proof=finish_failed_exchange(read(folder/'REQUEST.json'),folder)
 save_new(ROOT/'reports/STOP_LOSS_OWNED_TERMINAL_PROOF.json',{'status':'OWNED_UNIT_STOPPED_AND_EMPTY_CGROUP_PROVEN','proof':proof,'reason':reason,'science_credit':0})
 print(json.dumps(proof))
finally:
 save_new(ROOT/'reports/preparation-contract-defect-stop.json',{'aggregation_id':'framework-v12-contract-defect-stop','kind':'CPU','charged_seconds':time.monotonic()-started,'science_credit':0})
