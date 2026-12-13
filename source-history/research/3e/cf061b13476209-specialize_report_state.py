import ast,pathlib
R=pathlib.Path(__file__).resolve().parents[1];old=R.parent/'v13_20261108_full_B_lifecycle/final_state_check.py'
text=old.read_text().replace("for arm in ('A','B'):","for arm in ('B',):");(R/'final_state_check.py').write_text(text,encoding='utf-8')
p=R/'remote_job.py';text=p.read_text()
if not text.startswith('import math\n'):p.write_text('import math\n'+text,encoding='utf-8')
for p in R.glob('*.py'):ast.parse(p.read_bytes())
print('B4_report_uses_original_B_state_math_no_science_change')
