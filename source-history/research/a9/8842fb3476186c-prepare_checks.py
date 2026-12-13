"""Version-specific harness paths and cumulative accounting; no fixture work."""
from pathlib import Path
import json,difflib
ROOT=Path(__file__).resolve().parent;V1=ROOT.parents[1]
def replace(name,old,new):
 p=ROOT/name;s=p.read_text('utf-8');assert old in s,(name,old[:60]);p.write_text(s.replace(old,new),encoding='utf-8')
def main():
 # Preserve the explored event-cache edit, then exclude its zero-hit design.
 p=ROOT/'candidate/ptcg_lab/training_control.py';b=ROOT/'baseline/ptcg_lab/training_control.py'
 folder=ROOT/'evaluated_not_adopted';folder.mkdir(exist_ok=True)
 (folder/'control_event_index.patch').write_text(''.join(difflib.unified_diff(b.read_text().splitlines(True),p.read_text().splitlines(True),fromfile='baseline',tofile='evaluated-candidate')))
 p.write_bytes(b.read_bytes())
 replace('candidate/ptcg_lab/tr17_candidate_switches.py',",'control_event_index'",'')
 p=ROOT/'candidate/ptcg_lab/tr17_candidate_switches.py';s=p.read_text();s=s[:s.index('def install_control')];p.write_text(s)
 replace('candidate/ptcg_lab/tr17_train.py','import install_model,install_control','import install_model')
 replace('candidate/ptcg_lab/tr17_train.py','candidate_flags=install_model(model,config);install_control(control,candidate_flags)','candidate_flags=install_model(model,config)')
 replace('tests/worker.py',"root.parents[2]/'.venv/Lib/site-packages'","root.parents[4]/'.venv/Lib/site-packages'")
 replace('tests/worker.py',"pattern='test_candidate.py'","pattern='test_*.py'")
 replace('benchmarks/local_checks.py','PROJECT=ROOT.parents[2]','PROJECT=ROOT.parents[4]\nV1=ROOT.parents[1]')
 replace('benchmarks/local_checks.py',"START='2026-11-06T02:34:36+00:00'","START='2026-11-06T09:04:00+00:00'")
 replace('benchmarks/local_checks.py',"ROOT/'TASK_SPEC.json'","V1/'TASK_SPEC.json'")
 replace('benchmarks/local_checks.py','for p in ROOT.rglob(\'*\') if p.is_file()','for p in V1.rglob(\'*\') if p.is_file()')
 replace('benchmarks/local_checks.py','available=(ordinary-protected_phase)*3600-preparation','available=(ordinary-protected_phase)*3600-1440-preparation')
 replace('benchmarks/local_checks.py',"receipts=list((ROOT/'reports').glob('local-*/receipt.json'))","receipts=list(V1.rglob('local-*/receipt.json'))")
 replace('benchmarks/local_checks.py',"'preparation_seconds_conservatively_reserved':preparation","'preparation_seconds_conservatively_reserved':preparation,'preserved_v1_CPU_seconds':1440")
 replace('benchmarks/local_checks.py',"for folder in ('candidate','baseline','tests','benchmarks')","for folder in ('candidate','baseline','tests','benchmarks','interfaces')")
 p=ROOT/'benchmarks/acceptance_runner.py';s=p.read_text().replace('PROJECT=ROOT.parents[2]','PROJECT=ROOT.parents[4]')
 (ROOT/'benchmarks/legacy_gate.py').write_text(s)
 p.write_text("\"\"\"Offline-first revision adapter entry.\"\"\"\nimport sys\nfrom pathlib import Path\nsys.path.insert(0,str(Path(__file__).resolve().parents[1]/'interfaces'))\nfrom controlled_adapter import main\nif __name__=='__main__':main()\n")
 replace('tests/test_candidate.py',"ROOT/'benchmarks/acceptance_runner.py'","ROOT/'benchmarks/legacy_gate.py'")
 replace('tests/test_candidate.py',"'research/framework_optimization/tr17_candidate_20261106/future_acceptance/'+run","str((ROOT/'future_acceptance'/run).relative_to(ROOT.parents[4])).replace('\\\\','/')")
 print('Cumulative limits and v2 source scope prepared; no dynamic tests executed')
if __name__=='__main__':main()
