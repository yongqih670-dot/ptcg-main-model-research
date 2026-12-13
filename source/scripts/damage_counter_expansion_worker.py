"""Collect one lane of new split-KO mechanics development sources."""
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from scripts.damage_counter_mechanics import compare, components, eligible
from scripts.hs4_register import ref, verify
from scripts.panel_response_worker import live_source


def worker(path):
    from ptcg_lab.evaluate import load_official

    arguments=read_json(path)
    settings=read_json(verify(arguments['binding']))
    for item in settings['runtime']:
        verify(item)
    calibration=read_json(verify(settings['calibration_protocol']))
    binding=read_json(verify(calibration['official_formal_binding']))
    for component in read_json(verify(calibration['native_windows_official']))['files'].values():
        verify(component)
    runtime,engine,prior=components(calibration)
    output=path.parent
    make=load_official(output)
    seen=set(arguments['excluded'])
    journal=output/'DEVELOPMENT.jsonl'
    for i,task in enumerate(arguments['tasks'],1):
        if time.time()>=arguments['deadline']-30:
            raise TimeoutError('New split-KO source lane reached its fixed deadline')
        started=time.monotonic()
        record=live_source(output,task,binding,runtime,make)
        trace=record['source_trace_sha256']
        if trace in seen:
            raise ValueError('A complete BO3 duplicates a frozen source')
        seen.add(trace)
        with gzip.open(verify(record['source']),'rt',encoding='utf-8') as stream:
            episode=json.load(stream)
        candidates=eligible(episode,task,engine.cards)
        root=candidates['representative']
        paired=compare(record['source'],task,root['step'],runtime,engine,prior,settings['worlds_per_mechanical_pair']) if root else None
        append_series(journal,{**record,**candidates,'paired_effect':paired,'elapsed_source_seconds':time.monotonic()-started})
        atomic_json(output/'PROGRESS.json',{'at':utcnow(),'complete_sources':i,'expected':len(arguments['tasks'])})
    atomic_json(output/'RESULT.json',{'journal':ref(journal),'tasks':len(arguments['tasks'])})


if __name__=='__main__':
    worker(Path(sys.argv[1]).resolve())
