"""Read submission/episode state and preserve timestamped platform evidence."""
from pathlib import Path
import datetime,json
from kaggle.api.kaggle_api_extended import KaggleApi

BASE=Path(__file__).resolve().parent
receipt=json.loads((BASE/'kaggle-submission-receipt.json').read_text())
api=KaggleApi();api.authenticate()
rows=[r.to_dict() for r in (api.competition_submissions(receipt['competition']) or [])]
matches=[r for r in rows if receipt['marker'] in str(r.get('description',''))]
if len(matches)!=1: raise RuntimeError('Reconcile submission identity before any further upload')
row=matches[0];sid=int(row['ref'])
episodes=[e.to_dict() for e in api.competition_list_episodes(sid)]
now=datetime.datetime.now(datetime.timezone.utc)
snapshot={'at':now.isoformat(),'submission_id':sid,'submissions':rows,'episodes':episodes}
payload=json.dumps(snapshot,default=str,indent=2)
(BASE/('platform-status-'+now.strftime('%Y%m%dT%H%M%SZ')+'.json')).write_text(payload,encoding='utf-8')
(BASE/'platform-validation.json').write_text(payload,encoding='utf-8')
print(json.dumps({'at':now.isoformat(),'submission':row,'episodes':episodes},default=str,ensure_ascii=False))
