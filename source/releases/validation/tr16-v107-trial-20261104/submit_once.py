"""One explicitly authorized platform trial; never retries an uncertain upload."""
from pathlib import Path
import datetime,hashlib,json,os
from kaggle.api.kaggle_api_extended import KaggleApi
BASE=Path(__file__).resolve().parent;os.chdir(BASE)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,v):p.write_text(json.dumps(v,default=str,indent=2)+'\n',encoding='utf-8')
archive=BASE/'submission.tar.gz';digest=hashlib.sha256(archive.read_bytes()).hexdigest()
auth=read(BASE/'trial-authorization.json');assert digest==auth['archive_sha256']
proof=read(BASE/'linux-accepted.json');m=proof['metrics']
assert proof['accepted'] and m['complete'] and m['linux_execution_observed'] and m['cpu_only_observed']
assert m['all_observed_actions_match_source'] and m['archive_sha256']==digest and m['model_sha256']==auth['model_sha256']
receipt=BASE/'kaggle-submission-receipt.json'
if receipt.exists():raise RuntimeError('Existing submission record: reconcile it, do not repeat upload')
api=KaggleApi();api.authenticate();slug='the-pokemon-company-ptcg-ai-battle-challenge-playground'
existing=api.competition_submissions(slug) or []
rows=[r.to_dict() for r in existing]
write(BASE/'submissions-before.json',rows)
marker='TR16-v107-839120-'+digest[:12]
assert not any(marker in str(r) for r in rows),'Already submitted'
assert len(rows)<6,'Project submission limit needs reconciliation'
today=datetime.datetime.now(datetime.timezone.utc).date()
today_count=sum(datetime.datetime.fromisoformat(str(r['date']).replace('Z','+00:00')).date()==today for r in rows)
assert today_count<2,'Project daily submission limit reached'
assert auth['user_instruction']=='将TR16提交到kaggle榜看看情况'
record={'at':now(),'competition':slug,'model_sha256':auth['model_sha256'],'archive_sha256':digest,'marker':marker,'status':'upload_started','trial_only':True,'scientific_promotion':False,'one_upload_only':True}
write(receipt,record)
try:
 response=api.competition_submit('submission.tar.gz',marker+'; user-authorized platform trial, no champion promotion',slug,quiet=True)
 record.update(status='upload_response_received',response=response.to_dict(),response_at=now());write(receipt,record)
 print(json.dumps(record,default=str))
except Exception as e:
 record.update(status='upload_outcome_requires_reconciliation',error_type=type(e).__name__,at_error=now());write(receipt,record)
 raise
