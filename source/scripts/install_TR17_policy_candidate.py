"""Copy only opt-in teacher policy additions; leave accepted old modules intact."""
from pathlib import Path
import hashlib,json,sys,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,sha256,utcnow
DEST=ROOT/'research/autonomy/activations/TR17-full-scheme-AB-20261104';zip_path=ROOT/'output/tr15_laptop_handoff_20261104/teacher_94147fb_source.zip'
assert sha256(zip_path)=='1eef384432da2972fe43344aaa2dc0dfe96900892e786ab460c2da9e2206c4c6'
z=zipfile.ZipFile(zip_path);records={}
mapping={'ptcg_lab/policy_extensions.py':'ptcg_lab/tr17_policy_extensions.py',
 'ptcg_lab/rl_core.py':'ptcg_lab/tr17_rl_core.py','ptcg_lab/rl_sampling.py':'ptcg_lab/tr17_sampling.py',
 'ptcg_lab/rl_league.py':'ptcg_lab/tr17_league.py','ptcg_lab/zone_memory_agent.py':'ptcg_lab/tr17_memory_agent.py',
 'tests/test_policy_extensions.py':'tests/test_tr17_policy.py'}
for source,target in mapping.items():
 original=z.read(source);backup=DEST/'teacher-source'/source;backup.parent.mkdir(parents=True,exist_ok=True)
 assert not backup.exists();backup.write_bytes(original)
 text=original.decode('utf-8')
 for old,new in [('policy_extensions','tr17_policy_extensions'),('rl_core','tr17_rl_core'),('rl_sampling','tr17_sampling'),('rl_league','tr17_league')]:
  text=text.replace('.'+old,'.'+new)
 compile(text,target,'exec');path=ROOT/target;assert not path.exists();path.write_text(text,encoding='utf-8')
 records[target]={'teacher_source':source,'teacher_original_sha256':hashlib.sha256(original).hexdigest(),'installed_sha256':sha256(path),
  'change':'Module-relative opt-in import namespaces only'}
# Keep the current official-engine maintenance-window protocol byte-for-byte;
# only choose_decision resolves the new opt-in policy implementation.
source=ROOT/'ptcg_lab/rl_collector.py';target=ROOT/'ptcg_lab/tr17_collector.py';assert not target.exists()
text=source.read_text(encoding='utf-8').replace('from .rl_core import choose_decision','from .tr17_rl_core import choose_decision')
target.write_text(text,encoding='utf-8');records[target.relative_to(ROOT).as_posix()]={'basis_current_sha256':sha256(source),
 'installed_sha256':sha256(target),'maintenance_window_protocol_preserved':True}
atomic_json(DEST/'POLICY_CANDIDATE_INSTALLED.json',{'at':utcnow(),'teacher_commit':'94147fb4b1f2779fdba2fb31220d14d01f023c86',
 'teacher_zip_sha256':sha256(zip_path),'installed':records,'old_runtime_modules_not_overwritten':True,
 'candidate_not_admitted_for_science':True})
print(json.dumps({'candidate_modules_installed':len(records),'science_admitted':False}))
