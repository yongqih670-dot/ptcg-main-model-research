from pathlib import Path
import subprocess,json,time,re
BASE=Path(__file__).resolve().parent
NAME='yongqih670-dot/ptcg-main-model-research'
def api(args,allow404=False):
    for attempt in range(3):
        p=subprocess.run(['gh','api',*args],capture_output=True,text=True,encoding='utf-8',timeout=60)
        if p.returncode==0:return json.loads(p.stdout) if p.stdout.strip() else None
        if allow404 and 'HTTP 404' in p.stderr:return None
        if attempt==2:raise RuntimeError(p.stderr[:600])
        time.sleep(1)
assert json.loads((BASE/'FULL_DATA_UPLOAD_CANCELLED.json').read_text(encoding='utf-8'))['cancelled']
meta=api(['repos/'+NAME]);assert meta['id']==1437219105
plan=json.loads((BASE/'remote-assets-before-removal.local.json').read_text(encoding='utf-8'))
assert plan['repository_id']==1437219105
receipt={'repository_id':1437219105,'repository':NAME,'started_unix':time.time(),'deleted_assets':[],'original_local_and_server_files_deleted':0,'status':'removing'}
def save():
    (BASE/'remote-dataset-removal-receipt.local.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
for release in plan['releases']:
    assert release['id']==426803614 and release['tag_name']=='snapshot-20261028'
    for item in release['assets']:
        assert re.fullmatch(r'ptcg-data-(?:part-)?\d{3}\.tar',item['name'])
        actual=api(['repos/'+NAME+'/releases/assets/'+str(item['id'])],allow404=True)
        if actual:
            assert actual['id']==item['id'] and actual['name']==item['name']
            api(['--method','DELETE','repos/'+NAME+'/releases/assets/'+str(item['id'])],allow404=True)
        receipt['deleted_assets'].append(item);save()
        print(json.dumps({'removed':item['name'],'id':item['id']}),flush=True)
    remaining=api(['repos/'+NAME+'/releases/'+str(release['id'])+'/assets?per_page=100'])
    assert not remaining,[(a['id'],a['name']) for a in remaining]
receipt.update(status='all_dataset_assets_removed',remaining_assets=0,completed_unix=time.time(),removed_count=len(receipt['deleted_assets']))
save();print(json.dumps({'complete':True,'removed_count':receipt['removed_count'],'remaining_assets':0}),flush=True)
