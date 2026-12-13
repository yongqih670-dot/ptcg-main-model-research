"""Bind teacher fixtures to isolated TR17 namespaces, not legacy train/PPO."""
from pathlib import Path
import hashlib,sys,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
DEST=ROOT/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
z=zipfile.ZipFile(ROOT/'output/tr15_laptop_handoff_20261104/teacher_94147fb_source.zip')
def namespace(text):
 for old,new in [('policy_extensions','tr17_policy_extensions'),('rl_core','tr17_rl_core'),('rl_sampling','tr17_sampling'),('rl_league','tr17_league'),('rl_collector','tr17_collector')]:
  text=text.replace('.'+old,'.'+new)
 return text
for source,target in [('ptcg_lab/train_ppo.py','ptcg_lab/tr17_reference_loop.py'),
 ('scripts/package_rl_agent.py','scripts/package_tr17_agent.py'),('tests/test_policy_extension_review.py','tests/test_tr17_policy_review.py')]:
 raw=z.read(source);backup=DEST/'teacher-source'/source;backup.parent.mkdir(parents=True,exist_ok=True)
 assert not backup.exists();backup.write_bytes(raw);text=namespace(raw.decode())
 if target.endswith('tr17_reference_loop.py'):
  needle='def run(config,output,bootstrap_only=False):\n';assert needle in text
  text=text.replace(needle,needle+"    if config.get('tr17_synthetic_reference_fixture') is not True or config.get('parent_model_sha256')!='synthetic':\n        raise ValueError('Test-only teacher reference loop; never a scientific runner')\n",1)
 if target.endswith('package_tr17_agent.py'):
  text=text.replace("'policy_extensions.py','zone_memory_agent.py'", "'tr17_policy_extensions.py','tr17_memory_agent.py','tr17_rl_core.py'")
  text=text.replace("_POLICY=create_agent(_SPEC,None,0,0)","if _SPEC['kind']=='zone_memory_rl':\n    from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent\n    _POLICY=ZoneMemoryAgent(_SPEC,0,0)\nelse:\n    _POLICY=create_agent(_SPEC,None,0,0)")
 if target.endswith('test_tr17_policy_review.py'):
  text=text.replace('tests.test_policy_extensions','tests.test_tr17_policy')
 compile(text,target,'exec');path=ROOT/target;assert not path.exists();path.write_text(text,encoding='utf-8')
path=ROOT/'tests/test_tr17_policy.py';text=path.read_text(encoding='utf-8')
text=text.replace('from ptcg_lab import train_ppo','from ptcg_lab import tr17_reference_loop as train_ppo')
text=text.replace("'target_decisions':4,'model_extensions'", "'tr17_synthetic_reference_fixture':True,'target_decisions':4,'model_extensions'")
text=text.replace("root/'scripts/package_rl_agent.py'","root/'scripts/package_tr17_agent.py'")
text=text.replace('tests.test_policy_extension_review','tests.test_tr17_policy_review')
compile(text,str(path),'exec');path.write_text(text,encoding='utf-8')
atomic_json(DEST/'INITIAL_SYNTHETIC_POLICY_UNIT_RESULT.json',{'at':utcnow(),'passed':14,'errors':2,'science_credit':0,
 'failures':['Teacher legacy train_ppo fixture invoked unmodified legacy CPU replica','Teacher package fixture invoked unmodified legacy transformer-only exporter'],
 'resolution':'Separate TR17 teacher reference fixture restricted to synthetic input, new explicit ZoneMemoryAgent validation exporter; no change to legacy training or export paths',
 'rerun_pending':True,'not_GPU_or_native_acceptance':True})
print('TR17 isolated fixture and package bindings installed; legacy runtime unchanged')
