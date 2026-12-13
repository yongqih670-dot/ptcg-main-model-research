"""Generate one locked independent BO3 block, retaining transport failures."""
from pathlib import Path
import shutil
import sys
import time
from zipfile import ZIP_STORED,ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab import evaluate
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from scripts.hs4_attack_continuity_recover_source import inspect_row,source_spec,stage_row
from scripts.hs4_register import ref,verify


def main(path):
    params=read_json(path); run=path.parent
    protocol=read_json(verify(params['validation_protocol']))
    order=read_json(verify(params['block']))
    if params['block'] not in protocol['source_orders']:
        raise ValueError('Source block was not in the original frozen blind allocation')
    for item in protocol['runtime']:
        verify(item)
    schedule=read_json(verify(order['schedule'])); spec=source_spec(schedule)
    inference=run/'source'; inference.mkdir(); failures=[]; started={}
    journal=run/'SOURCE_JOURNAL.jsonl'

    def check():
        if time.time()>=params['deadline_unix']-90:
            raise TimeoutError('Fresh source reached its independent fixed reserve')
        if shutil.disk_usage(ROOT).free<20*2**30:
            raise OSError('Physical project reserve reached')

    def collect(row,folder):
        i=row['series_id']; check()
        evidence=inspect_row(spec,row,folder)
        if not evidence:
            err={'slot':i,'row':ref(stage_row(folder,i)),'logs':ref(folder/f'agent-logs-{i:05d}.json'),
                 'replay':ref(folder/f'episode-{i:05d}.json.gz')}
            failures.append(err); append_series(run/'SOURCE_TRANSPORT_FAILURES.jsonl',err)
            return False
        if i in started:
            raise ValueError('A completed independent slot would be overwritten')
        started[i]=evidence; append_series(journal,row)
        if len(started)==1 or len(started)%16==0:
            atomic_json(run/'progress.json',{'at':utcnow(),'stage':'independent_whole_BO3',
                'done':len(started),'target':order['source_BO3'],'transport_failures':len(failures),'paired_scores_opened':0})
        return True

    retry=[]
    for row in evaluate.run_rows(spec,range(order['source_BO3']),inference):
        if not collect(row,inference):
            retry.append(row['series_id'])
    if retry:
        if len(retry)>order['transport_retries_max']:
            raise RuntimeError('Too many independent evaluation transport failures')
        recovered=run/'transport-retries'; recovered.mkdir()
        for row in evaluate.run_rows({**spec,'workers':1},sorted(retry),recovered):
            if not collect(row,recovered):
                raise RuntimeError('Original independent slot suffered a second transport failure')
    ids=sorted(started)
    if ids!=list(range(order['source_BO3'])):
        raise ValueError('An immutable blind source slot has no certified complete BO3')
    manifest=run/'SOURCE_MANIFEST.json'; archive=run/'COMPLETE_SOURCE_REPLAYS.zip'
    atomic_json(manifest,{'at':utcnow(),'schedule':order['schedule'],'subjects':[started[i] for i in ids],
                          'normal_complete':True,'official_game_seed_exposed':False})
    with ZipFile(archive,'x',compression=ZIP_STORED) as out:
        for i in ids:
            check(); rel=started[i]['replay']; out.write(ROOT/rel,rel)
    atomic_json(run/'METRICS_INDEX.json',{'at':utcnow(),'complete':True,'mode':params['mode'],
        'protocol':params['validation_protocol'],'source_BO3':len(ids),'cohort':order['cohort'],
        'source_manifest':ref(manifest),'source_archive':ref(archive),'official_journal':ref(journal),
        'transport_failures':failures,'paired_scores_opened':0})


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
