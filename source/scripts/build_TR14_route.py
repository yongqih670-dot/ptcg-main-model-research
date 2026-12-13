"""Prospective phase metadata adapters; the accepted PPO/collector code is reused."""
from pathlib import Path
import ast,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
D=ROOT/'research/autonomy/activations/TR14-volume-100000-20261031';auth=read_json(D/'authority-reference.json')
modules=['scope','prepare','source','acceptance_reuse','archive_audit','analysis']
before=D/'before-sources'
for mod in modules:
 old=ROOT/'ptcg_lab'/('tr13_'+mod+'.py');new=ROOT/'ptcg_lab'/('tr14_'+mod+'.py')
 assert not new.exists();text=old.read_text(encoding='utf-8-sig')
 text=text.replace('TR13','TR14').replace('tr13_','tr14_').replace('106935','206957').replace('206935','306957')
 if mod=='scope':
  a=text.index('AUTH={');b=text.index('\nBASE=',a);text=text[:a]+'AUTH='+repr(auth)+text[b:]
 if mod=='acceptance_reuse':
  a=text.index('AUTH={');b=text.index('\nCORE=',a);text=text[:a]+'AUTH='+repr(auth)+text[b:]
 if mod=='prepare':
  text=text.replace("('TR12','TR14')","('TR12','TR13','TR14')")
 if mod=='source':text=text.replace('continuous_parent_PPO_updates=15','continuous_parent_PPO_updates=28')
 if mod=='archive_audit':
  text=text.replace("value['updates'][:15]","value['updates'][:28]").replace("last['updates'][15:]","last['updates'][28:]").replace("last['updates'][:15]","last['updates'][:28]").replace('Historical15','Historical28').replace('inherited<=6807','inherited<=0')
 new.write_text(text,encoding='utf-8')
old=ROOT/'ptcg_lab/tr13_train.py';new=ROOT/'ptcg_lab/tr14_train.py';assert not new.exists()
text=old.read_text(encoding='utf-8-sig').replace('TR13','TR14').replace('106935','206957').replace('206935','306957').replace('inherited_pending=6807','inherited_pending=0').replace("saved.get('inherited_pending_remaining',6807)","saved.get('inherited_pending_remaining',0)")
new.write_text(text,encoding='utf-8')
def calls(p):
 t=ast.parse(p.read_text(encoding='utf-8-sig'));names={'ppo_step','gae','collect_series','optimizer_for','load_full_actor'}
 return [ast.dump(n,include_attributes=False) for n in ast.walk(t) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in names]
assert calls(old)==calls(new)
atomic_json(D/'scientific-adapter-difference.json',{'at':utcnow(),'authority':auth,'PPO_GAE_collector_optimizer_actor_call_AST_unchanged':True,
 'change':'Phase identity TR14, parent206957/28updates/pending0 and target306957; metadata guards and accounting only. Original TR13 modules and historical snapshots retained.',
 'old_driver_SHA256':sha256(old),'new_driver_SHA256':sha256(new),'new_modules':{p.relative_to(ROOT).as_posix():sha256(p) for p in (ROOT/'ptcg_lab').glob('tr14_*.py')}})
print('TR14 phase adapters generated; scientific calls unchanged')
