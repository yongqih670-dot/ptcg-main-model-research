"""Collect a prospectively sized coverage-only or future blind whole-source cohort."""
from pathlib import Path
import shutil
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_follow_validate_worker import generate,progress
from scripts.hs4_register import ref,verify


def main(parameter_path):
    params=read_json(parameter_path); run=parameter_path.parent; branch=read_json(verify(params['source_order']))
    for item in branch['runtime']:
        verify(item)
    roster=read_json(verify(branch['schedule'])); dest=run/'source'; dest.mkdir()
    def check():
        if time.time()>=params['deadline_unix']-45:
            raise TimeoutError('Whole-source job reached its fixed terminal reserve')
        if shutil.disk_usage(ROOT).free<branch['physical_reserve_bytes']:
            raise OSError('The fixed physical storage reserve was reached')
    manifest,archive,rows=generate(run,dest,roster,{'fresh_schedule':branch['schedule']},check)
    output=run/'metrics.json'
    atomic_json(output,{'at':utcnow(),'protocol':params['protocol'],'complete':True,'source_BO3':len(rows),
        'source_manifest':ref(manifest),'source_archive':ref(archive),'official_source_journal':ref(dest/'series.jsonl'),
        'paired_scores_read':0,'formal_BO3':0})
    atomic_json(run/'METRICS_INDEX.json',{'at':utcnow(),'completed':True,'data':ref(output),'protocol':params['protocol'],'mode':params['mode']})
    progress(run,'sources_sealed',done=len(rows),target=len(rows),paired_scores_read=0)


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
