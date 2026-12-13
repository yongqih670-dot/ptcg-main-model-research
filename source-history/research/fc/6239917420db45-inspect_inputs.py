"""Bound read-only source discovery; no model loading or original writes."""
import datetime,json,subprocess,time,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parent
REMOTE=r'''
import hashlib,json,os,pathlib,resource,signal,time
resource.setrlimit(resource.RLIMIT_CPU,(30,30));signal.alarm(60)
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert root.resolve()==root and root.stat().st_uid==os.getuid()
assert json.loads((root/'.ptcg-owner.json').read_text())['project_id']=='00000000-0000-0000-0000-4000ec5b6d9f'
rows=[]
for arm,name in [('A','20261104T152137Z_tr17-a-science-001_22916d'),('B','20261105T085825Z_tr17-b-science-002_c35819')]:
 p=root/'jobs'/name
 row={'arm':arm,'run_id':name,'exists':p.is_dir(),'files':{}}
 for rel in ['recovery-v2.json','payload-config.json','ticket.json','league.json','archive-prefix.json']:
  q=p/rel
  if q.exists():
   data=q.read_bytes();assert len(data)<4*2**20
   d=json.loads(data);row['files'][rel]={'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'value':d if rel!='ticket.json' else {k:d.get(k) for k in ['run_id','lease_epoch','unit','new_diagnostic_identity','TR17_arm','job_directory']}}
 row['control_present']=(p/'control/ptcg_lab').is_dir()
 row['manifest_candidates']=[str(q.relative_to(p)) for q in (p/'control').glob('**/manifest.json') if q.stat().st_size<1024*1024][:10]
 rows.append(row)
print(json.dumps({'rows':rows,'read_only':True,'science_credit':0}))
'''
def main():
 out=ROOT/'reports'/('input-inspection-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]);out.mkdir()
 command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1','/usr/bin/python3','-B','-']
 start=time.monotonic();r=subprocess.run(command,input=REMOTE,text=True,capture_output=True,timeout=75)
 (out/'result.json').write_text(r.stdout,encoding='utf-8');(out/'stderr.txt').write_text(r.stderr,encoding='utf-8')
 (out/'receipt.json').write_text(json.dumps({'CPU_seconds':time.monotonic()-start,'returncode':r.returncode,'science_credit':0}),encoding='utf-8')
 if r.returncode:raise RuntimeError(r.stderr[-3000:])
 d=json.loads(r.stdout)
 print(json.dumps({'output':str(out),'rows':[{'arm':x['arm'],'exists':x['exists'],'control':x['control_present'],'manifest':x['manifest_candidates'],'index_sha':x['files'].get('recovery-v2.json',{}).get('sha256'),'cursor':x['files'].get('recovery-v2.json',{}).get('value',{}).get('points',[{}])[-1].get('cursor')} for x in d['rows']]}))
if __name__=='__main__':main()
