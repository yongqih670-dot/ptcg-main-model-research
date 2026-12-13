"""Bind existing complete v11 BO3s and its actual full parent, read-only."""
from pathlib import Path
import gzip,hashlib,io,json,sys,time
V2=Path(__file__).resolve().parents[1];ROOT=V2.parents[2]
sys.path[:0]=[str(ROOT),str(V2/'source')]
from fo_v2.durable import full_hash,atomic_json
from ptcg_lab.archive_compressed import verify_archive

def main():
    import psutil,torch
    psutil.Process().cpu_affinity(psutil.Process().cpu_affinity()[-3:]);torch.set_num_threads(2)
    inventory=ROOT/'runs/20261029T033029Z_tr12-early-stop-cold-recovery-repair2_93c518/verified-archive-inventory.json'
    objects=json.loads(inventory.read_text(encoding='utf-8'))['objects'];summaries={}
    def ack(row):
        p=ROOT/row['ack']['path']
        if full_hash(p)[0]!=row['ack']['sha256']:raise ValueError('Archive ACK manifest changed')
        return json.loads(p.read_text(encoding='utf-8'))
    for row in objects:
        if '/series/' not in row['archive_relative']:continue
        a=ack(row);data=verify_archive(ROOT/row['archive_root'],a,collect=True);s=json.loads(data)
        if int(s['policy_version'])==11:
            if s['statuses']!=['DONE','DONE']:raise ValueError('Incomplete fixture BO3')
            summaries[s['series_id']]=(row,s)
    trajectories=[];parent=None
    for row in objects:
        if row['object_sha256']=='056f566a42ae5e84c123d57e4e54ca45ad1f86b16e318458785c1e5c910a278c':
            a=ack(row);verify_archive(ROOT/row['archive_root'],a);parent=dict(row,ack_value=a)
        name=row['archive_relative']
        if '/rollouts/v0011-' not in name:continue
        sid=int(Path(name).name.split('-s')[1].split('.')[0])
        if sid not in summaries:continue
        a=ack(row);raw=verify_archive(ROOT/row['archive_root'],a,collect=True)
        value=torch.load(io.BytesIO(raw),map_location='cpu',weights_only=False)
        s=summaries[sid][1]
        if value['series_id']!=sid or len(value['decisions'])!=s['learner_decisions']:raise ValueError('Fixture trajectory/summary differs')
        trajectories.append(dict(row,series_id=sid,decisions=len(value['decisions']),ack_value=a,summary=s,
                                 summary_archive=summaries[sid][0]))
    trajectories.sort(key=lambda r:r['series_id'])
    if not parent or sum(r['decisions'] for r in trajectories)!=8203 or len(trajectories)!=48:raise ValueError('Fixed full rollout missing')
    cfg=ROOT/'runs/20261028T120947Z_tr12-volume-segment-002-timed_f86562/remote-results/payload-config.json'
    config=json.loads(cfg.read_text(encoding='utf-8'))
    spec=dict(schema=2,scope='engineering replay, zero research credit',inventory_path=str(inventory.relative_to(ROOT)),inventory_sha256=full_hash(inventory)[0],
        parent=parent,BO3=48,rollout_decisions=8203,trajectories=trajectories,
        production_config_path=str(cfg.relative_to(ROOT)),production_config_sha256=full_hash(cfg)[0],ppo=config['ppo'],
        bundle_path=config['bundle_path'],actor_source_sha256=full_hash(ROOT/'agents/frozen/ppo-zero-anchor/ptcg/rl/model.py')[0],
        limitations=['Recorded complete BO3 tape, not a native environment run.','Parent and whole first-epoch coverage are real; disposable engineering updates do not change research models or ledgers.'])
    target=V2/'reports/FIXTURE.json'
    if target.exists() and json.loads(target.read_text(encoding='utf-8'))!=spec:raise ValueError('Frozen fixture changed')
    atomic_json(target,spec);print(json.dumps(dict(BO3=48,decisions=8203,parent_sha256=parent['object_sha256'],fixture_sha256=full_hash(target)[0])))
if __name__=='__main__':main()
