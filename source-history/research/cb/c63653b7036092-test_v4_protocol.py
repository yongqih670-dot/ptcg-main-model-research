import importlib.util,sys,unittest
from pathlib import Path
root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('actual_performance_gates',root/'performance.py');gates=importlib.util.module_from_spec(spec);spec.loader.exec_module(gates)
class FullReleaseGates(unittest.TestCase):
 def test_release_requires_exact_eight_cases_and_every_resource_gate(self):
  rows=[{'arm':a,'variant':v,'end_to_end_seconds':85 if a=='B' and v=='candidate' else 100,'RSS_bytes':1024**3,'cold_seconds':20,'retained_bytes':1024**3} for a in ('A','B') for v in ('baseline','candidate') for _ in (0,1)]
  self.assertTrue(gates.gate_metrics(rows)['passed'])
  with self.assertRaises(ValueError):gates.gate_metrics(rows[:-1])
  for key,value in [('end_to_end_seconds',85.01),('RSS_bytes',2*1024**3),('cold_seconds',28),('retained_bytes',2*1024**3)]:
   changed=[dict(r) for r in rows]
   for r in changed:
    if r['arm']=='B' and r['variant']=='candidate':r[key]=value
   self.assertFalse(gates.gate_metrics(changed)['passed'])
 def test_wrapper_success_without_real_full_evidence_is_rejected(self):
  for report in ({},{'returncode':0,'terminal':{'MainPID':'0'},'summary':{}},{'returncode':0,'terminal':{'MainPID':'1'},'summary':{'status':'PASS'}}):
   with self.assertRaises(ValueError):gates.validate_complete(report,'A','candidate')
