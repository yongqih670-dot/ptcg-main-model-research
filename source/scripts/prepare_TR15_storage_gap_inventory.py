from pathlib import Path
R=Path(__file__).resolve().parents[1]
source=(R/'scripts/inventory_TR15_closed_server_trajectories.py').read_text(encoding='utf-8')
source=source.replace('if logical>=5*2**30 or len(rows)>=256:break','if logical>=1*2**30 or len(rows)>=64:break')
source=source.replace("atomic_json(D/'CLOSED_SERVER_TRAJECTORY_PLAN.json',plan)","atomic_json(D/'recovery-20261102/STORAGE_GAP_PLAN.json',plan)")
exec(compile(source,str(R/'scripts/inventory_TR15_closed_server_trajectories.py'),'exec'),
     {'__file__':str(R/'scripts/inventory_TR15_closed_server_trajectories.py'),'__name__':'__main__'})
