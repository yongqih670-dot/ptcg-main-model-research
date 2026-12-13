from dm6_local import *
def get(s,h):
    op=sys.argv[1];check((h['status'],op) in [('online_snapshot','snapshot'),('manifest_ready','replays')],'read sequence')
    OL.mkdir(exist_ok=True)
    if op=='replays':
        verify(h['manifest'])
        check(not h['scientific_training_admitted'],'read only')
    remaining=float(os.environ['DM3_CPU_DEADLINE'])-time.time()
    try:
        res=subprocess.run([r'C:\Anaconda\python.exe','-I','-B','-X','utf8',str(M/'dm6_api_read.py'),op],timeout=remaining-20,capture_output=True)
    finally:
        if op=='replays':
            totals=sum(load(f).get('raw_bytes',0) for f in (OL/'replays').glob('*/download.json'))
            delta=(totals-h.get('replay_bytes',0))/GIB
            s['budget_used']['raw_replay_download_gib']+=delta;h['replay_bytes']=totals
    if res.returncode:
        print(res.stdout.decode('utf8','ignore')[:110] if res.stdout.startswith(b'Official read error') else 'SDK process error',flush=True)
        raise ValueError('Kaggle read only process failed')
    if op=='snapshot':
        folder=max((OL/'snapshots').glob('*/ready.json')).parent
        h['raw_snapshot']={f.name:ref(f) for f in folder.iterdir() if f.is_file()};h['status']='snapshot_received'
        print(folder,load(folder/'ready.json'),len(load(folder/'59733136.json')['rows']))
    else:
        items=[load(f) for f in (OL/'replays').glob('*/download.json')]
        print('public episode downloads',len(items),'successful',sum(x['success'] for x in items),'raw bytes',totals)
        h['status']='replays_received' if len(items)==len(load(verify(h['manifest']))['eligible']) else 'manifest_ready'
if __name__=='__main__':controlled('read-'+sys.argv[1],'engineering',1800,1,get)
