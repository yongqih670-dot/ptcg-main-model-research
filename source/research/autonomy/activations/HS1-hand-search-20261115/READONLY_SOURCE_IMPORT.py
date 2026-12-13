import pathlib,os,json,subprocess,hashlib,base64,sys,shutil,signal
signal.alarm(90)
root=pathlib.Path('/srv/storage4/project_user/ptcg-hybrid-v3');assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(root)}
old=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');assert old.resolve()==old and old.stat().st_uid==1005
repo=old/'code';assert repo.resolve()==repo and repo.stat().st_uid==1005
run=lambda args:subprocess.run(['git','--no-optional-locks','-C',str(repo),*args],capture_output=True,check=True,timeout=15).stdout
head=run(['rev-parse','HEAD']).decode().strip();branch=run(['branch','--show-current']).decode().strip();status=run(['status','--porcelain=v1']).decode()
assert head=='128c890111b6214b233296ece8a9f7336396a71b' and branch=='experiment/opponent-hand-search'
files=[]
for name in ['ptcg_lab/learned_hand.py', 'ptcg_lab/train_hand_outcome.py', 'ptcg_lab/hand_belief.py', 'ptcg_lab/opponent_hand_search.py', 'ptcg_lab/public_agent.py', 'tests/test_opponent_hand_search.py', 'docs/OPPONENT_HAND_SEARCH.md']:
 raw=run(['show','128c890111b6214b233296ece8a9f7336396a71b'+':'+name]);blob=run(['rev-parse','128c890111b6214b233296ece8a9f7336396a71b'+':'+name]).decode().strip()
 files.append({'path':name,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'git_blob':blob,'base64':base64.b64encode(raw).decode()})
unit=subprocess.run(['systemctl','--user','list-units','ptcg-hybrid*','--state=running','--no-legend','--no-pager'],capture_output=True,text=True,check=True,timeout=10).stdout
sys.path.insert(0,str(root/'jobs/20261114T130617Z_pb2-baseline_repair_fd8400/control'))
from ptcg_lab.server_workspace import owned_root,observed_bytes
from ptcg_lab.storage_profile import load
profile=load(root);used,retained,cached=observed_bytes(root,profile)
repos=[]
for candidate in [root/'code',*(root/'code-worktrees').iterdir()] if (root/'code-worktrees').exists() else [root/'code']:
 if not (candidate/'.git').exists():continue
 x=subprocess.run(['git','--no-optional-locks','-C',str(candidate),'rev-parse','HEAD'],capture_output=True,text=True,timeout=10)
 repos.append({'path':str(candidate),'HEAD':x.stdout.strip(),'exit_code':x.returncode})
print(json.dumps({'source_repository':str(repo),'head':head,'branch':branch,'worktree_status':status,'commit_summary':run(['show','--format=fuller','--stat','--oneline','128c890111b6214b233296ece8a9f7336396a71b']).decode(),'public_agent_patch':run(['show','128c890111b6214b233296ece8a9f7336396a71b','--','ptcg_lab/public_agent.py']).decode(),'files':files,'active_repositories':repos,'running_owned_units':unit,'storage_profile':profile,'workspace_bytes_with_headroom':used,'retained_bytes':retained,'free_bytes':shutil.disk_usage(root).free}))
