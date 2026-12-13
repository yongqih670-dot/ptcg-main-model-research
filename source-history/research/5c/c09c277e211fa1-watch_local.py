"""Cheap local foreground snapshot; never scans the project or contacts GPU."""
import datetime,json,pathlib,psutil,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
began=time.process_time();p=ROOT/'reports';now=datetime.datetime.now(datetime.timezone.utc)
phase=json.loads((p/'VERIFIED_FRAMEWORK_PROGRESS.json').read_text(encoding='utf-8'))['phase'];regs=[json.loads(f.read_text(encoding='utf-8')) for f in sorted(p.glob('benchmark-registration-*.json'))]
row={'at':now.isoformat(),'unix':now.timestamp(),'RAM_GiB':round(psutil.virtual_memory().available/2**30,2),'phase':phase,'registrations':len(regs),'case':regs[-1]['run_case'] if regs else None,'variant':regs[-1]['variant'] if regs else None}
if phase not in ['SEAL_ALL_FEES','FINAL_ACCEPTANCE','FINITE_COMPLETION_TERMINAL']:
 stamp=now.strftime('%Y%m%dT%H%M%S%fZ');fee={'aggregation_id':'framework-v7-local-snapshot-'+stamp,'kind':'CPU','charged_seconds':time.process_time()-began,'method':'Actual local state/RAM read process CPU; no project census, SSH or waiting.','science_credit':0}
 with (p/('preparation-local-snapshot-'+stamp+'.json')).open('x',encoding='utf-8') as f:json.dump(fee,f,indent=2)
print(json.dumps(row),flush=True)
