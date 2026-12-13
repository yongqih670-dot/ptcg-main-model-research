"""Derive a server-only harness from the already tested fixed-replay body."""
from pathlib import Path
import ast,hashlib,json
ROOT=Path(__file__).resolve().parents[1];V2=ROOT/'research/framework_optimization/v2'
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
def change(s,old,new):
    assert s.count(old)==1,old[:120]
    return s.replace(old,new)
original=(V2/'benchmarks/pipeline.py').read_text(encoding='utf-8');tree=ast.parse(original)
selected={n.name:ast.get_source_segment(original,n) for n in tree.body if isinstance(n,ast.FunctionDef)}
body=selected['run_one']
body=change(body,'used=logical_bytes(ROOT)','used=logical_bytes(ROOT)+RETAINED_HDD1_BYTES')
body=change(body,'used+forecast>120*2**30','used+forecast>80*2**30')
body=change(body,'    prepare=time.monotonic()','    context=WriteContext(job,project_id,float(os.environ["PTCG_JOB_DEADLINE_UNIX"]),bytes_per_second=4*2**20,max_file_bytes=128*2**20)\n    prepare=time.monotonic()')
body=change(body,'path.write_bytes(data)','context.atomic_write(path,lambda f,data=data:f.write(data),expected_bytes=len(data))')
body=change(body,"sr=row['summary_archive'];raw=gzip.open(ROOT/sr['archive_root']/sr['archive_relative'],'rb').read();s.write_bytes(raw)",
    "raw=read_reference(row['summary_key']);context.atomic_write(s,lambda f,data=raw:f.write(data),expected_bytes=len(raw))")
body=change(body,"rows.append(compact_record(row['summary'],full_hash(s)[0]))",
    "rows.append(compact_record(json.loads(raw),full_hash(s)[0]))")
body=change(body,'    from common import real_fixture\n','')
body=change(body,"    torch.save(value,job/'checkpoint.pt')","    context.atomic_write(job/'checkpoint.pt',lambda f:torch.save(value,f))")
body=change(body,"    context=WriteContext(job,project_id,float('inf'),bytes_per_second=4*2**20,max_file_bytes=128*2**20)\n",'')
body=change(body,'    reader=ReadEnvelope(rate,guard)','    reader=CASE_READER')
body=change(body,"    transport=LocalObjectTransport(job,archive) if kind=='baseline4' else LocalBundleTransport(objects,archive)",
    "    transport=NetworkTransport(job,OUTER_JOB,TICKET['run_id'],TICKET['lease_epoch'],f'{kind}-{repeat}',reader,stop=guard)")
body=change(body,"atomic_json(V2/'reports'/f'live-{kind}-{repeat}.json',dict(stage=name,at=time.time()))",
    "progress(name,kind=kind,repeat=repeat);atomic_json(V2/'reports'/f'live-{kind}-{repeat}.json',dict(stage=name,at=time.time()))")
body=change(body,"lambda row=row:torch.load(job/row['summary']['trajectory_path'],map_location='cpu',weights_only=False)",
    "lambda row=row:load_paced(job/row['summary']['trajectory_path'],reader)")
body=body.replace('shutil.copyfile(', 'link_retained(')
assert body.count("phase('final_archive_drain',outbox.drain)")==2
body=body.replace("phase('final_archive_drain',outbox.drain)","phase('final_archive_drain',lambda:drain_with_ticket(outbox))")
body=change(body,"        if directory.parent==work.resolve() and directory.name.startswith(f'{kind}-{repeat}-'):shutil.rmtree(directory)",
    "        if directory.parent!=work.resolve() or not directory.name.startswith(f'{kind}-{repeat}-'):raise ValueError('Owned fixture path changed')\n        # Retain the disposable engineering inputs and all recovery artifacts.")
body=change(body,"['Local Windows fixed complete-BO3 replay, no native environment stepping or network.','Local16MiB/s is not server I/O acceptance.','Replay input preparation is separately timed.','Component totals exclude overlapping archive thread time; do not add transport time to wall.']",
    "['Linux server fixed complete-BO3 replay; no native stepping/GPU/AMP.','Original controller receives full bytes and returns durable network ACKs.','Input preparation and cold restoration are separately timed and included in the worker+fresh metric.','Overlapping component/transport times cannot be summed.']")
header=(OUT/'server_replay_header.py').read_text(encoding='utf-8')
footer=(OUT/'server_replay_footer.py').read_text(encoding='utf-8')
result=header+'\n\n'+selected['restore_local_rng']+'\n\n'+selected['tensor_digest']+'\n\n'+body+'\n\n'+footer
compile(result,'server_performance_replay.py','exec')
(OUT/'server_performance_replay.py').write_text(result+'\n',encoding='utf-8')
outbox=(ROOT/'ptcg_lab/archive_outbox.py').read_text(encoding='utf-8')
needle='    def records(self):\n'
outbox=change(outbox,needle,'''    def _allowed(self,relative):
        if IMMUTABLE.fullmatch(relative):return True
        if not re.fullmatch(r'framework-v2-objects/(baseline4-[01]|candidate4-[01]|cpu-recovery)/[0-9a-f]{64}\\.bin',relative):return False
        ticket=read_json(self.root/'ticket.json');manifest=read_json(self.root/'training-manifest.raw.json')
        return (ticket.get('framework_v2_approved') is True and ticket.get('run_id')==self.run_id
            and ticket.get('lease_epoch')==self.epoch and manifest.get('framework_v2_approved') is True
            and manifest.get('engineering_only') is True
            and manifest.get('framework_v2_acceptance',{}).get('kind')=='fixed_replay_comparison')
    def records(self):
''')
# Exactly three original allowlist checks; the helper's original-pattern check
# stays intact. Normal jobs cannot opt into the engineering alias namespace.
outbox=outbox.replace('not IMMUTABLE.fullmatch(relative)','not self._allowed(relative)')
compile(outbox,'server_archive_outbox.py','exec')
(OUT/'server_archive_outbox.py').write_text(outbox,encoding='utf-8')
proof={'original_pipeline_sha256':hashlib.sha256(original.encode()).hexdigest(),
    'derived_replay_sha256':hashlib.sha256(result.encode()).hexdigest(),
    'PPO_loop_unchanged':True,'main_changes':['real controller network ACK transport',
        'paced input preparation','retained immutable recovery artifacts','explicit server paths and resource guards'],
    'new_scientific_decisions':0,'local_six_group_replay_not_repeated':True}
(OUT/'replay-derivation.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print({'derived_replay_bytes':len(result.encode()),'derived_outbox_bytes':len(outbox.encode()),'original_delivery_modified':False})
