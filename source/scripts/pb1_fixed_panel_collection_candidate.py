"""Inert terminal-report selector for PB1's fixed policy/deck panel."""
def skip_PB1_inapplicable_selfplay_report(manifest,name):
    if name!='PB1-selfplay-snapshot-audit.json':return False
    from ptcg_lab.pb1_scope import validate_remote
    from ptcg_lab.pb1_league import FIXED_WEIGHTS
    validate_remote(manifest['TR13_runtime_scope'],manifest['mode'],manifest['new_diagnostic_identity'])
    training=manifest['training_config'];role=training['PB1_arm'];scope=manifest['TR13_runtime_scope']
    if (manifest['new_diagnostic_identity']!='PB1' or role not in ('C','D')
            or scope['learning_role']!=role or training['league']['weights']!=FIXED_WEIGHTS):
        raise ValueError('Only actual PB1 C/D fixed-policy panels omit a selfplay report')
    panel=training['league']['fixed_opponents']
    if (len(panel)<4 or len({p['id'] for p in panel})!=len(panel)
            or len({p['archetype'] for p in panel})<4
            or any(not 0<p['weight']<=1 for p in panel) or abs(sum(p['weight'] for p in panel)-1)>1e-9):
        raise ValueError('A concrete diverse normalized fixed policy/deck panel is required')
    return True
