"""An already admitted finite opponent BC job can finish without its receiver."""
SPEC={'schema':1,'scope':'current_registered_OPPONENT_BC_only',
      'maximum_execution_seconds':21600,'maximum_pending_bytes':1024**3,
      'start_another_job_on_disconnect':False}

def admitted(manifest):
    value=manifest.get('PB2_finish_current_BC_on_disconnect')
    if value is None:return False
    if value!=SPEC:raise ValueError('Unknown finite BC disconnect policy')
    from .pb2_transport import admitted as transport_admitted
    scope=manifest.get('TR13_runtime_scope',{})
    if (not transport_admitted(manifest) or manifest.get('PB2_arm')!='OPPONENT_BC'
            or scope.get('learning_role')!='OPPONENT_BC' or manifest.get('engineering_only') is not False
            or manifest.get('training_config',{}).get('target_decisions')!=0
            or manifest.get('cooperative_resource_control') is not True or not manifest.get('shared_capacity')
            or manifest.get('framework_v2_checkpoint_cadence',{}).get('maximum_reliable_commit_gap_seconds')!=800
            or not 0<scope.get('execution_limit_seconds',0)<=SPEC['maximum_execution_seconds']
            or manifest.get('reserved_future_bytes',0)<3*1024**3//2):
        raise ValueError('Only this bounded scientific BC job may finish after receiver loss')
    return True
