from pathlib import Path
R=Path(__file__).resolve().parents[1]
p=R/'ptcg_lab/server_trial_worker.py';s=p.read_text(encoding='utf-8')
s=s.replace('    else:run(args.ticket)', '''    else:
        ticket=read_json(args.ticket)
        if ticket.get('new_diagnostic_identity')=='TR15':
            from .tr15_framework import observe
            from .framework_v3_exit import ObservedCall
            job=Path(ticket['job_directory'])
            try:
                with ObservedCall(observe('worker',job)):run(args.ticket)
            finally:
                atomic_json(job/'TR15-exit-observations.json',{'observations':[read_json(p) for p in sorted((job/'exit-evidence').glob('*.json'))]})
        else:run(args.ticket)''')
p.write_text(s,encoding='utf-8',newline='\n')
p=R/'ptcg_lab/rl_engine_worker.py';s=p.read_text(encoding='utf-8')
s=s.replace("if __name__=='__main__':main()",'''if __name__=='__main__':
    import os
    if os.environ.get('PTCG_TR15_V3_ACTIVE')=='1':
        from .tr15_framework import observe
        from .framework_v3_exit import ObservedCall
        with ObservedCall(observe('engine',os.environ['PTCG_TR15_JOB_DIRECTORY'])):main()
    else:main()''')
p.write_text(s,encoding='utf-8',newline='\n')
p=R/'ptcg_lab/server_trial.py';s=p.read_text(encoding='utf-8')
s=s.replace("                    elif authorized_TR13:\n", """                    elif manifest.get('TR15_native_acceptance'):
                        for name in ['TR15-native-selfplay-acceptance.json','TR15-cursor-comparison.json',
                                     'TR15-native-collect.json','TR15-native-cut.json','TR15-native-finish.json',
                                     'TR15-native-probe.json','TR15-native-cache-control.json',
                                     'TR15-exit-observations.json','selfplay-snapshot-audit.json',
                                     'framework-v3-native-manifest.json','recovery-v2.json',
                                     'framework-v2-cadence.jsonl','framework-v2-cold-recovery.json']:
                            archive_small(name,name,maximum=4*2**20,optional=False)
                    elif authorized_TR13:
""")
s=s.replace("if mode=='derived_scientific' and not manifest.get('GPU_cursor_repair_only')", "if mode=='derived_scientific' and not manifest.get('GPU_cursor_repair_only')")
# Engineering uses its actual detailed reports, not unrelated legacy bootstrap names.
s=s.replace("for name in ['derived-inheritance.json','derived-gpu-bootstrap.json','derived-gpu-restore.json','payload-config.json','training-updates.json','league.json']:","for name in (['derived-inheritance.json','payload-config.json','training-updates.json','league.json'] if manifest.get('TR15_native_acceptance') else ['derived-inheritance.json','derived-gpu-bootstrap.json','derived-gpu-restore.json','payload-config.json','training-updates.json','league.json']):")
p.write_text(s,encoding='utf-8',newline='\n')
