from pathlib import Path
import sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'scripts'))
D=R/'research/autonomy/activations/TR15-selfplay-100000-20261101/recovery-20261102'
with (D/'post-acceptance-controller.log').open('x',encoding='utf-8',buffering=1) as log:
 sys.stdout=log;sys.stderr=log
 import TR15_post_acceptance
 TR15_post_acceptance.main()
