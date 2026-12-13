from pathlib import Path
R=Path(__file__).resolve().parents[1]
source=(R/'scripts/probe_TR15_partial_initialize.py').read_text(encoding='utf-8')
source=source.replace('20261101T145839Z_tr15-native-v41-selfplay-difference-repair-001_8cd807',
                      '20261102T035353Z_tr15-selfplay-segment-001_2ccad0')
source=source.replace('/PARTIAL_INITIALIZE_RECONCILED.json','/recovery-20261102/SCIENCE_INIT_RECONCILED.json')
exec(compile(source,str(R/'scripts/probe_TR15_partial_initialize.py'),'exec'),
     {'__file__':str(R/'scripts/probe_TR15_partial_initialize.py'),'__name__':'__main__'})
