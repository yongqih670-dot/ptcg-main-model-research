"""Return missing originals of an already successful GPU case; never rerun it."""
from pathlib import Path
import argparse,base64,hashlib,json,os,shutil,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.pb2_ssh_stream import open_readonly_stream
from ptcg_lab.archive_outbox import drain_available
from ptcg_lab.server_environment import durable_bytes

def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args()
    output=ROOT/'runs'/a.run;s=read_json(ROOT/'research/autonomy/state.json');ph=s['forward_phases']['PB2']
    assert s['active_run_id']==output.name and s['active_job']['job_kind']=='PB2_ppo_collect'
    rid=ph['completed_PPO_return_source'];source=ROOT/'runs'/rid;cfg=read_json(source/'config.json')
    assert rid in ph['engineering_run_ids'] and cfg['engineering_only'] and cfg['PB2_learning_role'] in ('C','D')
    assert read_json(source/'attempts.json')[-1]['status']=='wall_timeout'
    lease=read_json(source/'remote-job.json');manifest=read_json(source/'remote-training-manifest.json')
    bound=json.loads(base64.b64decode(manifest['framework_v3_manifest_base64']))
    deadline=min(float(os.environ['PTCG_PB2_DEADLINE']),time.time()+1700)
    stream=open_readonly_stream(cfg,source/'source/ptcg_lab',output,deadline)
    try:
        observed=stream.request('attach_terminal',{'lease':lease,'manifest_sha256':sha256(source/'remote-training-manifest.json'),
            'source_checker_hashes':bound['runtime_sources'],'deadline_unix':deadline},timeout=90)
        assert observed['service_properties']['ExecMainStatus']=='0' and not observed['service_properties']['ControlGroup']
        terminal=source/'remote-terminal.json';assert not terminal.exists()
        atomic_json(terminal,{**lease,'at':utcnow(),'host_boot_id':lease['identity']['host_boot_id'],'server_unix':time.time(),
            'service_properties':observed['service_properties'],'CPU_return_job':output.name})
        lease.update(terminal_receipt_path=terminal.relative_to(ROOT).as_posix(),terminal_receipt_sha256=sha256(terminal));atomic_json(source/'remote-job.json',lease)
        names=['trial-metrics.json','metrics.json','recovery-v2.json','framework-v2-cadence.jsonl','framework-v2-cold-recovery.json',
            'PB2-frozen-start-index.json','PB2-frozen-start.json','PB2-new-GPU-stream-origin.json','latest-exact-GPU-restore.json',
            'complete-inherited-state-restore.json','framework-v3-native-manifest.json','payload-config.json','derived-inheritance.json',
            'training-updates.json','league.json','progress.json','checkpoint-commits/index.json','PB2-real-input-parity.json',
            'PB2-real-full-BPTT.json','PB2-next-step-reference.json','PB2-cold-next-step-comparison.json','PB2-public-rule-GPU-mask-replay.json',
            'PB2-native-adapter-comparison.json','PB2-native-public-damage-audit.json','PB2-history-loading-probe.json',
            'active-clock-server.json','phase-timing-train.json','logs/payload.log']
        for name in names:
            offset=0;chunks=[]
            while True:
                row=stream.request('read_file',{'path':name,'offset':offset,'count':256*1024,'optional':True})
                if row.get('exists') is False:break
                assert row['size']<=8*2**20
                data=base64.b64decode(row['base64'],validate=True);assert hashlib.sha256(data).hexdigest()==row['sha256']
                chunks.append(data);offset+=len(data)
                if offset==row['size']:
                    target=source/'remote-results'/('payload.log' if name=='logs/payload.log' else name);raw=b''.join(chunks)
                    if target.exists():assert target.read_bytes()==raw
                    else:durable_bytes(target,raw)
                    break
        for name,row in stream.request('archive_final').items():
            durable_bytes(source/'remote-final-logs'/name,base64.b64decode(row['base64'],validate=True),row['sha256'])
        existing={r['sha256']:{'archive_root':ROOT/r['archive_root'],'ack':r['ack']} for r in cfg.get('local_archive_sources',[])}
        for p in (source/'online-archive'/rid/'acks').glob('*.json'):
            row=read_json(p);existing[row['sha256']]={'archive_root':source/'online-archive','ack':row}
        pending=stream.request('archive_pending',{'limit':128});atomic_json(output/'MISSING_OBJECTS.json',pending)
        for row in pending['objects']:
            if row['bytes']<8*2**20 or row['sha256'] in existing:continue
            target=output/('original-'+row['sha256']+'.bin')
            command=[shutil.which('scp') or 'scp','-C','-l','32768','-i',cfg['identity_file'],'-P',str(cfg['port']),
                '-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10',
                cfg['user']+'@'+cfg['host']+':'+cfg['server_project_root']+'/jobs/'+rid+'/'+row['object'],str(target)]
            z=subprocess.run(command,capture_output=True,timeout=min(600,max(1,deadline-time.time()-90)))
            assert z.returncode==0,z.stderr.decode(errors='replace')[-1500:]
            assert target.stat().st_size==row['bytes'] and sha256(target)==row['sha256'];existing[row['sha256']]=target
        while True:
            drained=drain_available(stream,source/'online-archive',rid,lease['lease_epoch'],existing,
                progress=lambda row,done:atomic_json(output/'progress.json',{'at':utcnow(),'object':row['object'],'done':done,'total':row['bytes']}),storage_codec='gzip')
            if not drained['pending_objects']:break
        stream.request('close')
    finally:stream.close()
    metrics=read_json(source/'remote-results/trial-metrics.json');assert metrics['complete'] and metrics['scientific_decision_credit']==0
    assert not (source/'metrics.json').exists()
    metrics.update(remote_manifest_sha256=sha256(source/'remote-training-manifest.json'),final_service_identity=lease['identity'],
        promotion_eligible=False,controlled_outcome='server_completed_original_return_timeout_preserved',
        original_controller_wall_timeout_preserved=True,CPU_return_job=output.name)
    atomic_json(source/'metrics.json',metrics)
    proof={'at':utcnow(),'complete':True,'source_run_id':rid,'source_terminal':ref(terminal),'original_wall_timeout_preserved':True,
        'no_GPU_model_optimizer_or_sampling_executed':True,'all_missing_original_bytes_and_ACKs_completed':True,
        'original_runtime_unchanged':cfg['framework_v3_manifest'],'return_job':output.name}
    atomic_json(output/'metrics.json',proof);atomic_json(source/'CPU_RETURN_COMPLETED.json',{'return_metrics':ref(output/'metrics.json'),'return_run_id':output.name})
    from ptcg_lab.remote_lease import sync_remote_intent,validate_no_unreconciled_remote
    s=read_json(ROOT/'research/autonomy/state.json');sync_remote_intent(ROOT,s,rid);validate_no_unreconciled_remote(ROOT,s);atomic_json(ROOT/'research/autonomy/state.json',s)
    print(json.dumps(proof),flush=True)

if __name__=='__main__':main()
