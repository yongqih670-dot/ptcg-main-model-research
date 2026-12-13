"""Generate the 2,048 fixed development sources with no terminal scoring."""
from pathlib import Path
import shutil
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_follow_validate_worker import generate,progress
from scripts.hs4_register import ref,verify


def main(parameters):
    params=read_json(parameters); run=parameters.parent; cfg=read_json(verify(params['protocol']))
    schedule=read_json(verify(cfg['development_schedule']))
    for item in cfg['source_runtime']:
        verify(item)
    out=run/'source'; out.mkdir()
    def check():
        if time.time()>=params['deadline_unix']-45:
            raise TimeoutError('Continuity source deadline reached')
        if shutil.disk_usage(ROOT).free<cfg['runtime']['physical_reserve_bytes']:
            raise OSError('Continuity source reached the physical disk reserve')
    manifest,archive,rows=generate(run,out,schedule,{'fresh_schedule':cfg['development_schedule']},check)
    atomic_json(run/'metrics.json',{'at':utcnow(),'protocol':params['protocol'],'complete':True,'source_BO3':len(rows),
        'source_manifest':ref(manifest),'source_archive':ref(archive),'official_source_journal':ref(out/'series.jsonl'),
        'paired_scores_read':0,'formal_BO3':0})
    progress(run,'sources_sealed',done=len(rows),target=len(rows),paired_scores_read=0)


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
