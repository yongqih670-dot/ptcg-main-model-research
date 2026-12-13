"""Separate teacher compact-origin fixture from the closed legacy format."""
from pathlib import Path
import sys,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
z=zipfile.ZipFile(ROOT/'output/tr15_laptop_handoff_20261104/teacher_94147fb_source.zip')
target=ROOT/'ptcg_lab/tr17_fresh_compact.py';assert not target.exists()
raw=z.read('ptcg_lab/fresh_compact.py');basis=ROOT/'research/autonomy/activations/TR17-full-scheme-AB-20261104/teacher-source/ptcg_lab/fresh_compact.py'
assert not basis.exists();basis.write_bytes(raw)
text=raw.decode('utf-8').replace('.rl_core','.tr17_rl_core').replace('.policy_extensions','.tr17_policy_extensions')
compile(text,str(target),'exec');target.write_text(text,encoding='utf-8')
test=ROOT/'tests/test_tr17_policy_review.py';text=test.read_text(encoding='utf-8')
assert 'ptcg_lab.fresh_compact' in text
text=text.replace('ptcg_lab.fresh_compact','ptcg_lab.tr17_fresh_compact')
test.write_text(text,encoding='utf-8')
print('TR17 compact-origin fixture bound; closed legacy module untouched')
