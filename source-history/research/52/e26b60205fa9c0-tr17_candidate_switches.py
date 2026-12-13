"""Independent forward engineering switches, all off by default."""
NAMES=('action_map','replay_layout','sequence_index','outbox_index','checkpoint_reference_plan','reference_core_parameters','source_restore_transaction','immutable_staging','archive_delta_transport')
def switches(config):
    value=config.get('framework_candidate_switches',{})
    if not isinstance(value,dict) or set(value)-set(NAMES) or any(type(v) is not bool for v in value.values()):
        raise ValueError('Unknown/nonboolean candidate switch')
    return {k:value.get(k,False) for k in NAMES}
def install_model(model,config):
    from .tr17_action_plan import configure,FLAG
    from .tr17_candidate_layout import BatchLayouts
    flags=switches(config)
    old=config.get(FLAG,False)
    if type(old) is not bool:raise ValueError('Legacy candidate flag must be boolean')
    if FLAG in config and 'action_map' in config.get('framework_candidate_switches',{}) and old!=flags['action_map']:
        raise ValueError('Conflicting v1/v2 action-cache flags')
    configure(model,{FLAG:old or flags['action_map']})
    model._candidate_batch_layouts=BatchLayouts() if flags['replay_layout'] else None
    from .tr17_reference_parameters import configure as configure_transfers
    if hasattr(model,'base'):configure_transfers(model.base,flags['reference_core_parameters'])
    return flags
