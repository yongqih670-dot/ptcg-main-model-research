"""Explicit prospective repairs to isolated NT1 candidates, never old runs."""
from pathlib import Path
import json,re,shutil
R=Path(__file__).resolve().parents[1];D=R/'research/autonomy/activations/NT1-TR17B-tactical-20261109'
from sys import path
path.insert(0,str(R))
from ptcg_lab.io import sha256
auth=sha256(R/'research/autonomy/authorizations/NT1-tactical-TR17B-confirmed-20261109.json')
files=list((R/'ptcg_lab').glob('nt1_*.py'))+list((R/'scripts').glob('*NT1*.py'))+list((R/'scripts').glob('nt1_*.py'))
for p in files:
 if p.name in ('activate_NT1.py','build_NT1_routes.py','adapt_NT1_candidate.py'):continue
 text=p.read_text(encoding='utf-8-sig').replace('c419e2989d3fc6a58b77d5c245a7c373139280ec9435886c99440239b0393647',auth)
 text=text.replace('839120','939244').replace('939120','1039244').replace('4174','0').replace('9750','24150')
 text=text.replace('v107','v120').replace('TR16-v120','TR17-B-v120')
 # Parent complete update prefix and version, not arbitrary substrings.
 text=re.sub(r'\b107\b','120',text)
 p.write_text(text,encoding='utf-8')
p=R/'ptcg_lab/nt1_prepare.py';text=p.read_text(encoding='utf-8')
start=text.index("    league=config['league'];weights=");end=text.index('\n\n\ndef validate_local',start)
text=text[:start]+'''    league=config['league'];weights={'fixed_diverse':0.,'historical_learner':0.,'latest_frozen_learner':1.,'weakness_training_opponents':0.}
    if league['weights']!=weights or league['fixed_opponents'] or league.get('history_startup')!='latest_frozen_learner':raise ValueError('NT1 latest-only frozen-selfplay required')
    from .nt1_policy import validate_options
    options=validate_options(config.get('model_extensions'))
    if options['tactical_mode']!=('zero' if arm=='D0' else 'public'):raise ValueError('NT1 tactical mode differs')
'''+text[end:]
p.write_text(text,encoding='utf-8')
p=R/'ptcg_lab/nt1_selfplay.py';text=p.read_text(encoding='utf-8');start=text.index("  recurrent=bool(");end=text.index('\n def freeze',start)
text=text[:start]+'''  expected={'fixed_diverse':0.,'historical_learner':0.,'latest_frozen_learner':1.,'weakness_training_opponents':0.}
  if self.config['weights']!=expected or self.config.get('history_startup')!='latest_frozen_learner':raise ValueError('NT1 latest-only mixture required')
  if not self.learner.recurrent:raise ValueError('Both NT1 arms must preserve B GRU')
'''+text[end:]
text=text.replace("if assignment['fixed'] or assignment['bucket'] not in ('latest_frozen_learner','historical_learner'):","if assignment['fixed'] or assignment['bucket']!='latest_frozen_learner' or entry!=self.entries[-1]:")
p.write_text(text,encoding='utf-8')
p=R/'ptcg_lab/nt1_train.py';text=p.read_text(encoding='utf-8');start=text.index("                if sampling_probe['active'] and config['NT1_arm']=='D1':");end=text.index("                if engineering_step and config['NT1_arm']=='D1'",start)
text=text[:start]+text[end:];text=text.replace("if engineering_step and config['NT1_arm']=='D1' and",'if engineering_step and')
p.write_text(text,encoding='utf-8')
p=R/'ptcg_lab/nt1_gpu_checks.py';text=p.read_text(encoding='utf-8')
start=text.index("  if config['NT1_arm']=='D0':");end=text.index('  reference=backend.objects.put',start)
text=text[:start]+text[end:];p.write_text(text,encoding='utf-8')
p=R/'ptcg_lab/nt1_server.py';text=p.read_text(encoding='utf-8')
# Bound the transport closure by excluding entire unrelated historical stages.
text=text.replace("    return files\n\n\ndef validate_restore_repair",'''    if config.get('forward_phase')=='NT1':
        keep={'ptcg_lab/tr15_selfplay.py','ptcg_lab/tr15_framework.py','ptcg_lab/tr15_scope.py','ptcg_lab/tr16_framework.py','ptcg_lab/tr16_source.py','ptcg_lab/tr17_rl_core.py','ptcg_lab/tr17_policy_extensions.py','ptcg_lab/tr17_fp32_norm.py','ptcg_lab/tr17_reference_core.py'}
        for name in list(files):
            if name.startswith(('ptcg_lab/tr16_','ptcg_lab/tr17_','ptcg_lab/tr18_')) and name not in keep:files.pop(name)
    return files


def validate_restore_repair''')
p.write_text(text,encoding='utf-8')
p=R/'ptcg_lab/nt1_scope.py';text=p.read_text(encoding='utf-8')
text=text.replace(" phase=state.get('forward_phases',{}).get('NT1')",''' receipt=read_json(root/'research/autonomy/activations/NT1-TR17B-tactical-20261109/ACTIVATION_RECEIPT.json')
 claim=read_json(root/'research/autonomy/handoffs/NT1-controller-transfer-20261109/CLAIM.json')
 if not receipt['complete'] or claim['sole_controller_thread_id']!=state['controller_thread_id'] or state['controller_thread_id']!='00000000-0000-0000-0000-fcbc2c63864c':raise ValueError('NT1 sole controller claim differs')
 phase=state.get('forward_phases',{}).get('NT1')''')
p.write_text(text,encoding='utf-8')
p=R/'ptcg_lab/nt1_policy.py';text=p.read_text(encoding='utf-8').replace('self.options=options;self.observation_size=buffers.OBS_SIZE;self.stop=buffers.STOP','self.options=options;self.observation_size=buffers.OBS_SIZE;self.stop=buffers.STOP\n  self.b.OBS_SIZE=buffers.OBS_SIZE;self.b.STOP=buffers.STOP');p.write_text(text,encoding='utf-8')
# Keep the baseline volume snapshot required by the finite executor.
dest=D/'before-activation/research/autonomy/CURRENT_VOLUME.json'
if not dest.exists():shutil.copyfile(R/'research/autonomy/CURRENT_VOLUME.json',dest)
print('NT1 candidates adapted; acceptance remains pending')
