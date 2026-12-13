"""Bind the frozen main panels and first full-dataset BC to actual model bytes."""
from pathlib import Path
import argparse,copy,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.prepare_PB1_auxiliary_stage import freeze_spec,ref

def register(path,c):
    if path.exists():raise FileExistsError('Immutable main stage configuration')
    atomic_json(path,c);rp=ROOT/'research/autonomy/PB1-approved-configurations.json';registry=read_json(rp)
    digest=hashlib.sha256(json.dumps(c,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    registry['configs'][digest]={**ref(path),'role':c['PB1_role'],'frozen_main_stage':True}
    atomic_json(rp,registry)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--case',choices=['main_BC_before','main_BC_pilot','main_BC_final','BC_initial'],required=True);a=parser.parse_args()
    sp=ROOT/'research/autonomy/state.json';state=read_json(sp);ph=state['forward_phases']['PB1']
    if state.get('active_job') or state.get('active_run_id'):raise ValueError('One heavy task, idle controller only')
    protocol_ref=ph['main_science_protocol'];protocol=read_json(ROOT/protocol_ref['path'])
    if sha256(ROOT/protocol_ref['path'])!=protocol_ref['sha256'] or not ph['supervised_training_admitted']:
        raise ValueError('The frozen measured protocol and actual current C transport proof are required')
    if a.case=='BC_initial':
        if ph['arms']['BC'].get('positive_optimizer_state_exists'):raise ValueError('Positive main BC can only continue latest state')
        before=[r for r in ph['evaluation_run_ids'] if read_json(ROOT/'runs'/r/'config.json').get('PB1_evaluation_case')=='main_BC_before']
        if len(before)!=1 or not read_json(ROOT/'runs'/before[0]/'metrics.json')['complete']:raise ValueError('Complete the frozen before panel before the original main pass')
        c=read_json(ROOT/'configs/pb1-opponent-bc-science-001.json')
        template=ph['main_BC_initial_training_template']
        c.update(PB1_role='BC',PB1_learning_role='BC',PB1_arm='BC',framework_v3_manifest=ph['current_runtime_candidate'],
            PB1_science_protocol=protocol_ref,PB1_acceptance_bundle=ph['supervised_difference_acceptance'],
            PB1_fork_input=ph['arms']['BC']['initial_CPU_origin'],training_config_template=template['path'],training_config_template_sha256=template['sha256'],
            PB1_supervised_dataset_local=ph['compiled_supervised_datasets']['BC'],PB1_supervised_source_map=ph['compiled_supervised_source_maps']['BC'],
            primary_change='One fixed main qualified960-BO3 demonstration pass with a predeclared pilot, original full B/fresh BC Adam and zero PPO credit')
        cr=ROOT/'runs'/read_json(ROOT/ph['PPO_arm_difference_acceptance']['C']['path'])['actual_GPU_source_run_id']
        c['PB1_input_capsule']={'run_id':cr.name,'manifest_sha256':sha256(cr/'remote-training-manifest.json')}
        c['local_archive_sources']=read_json(cr/'postflight'/cr.name/'verified-archive-catalog.json')['objects']
        path=ROOT/'configs/pb1-main-bc-science-001.json'
    else:
        if a.case=='main_BC_before':
            candidate=freeze_spec(read_json(ROOT/'agents/learned/pb1-native-candidate-da197928-v2/spec.json'));candidate_id='parent'
        else:
            arm=ph['arms']['BC'];key='exported_pilot' if a.case=='main_BC_pilot' else 'exported_endpoint'
            exported=arm[key];sr=exported['spec']
            if sha256(ROOT/sr['path'])!=sr['sha256']:raise ValueError('The sealed actual scientific model spec changed')
            candidate=freeze_spec(read_json(ROOT/sr['path']));candidate_id='BC_pilot' if a.case=='main_BC_pilot' else 'BC'
            if a.case=='main_BC_final' and not arm['training_finished']:raise ValueError('Final960 only, never best checkpoint')
        panel=read_json(ROOT/protocol['native_panel']['path'])
        opponents={x['policy']['id']:x for x in panel['opponents']}
        definition=protocol['evaluation_cases'][a.case];cells=[]
        for row in definition['fixed_cells']:
            if row['candidate_id']!=candidate_id:raise ValueError('Frozen candidate identity differs')
            opponent=opponents[row['opponent_id']]
            cells.append({**row,'candidate':copy.deepcopy(candidate),'reference':opponent['policy'],
                          'overlaps_PPO_training_opponents':opponent['overlaps_PPO_training_opponents']})
        c=read_json(ROOT/'configs/pb1-auxiliary-before-evaluation-001.json')
        c.update(PB1_science_protocol=protocol_ref,PB1_evaluation_case=a.case,policy_seed=protocol['evaluation_policy_seeds'][a.case],
            series_count=definition['BO3'],matchups=cells,primary_change='The registered main fixed model on identical concrete opponents and balanced seats; no model selection or sample extension')
        path=ROOT/f'configs/pb1-{a.case.replace("_","-")}-evaluation-001.json'
    register(path,c)
    from ptcg_lab.pb1_scope import validate_stage
    validate_stage(ROOT,c,read_json(ROOT/'research/autonomy/policy.json'),state,True,False)
    ph['last_prepared_config']=ref(path);state.update(updated_at=utcnow(),last_completed_action='Registered frozen main stage '+a.case)
    atomic_json(sp,state);print({'config':ref(path),'case':a.case,'actual_frozen_protocol':protocol_ref})

if __name__=='__main__':main()
