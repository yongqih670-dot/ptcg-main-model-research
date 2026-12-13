"""Immutable-parent continuation; no science/runtime/global-ledger mutation."""
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent;V1=ROOT.parents[1];PREV=ROOT.parent/'v2_20261106T090400Z'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 assert not (ROOT/'PARENT.json').exists()
 delivery=json.loads((PREV/'DELIVERY.json').read_text('utf-8'))
 assert sha(PREV/'DELIVERY.json')=='60cf947e7e010d7abd026d469e19b59e9f7e2b22e823f7b4a2d615518caab2b7'
 for row in delivery['files']:assert sha(PREV/row['path'])==row['sha256'],row['path']
 for folder in ('candidate','baseline','tests','benchmarks','interfaces'):
  for source in (PREV/folder).rglob('*.py'):
   target=ROOT/source.relative_to(PREV);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
 (ROOT/'instrumentation.py').write_bytes((PREV/'instrumentation.py').read_bytes())
 (ROOT/'PARENT.json').write_text(json.dumps({'path':str(PREV),'sha256':sha(PREV/'DELIVERY.json'),'previous_CPU_seconds':2741,
  'prior_test_job_seconds':24.157000000064727,'new_authority':'2026-11-06 user: recheck RAM, finish21 dynamic checks/repairs, update conclusion; real environment acceptance authorized after current gates.',
  'old_results_and_fees_immutable':True},indent=2),encoding='utf-8')
 print('Copied isolated v2 source; original delivery verified')
if __name__=='__main__':main()
