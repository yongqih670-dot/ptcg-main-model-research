"""Add hash-bound forward TR13 dispatch; legacy branches retain their semantics."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def edit(relative, pairs):
    p=ROOT/relative;text=p.read_text(encoding='utf-8')
    before=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030/before-source'/relative
    if before.exists():raise FileExistsError(before)
    before.parent.mkdir(parents=True,exist_ok=True);before.write_bytes(p.read_bytes())
    for old,new in pairs:
        if text.count(old)!=1:raise ValueError(relative+': '+old[:100])
        text=text.replace(old,new)
    p.write_text(text,encoding='utf-8')


def main():
    edit('ptcg_lab/server_trial.py',[
        ("    return files\n",'''    if config.get('forward_phase')=='TR13':
        # Engineering benchmark modules are unrelated to the native route.
        for name in ('framework_v2_scope.py','framework_v2_performance.py','framework_v2_checkpoint.py',
                     'compact_audit.py','shared_server_safety.py','server_resource_worker.py','server_environment_worker.py','boundary_worker.py','rl_audit.py'):
            files.pop('ptcg_lab/'+name,None)
    return files
'''),
        ("'continuous_mainline','volume_extension') else 'fresh_scientific'", "'continuous_mainline','volume_extension','tr13_native') else 'fresh_scientific'"),
        ("    authorized_TR12=config.get('check_variant')=='volume_extension'", "    authorized_TR12=config.get('check_variant')=='volume_extension'\n    authorized_TR13=config.get('forward_phase')=='TR13'"),
        ("    if authorized_TR12:maximum=(1800 if config.get('parent_acceptance_only') else 28800)+.5", "    if authorized_TR12:maximum=(1800 if config.get('parent_acceptance_only') else 28800)+.5\n    if authorized_TR13:maximum=config['training_wall_seconds']+.5"),
        ("        if authorized_TR12:\n            from .volume_extension import validate_local", "        if authorized_TR13:\n            from .tr13_prepare import validate_local\n            validate_local(project,config,deadline,current_run_id=output.name)\n        elif authorized_TR12:\n            from .volume_extension import validate_local"),
        ("        if config.get('check_variant') in ('continuous_mainline','volume_extension'):\n            numeric=", "        if config.get('check_variant') in ('continuous_mainline','volume_extension','tr13_native'):\n            numeric="),
        ("manifest.update(new_diagnostic_identity='TR12' if authorized_TR12 else 'TR11'", "manifest.update(new_diagnostic_identity='TR13' if authorized_TR13 else 'TR12' if authorized_TR12 else 'TR11'"),
        ("            if authorized_TR12:\n                manifest.update(source_point=", "            if authorized_TR12 or authorized_TR13:\n                manifest.update(source_point="),
        ("    if authorized_training_seconds:\n        manifest['TR11_runtime_scope']",'''    if authorized_TR13:
        from .tr13_scope import AUTH
        manifest['TR13_runtime_scope']={'authorization':AUTH,'absolute_unique_target':206935,
            'CPU_quota_cores':4,'memory_max_bytes':48*2**30,'execution_limit_seconds':config['training_wall_seconds'],
            'maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':60}
        manifest['framework_v2_checkpoint_cadence']=config['framework_v2_checkpoint_cadence']
        if active_clock:
            start_unix=float(os.environ['PTCG_ACTIVE_STARTED_UNIX'])
            manifest['active_clock_scope']={'spec':config['active_clock'],
                'execution_limit_seconds':float(os.environ['PTCG_ACTIVE_LIMIT_SECONDS']),
                'job_started_unix':start_unix,'hard_deadline_unix':deadline-20,
                'hard_window_seconds':deadline-20-start_unix,'startup_wait_seconds':0}
            from .active_clock import validate_scope
            validate_scope(manifest['active_clock_scope'])
    if authorized_training_seconds:
        manifest['TR11_runtime_scope']'''),
        ("            **({'TR12_authorized_training_seconds':28800} if authorized_TR12 else {}),", "            **({'TR12_authorized_training_seconds':28800} if authorized_TR12 else {}),\n            **({'TR13_authorized_training_seconds':config['training_wall_seconds']} if authorized_TR13 else {}),"),
        ("                        if manifest.get('new_diagnostic_identity')=='TR12':", "                        if manifest.get('new_diagnostic_identity') in ('TR12','TR13'):"),
        ("                    if mode=='derived_scientific':\n",'''                    if authorized_TR13:
                        for name in ['recovery-v2.json','framework-v2-cadence.jsonl','framework-v2-cold-recovery.json']:
                            archive_small(name,name,maximum=2*2**20,optional=not metrics.get('complete'))
                    if mode=='derived_scientific':
'''),
    ])
    edit('ptcg_lab/server_trial_agent.py',[
        ("            TR12_acceptance=False",'''            authorized_TR13=p.get('TR13_authorized_training_seconds')
            if authorized_TR13:
                preview_raw=base64.b64decode(p['manifest_base64'],validate=True)
                if hashlib.sha256(preview_raw).hexdigest()!=p['manifest_sha256']:raise ValueError('TR13 manifest changed')
                preview=json.loads(preview_raw);scope=preview.get('TR13_runtime_scope',{})
                authority={'path':'research/autonomy/authorizations/TR13-volume-100000-20261030.json',
                           'sha256':'66f917024fafd9771fce733878620c6a45c8d4b7abb6cb04435ac67ccc8fe601'}
                if (p['mode']!='derived_scientific' or preview.get('new_diagnostic_identity')!='TR13'
                        or scope.get('authorization')!=authority or scope.get('absolute_unique_target')!=206935
                        or scope.get('execution_limit_seconds')!=authorized_TR13
                        or not 100<authorized_TR13<=(5400 if preview.get('engineering_only') else 28800)
                        or scope.get('CPU_quota_cores')!=4 or scope.get('memory_max_bytes')!=48*2**30
                        or preview['training_config']['target_decisions']!=206935):
                    raise ValueError('TR13 forward runtime scope differs')
            TR12_acceptance=False'''),
        ("            if TR12_acceptance:maximum=1800", "            if TR12_acceptance:maximum=1800\n            if authorized_TR13:maximum=authorized_TR13"),
        ("active_scope=preview.get('active_clock_scope') if authorized_TR12 else None", "active_scope=preview.get('active_clock_scope') if authorized_TR12 or authorized_TR13 else None"),
        ("            self.clock_wait_started=None;self.clock_wait_seconds=0.", "            if authorized_TR13:\n                self.ticket.update(TR13_runtime_scope=self.manifest['TR13_runtime_scope'],new_diagnostic_identity='TR13')\n            self.clock_wait_started=None;self.clock_wait_seconds=0."),
    ])
    edit('ptcg_lab/server_trial_worker.py',[
        ("            if manifest.get('new_diagnostic_identity')=='TR12':", "            if manifest.get('new_diagnostic_identity')=='TR13':\n                from .tr13_prepare import prepare\n            elif manifest.get('new_diagnostic_identity')=='TR12':"),
        ("            execute([python,'-B','-m','ptcg_lab.train_ppo','--config',str(job/'payload-config.json'),'--output',str(job)],phase_deadline)", "            driver='ptcg_lab.tr13_train' if manifest.get('new_diagnostic_identity')=='TR13' else 'ptcg_lab.train_ppo'\n            execute([python,'-B','-m',driver,'--config',str(job/'payload-config.json'),'--output',str(job)],phase_deadline)\n            if manifest.get('new_diagnostic_identity')=='TR13':\n                execute([python,'-B','-m','ptcg_lab.tr13_cold_recovery','--ticket',str(ticket_path)],deadline-30)"),
    ])
    print('Added forward native TR13 route; no server job launched.')


if __name__=='__main__':main()
