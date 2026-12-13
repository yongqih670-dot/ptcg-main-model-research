"""Build the arm-aware original-byte postflight; no checkpoint format change."""
from pathlib import Path
root=Path(__file__).resolve().parents[1]
text=(root/'ptcg_lab/tr16_archive_audit.py').read_text(encoding='utf-8')
text=text.replace('TR16','TR17').replace('tr16_','tr17_').replace('407152','839120').replace('1007152','939120')
text=text.replace("    for prior in config.get('complete_prior_terminal_archives',[]):", "    for prior in []:")
text=text.replace("if config.get('complete_missing_terminal_archive'):","if False:")
text=text.replace("if config.get('TR17_storage_capacity_difference'):","if False:")
text=text.replace("    reuse=config.get('acceptance_reuse')","    reuse=None\n    arm=source_config['TR17_arm']\n    latest_only=config.get('latest_only',False)")
text=text.replace("    points=index['points'][-1:] if reuse else index['points']","    points=index['points'][-1:] if latest_only else index['points']")
text=text.replace("if not reuse and len(checked)!=2:","if not latest_only and len(checked)!=2:")
text=text.replace("if reuse and not failure_recovery", "if latest_only and not failure_recovery")
text=text.replace("if len(value['model'])!=127 or len(value['optimizer']['state'])!=97 or set(value['rng'])!={'python','numpy','torch','cuda'} or 'cpu_sampler_rng' not in value:",
 "if value.get('TR17_arm')!=arm or set(value['rng'])!={'python','numpy','torch','cuda'} or 'cpu_sampler_rng' not in value:")
text=text.replace("        pending=0",'''        if value['fork_pending_excluded']!=4174 or value['inherited_pending_remaining']!=0:
            raise ValueError('TR17 fork exclusion changed')
        if arm=='A':
            if len(value['model'])!=127 or len(value['optimizer']['state'])!=97 or value.get('model_extensions'):
                raise ValueError('Original A actor/value/Adam coverage differs')
        else:
            from .tr17_policy_extensions import validate_options
            if validate_options(value.get('model_extensions'))!={'zone_readout':True,'memory_size':128,'heads':4}:
                raise ValueError('Complete B recurrent schema differs')
            if not {'base.value_mlp.2.weight','base.value_mlp.2.bias','memory.weight_ih','memory.weight_hh',
                    'zone_attention.0.in_proj_weight','policy_residual.2.weight','value_residual.weight'}<=set(value['model']):
                raise ValueError('B actor/value/GRU/zone coverage incomplete')
        if not value['rng']['cuda']:raise ValueError('Accepted exact CUDA streams missing')
        pending=0''')
text=text.replace("        actual=checkpoint_decisions(value)",'''        if value.get('partial_ppo') is not None:
            from .tr17_transaction import validate
            rows=[]
            for record in value['archive_state']['live_expected']:
                if record['policy_version']==value['version']:
                    rows.extend(torch.load(io.BytesIO(payload(mapping[record['trajectory_path']])),map_location='cpu',weights_only=False)['decisions'])
            validate(value['partial_ppo'],len(rows),2,decisions=rows)
            if any(d['decision_namespace']!=value['decision_namespace'] for d in rows):raise ValueError('Mixed arm partial input')
        actual=checkpoint_decisions(value)''')
text=text.replace("[:54]","[:107]").replace("[54:]","[107:]").replace('Historical54','Historical107')
text=text.replace("'latest_only':bool(reuse)","'latest_only':bool(latest_only)")
text=text.replace("'storage_capacity_difference_passed':bool(config.get('TR17_storage_capacity_difference'))", "'storage_capacity_difference_passed':False")
text=text.replace("'source_run_id':source.name,'checked_points'", "'source_run_id':source.name,'TR17_arm':arm,'checked_points'")
(root/'ptcg_lab/tr17_archive_audit.py').write_text(text,encoding='utf-8')
print('TR17 complete byte/semantic/cursor/namespace audit built')
