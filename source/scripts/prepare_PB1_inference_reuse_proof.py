"""Bind actual prior privacy/reset evidence to the unchanged B CPU inference path."""
from pathlib import Path
import ast
import copy
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow


def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
def tree(path):return ast.parse(path.read_text(encoding='utf-8-sig'))
def dump(value):return ast.dump(value,include_attributes=False)


def main():
    original=ROOT/'runs/20261104T132953Z_tr17-b-native-cut-005_985dd3'
    report_path=original/'remote-results/TR17-native-adapter-comparison.json'
    report=read_json(report_path)
    for name in ['complete','greedy_actions_equal','actual_zone_memory_dispatch','opaque_private_future_fields_ignored',
                 'player_memory_isolated','round_reset_and_close_verified']:
        if report.get(name) is not True:raise ValueError('Actual prior complete native privacy/reset proof is required')
    if report['whole_BO3_action_calls']<=0 or report['actual_rounds']!=[1,2,3] or report['maximum_hidden_error']!=0:
        raise ValueError('Actual original full BO3 hidden/reset evidence differs')
    bindings=[]
    for name in ['tr17_memory_agent.py','token_features.py','replay_data.py']:
        before=original/'source/ptcg_lab'/name;after=ROOT/'ptcg_lab'/name
        if before.read_bytes()!=after.read_bytes():raise ValueError('The actual privacy/reset path changed: '+name)
        bindings.append({'before':ref(before),'current':ref(after),'byte_exact':True})
    for name in ['tr17_rl_core.py','agents.py']:
        before=original/'source/ptcg_lab'/name;after=ROOT/'ptcg_lab'/name
        if dump(tree(before))!=dump(tree(after)):raise ValueError('Original CPU action/model/lifecycle code changed: '+name)
        bindings.append({'before':ref(before),'current':ref(after),'complete_module_AST_exact':True})
    before=tree(original/'source/ptcg_lab/public_agent.py');after=tree(ROOT/'ptcg_lab/public_agent.py')
    function=next(n for n in after.body if isinstance(n,ast.FunctionDef) and n.name=='create_agent')
    first=function.body[0]
    expected="if isinstance(spec,dict) and spec.get('kind')=='nt1_tactical_rl':\n from .nt1_memory_agent import ZoneMemoryAgent\n return ZoneMemoryAgent(spec,seat,seed)"
    if dump(first)!=dump(ast.parse(expected).body[0]):raise ValueError('Unexpected non-B dispatch delta')
    function.body.pop(0)
    if dump(before)!=dump(after):raise ValueError('The B/public adapter dispatch has another change')
    forward=ROOT/'research/autonomy/activations/TR17-full-scheme-AB-20261104/science-b002-recovery-20261105/TR17_FORWARD_REFERENCE_CORE_REPAIR_ACCEPTED.json'
    accepted=read_json(forward)
    if (not accepted['complete'] or not accepted['inference_adapter_privacy_reset_verified']
            or accepted['framework_v3_manifest_sha256']!='49b6916e84481e9283693598b4028ffd015a3be2a2c509cdd9ff0de16d53bc69'):
        raise ValueError('The actually accepted canonical inherited B forward repair differs')
    manifest=read_json(ROOT/accepted['runtime_manifest']['path'])
    if sha256(ROOT/accepted['runtime_manifest']['path'])!=accepted['runtime_manifest']['sha256']:
        raise ValueError('Original accepted runtime binding changed')
    sources=manifest['runtime_sources']
    for name in ['tr17_policy_extensions.py','tr17_reference_core.py','tr17_fp32_norm.py']:
        current=ROOT/'ptcg_lab'/name
        if sha256(current)!=sources['ptcg_lab/'+name]:raise ValueError('Accepted canonical/CPU path changed: '+name)
    path=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/INFERENCE_PRIVACY_RESET_FORWARD_REUSE.json'
    if path.exists():raise FileExistsError('Immutable reuse proof')
    atomic_json(path,{'at':utcnow(),'complete':True,'original_actual_full_BO3_probe':ref(report_path),
        'actual_original_probe':report,'current_unchanged_CPU_adapter_bindings':bindings,
        'public_dispatch_only_adds_unselected_NT1_kind':True,'B_kind_zone_memory_rl_dispatch_unchanged':True,
        'accepted_canonical_GPU_forward_repair_and_original_CPU_path':ref(forward),
        'accepted_runtime':accepted['runtime_manifest'],
        'current_numeric_modules_byte_exact_to_actual_accepted_canonical_runtime':True,
        'fresh_PB1_native_adapter_comparison_claimed':False,
        'reused_actual_privacy_reset_evidence_not_a_new_optimizer_or_GPU_case':True,
        'PB1_new_concrete_deck_competence_requires_separate_actual_native_evidence':True,
        'PB1_C_and_D_real_GPU_parity_optimizer_cold_archive_gates_still_required':True,
        'new_scientific_or_engineering_credit':0})
    print({'proof':ref(path),'actual_original_action_calls':report['whole_BO3_action_calls'],
           'fresh_PB1_GPU_adapter_probe_claimed':False})


if __name__=='__main__':main()
