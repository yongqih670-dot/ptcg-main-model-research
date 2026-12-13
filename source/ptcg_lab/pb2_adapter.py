"""The explicitly registered small adapter used for opponent construction."""
def configure(model,config):
    mode=config.get('BC_trainable_parameters')
    if mode is None:return
    if config.get('PB2_arm')!='OPPONENT_BC' or mode!='zone_and_GRU_policy_adapter_only':
        raise ValueError('Adapter-only optimization is scoped to shared opponent BC')
    from .tr17_policy_extensions import value_parameter
    for name,parameter in model.named_parameters():
        parameter.requires_grad_(not name.startswith('base.') and not value_parameter(name))
    if not any(p.requires_grad for p in model.parameters()):raise ValueError('Empty opponent adapter')
