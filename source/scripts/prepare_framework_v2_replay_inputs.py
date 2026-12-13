"""Pin the existing48-BO3 replay and probe presence without copying data."""
from pathlib import Path
import hashlib,json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
V2=ROOT/'research/framework_optimization/v2';OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
fixture=read_json(V2/'reports/FIXTURE.json');refs=[]
def add(key,path,digest,size,local=None,archive=None):
    value=dict(key=key,server_source_path=path,sha256=digest,bytes=size)
    if local:value['local_source_path']=local
    if archive:value['local_archive']=archive
    refs.append(value);return key
p=fixture['parent'];parent_run=p['archive_relative'].split('/')[0]
add('parent',f"jobs/{parent_run}/{p['ack_value']['object']}",p['object_sha256'],p['raw_bytes'],archive=p)
rows=[]
for row in fixture['trajectories']:
    sid=row['series_id'];origin=row['archive_relative'].split('/')[0];summary=row['summary_archive'];summary_origin=summary['archive_relative'].split('/')[0]
    add(f'tape-{sid}',f"jobs/{origin}/{row['summary']['trajectory_path']}",row['object_sha256'],row['raw_bytes'],archive={k:row[k] for k in ['archive_root','archive_relative','object_sha256','raw_bytes','ack'] if k in row})
    add(f'summary-{sid}',f'jobs/{summary_origin}/series/{sid:06d}.json',summary['object_sha256'],summary['raw_bytes'],archive=summary)
    rows.append(dict(series_id=sid,raw_bytes=row['raw_bytes'],object_sha256=row['object_sha256'],
        summary={'trajectory_path':row['summary']['trajectory_path']},tape_key=f'tape-{sid}',summary_key=f'summary-{sid}',
        summary_archive={k:summary[k] for k in ['object_sha256','raw_bytes']}))
numeric=read_json(ROOT/'runs/20261028T093904Z_tr12-full-state-tail_e16975/verified-recovery-report.json')['numerical_reference']
add('audit',f'jobs/20261028T110225Z_tr12-full-tail-GPU-acceptance_f85b47/current-endpoint-numeric-reference.pt',numeric['sha256'],numeric['bytes'],local=numeric['path'])
refinement=read_json(V2/'reports/FIXTURE_REFINEMENT.json')
add('league','jobs/20261028T110225Z_tr12-full-tail-GPU-acceptance_f85b47/league.json',refinement['league_sha256'],(ROOT/refinement['league_path']).stat().st_size,local=refinement['league_path'])
old=read_json(ROOT/'runs/20261028T120947Z_tr12-volume-segment-002-timed_f86562/remote-training-manifest.json')
bundle=[r for r in old['file_map'] if r['path'].startswith('agents/frozen/ppo-zero-anchor/')]
for i,r in enumerate(bundle):add('bundle-'+str(i),'jobs/20261028T120947Z_tr12-volume-segment-002-timed_f86562/control/'+r['path'],r['sha256'],r['bytes'],local=r['path'])
params=[{k:v for k,v in r.items() if k in ['key','server_source_path','sha256','bytes']} for r in refs]
code='REFS='+repr(params)+r'''
import pathlib,os,json,time
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');uid=os.getuid()
if root.is_symlink() or root.resolve()!=root or root.stat().st_uid!=uid:raise ValueError('Original private root differs')
if json.loads((root/'.ptcg-owner.json').read_text())!={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':uid,'root':str(root)}:raise ValueError('Root marker differs')
out=[]
for r in REFS:
 p=root/r['server_source_path']
 if '..' in p.parts or root not in p.parents:raise ValueError('Reference escaped own root')
 current=root
 for part in p.relative_to(root).parts:
  current=current/part
  if current.is_symlink():raise ValueError('Reference traverses a symlink')
 item={'key':r['key'],'exists':p.is_file(),'expected_sha256':r['sha256'],'expected_bytes':r['bytes']}
 if item['exists']:
  s=p.stat()
  if s.st_uid!=uid:raise ValueError('Foreign reference')
  item.update(bytes=s.st_size,size_matches=s.st_size==r['bytes'],identity=[s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_uid])
 out.append(item)
print(json.dumps({'at_unix':time.time(),'read_only':True,'server_mutations':0,'references':out}))
'''
c=read_json(OUT/'checkpoint-config.json');start=time.monotonic()
r=subprocess.run(ssh_command(c),input=code,capture_output=True,text=True,encoding='utf-8',timeout=35)
if r.returncode:raise RuntimeError(r.stderr[-1200:])
actual=json.loads(r.stdout);actual['controller_wall_seconds']=time.monotonic()-start
atomic_json(OUT/'performance-input-presence.json',actual)
presence={r['key']:r for r in actual['references']}
for row in refs:
    item=presence[row['key']]
    if item['exists'] and not item['size_matches']:raise ValueError('Existing source size mismatch: '+row['key'])
    row['available_original_server_object']=item['exists']
manifest=dict(schema=1,scope='fixed48complete_BO3_8203engineering_replay_not_new_science',
    source_fixture={'path':'research/framework_optimization/v2/reports/FIXTURE.json','sha256':sha256(V2/'reports/FIXTURE.json')},
    BO3=48,rollout_decisions=8203,ppo=fixture['ppo'],references=refs,trajectories=rows,
    parent_key='parent',audit_key='audit',league_key='league',
    original_bundle_server_path='jobs/20261028T120947Z_tr12-volume-segment-002-timed_f86562/control/agents/frozen/ppo-zero-anchor',
    parent_actor_source_sha256=fixture['actor_source_sha256'],scientific_decision_credit=0,
    input_preparation_and_archive_costs_to_be_reported=True,
    GPU_AMP_native_environment_stepping=False)
atomic_json(OUT/'performance-inputs.prepared.json',manifest)
missing=[r for r in refs if not r['available_original_server_object']]
print(json.dumps({'fixed_complete_BO3':48,'fixed_replay_decisions':8203,'input_objects':len(refs),
    'existing_server_originals':len(refs)-len(missing),'missing_input_keys':[r['key'] for r in missing],
    'missing_bytes':sum(r['bytes'] for r in missing),'new_scientific_decisions':0,'copies_or_uploads_performed':0}))
