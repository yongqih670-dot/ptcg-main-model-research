from pathlib import Path
R=Path(__file__).resolve().parents[1]
source=(R/'scripts/probe_TR15_capacity.py').read_text(encoding='utf-8')
source=source.replace("atomic_json(D/'readonly-capacity.json',value)","atomic_json(D/'recovery-20261102/capacity-after-acceptance.json',value)")
exec(compile(source,str(R/'scripts/probe_TR15_capacity.py'),'exec'),
     {'__file__':str(R/'scripts/probe_TR15_capacity.py'),'__name__':'__main__'})
