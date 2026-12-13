from pathlib import Path
import sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'scripts'))
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/clock-recovery-20261103'
with (D/'finite-controller-reconnect1.log').open('x',encoding='utf-8',buffering=1) as log:
 sys.stdout=log;sys.stderr=log
 import TR16_clock_recovery_executor
 TR16_clock_recovery_executor.main()
