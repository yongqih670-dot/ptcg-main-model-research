"""CPU reference flags must retain the existing forward error thresholds."""
import os
os.environ['MKL_CBWR']='COMPATIBLE'
from pathlib import Path
import json,sys
V2=Path(__file__).resolve().parents[1];ROOT=V2.parents[2]
sys.path[:0]=[str(ROOT),str(V2/'source'),str(V2.parent/'benchmarks')]
import torch,psutil
from common import real_fixture
from ptcg_lab.rl_core import evaluate_decisions
torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True);torch.backends.mkldnn.deterministic=True;torch.autograd.set_multithreading_enabled(False)
psutil.Process().cpu_affinity(psutil.Process().cpu_affinity()[-3:])
actor,features,decisions,ref=real_fixture();saved=torch.load(ROOT/ref['path'],map_location='cpu',weights_only=False)
with torch.no_grad():logp,value,entropy=evaluate_decisions(actor,decisions,features.b.STOP)
lp=float((logp-saved['fixture_logp'].cpu()).abs().max());val=float((value-saved['fixture_values'].cpu()).abs().max())
report=dict(passed=lp<=1e-4 and val<=2e-4,logp_max_abs=lp,value_max_abs=val,logp_atol=1e-4,value_atol=2e-4,
    CPU_reference_flags_only=True,production_training_backend_changed=False,fixture=ref,scientific_decision_credit=0)
(V2/'reports/CPU_REFERENCE_GATE.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))
if not report['passed']:raise SystemExit('Existing numerical gate failed')
