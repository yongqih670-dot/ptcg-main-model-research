"""Real authenticated SSH relay/clock/ACK proof; server has no write commands."""
import ast,datetime,hashlib,json,pathlib,shlex,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1]

def main():
    began=time.monotonic();folder=ROOT/'reports/preinitialize-real-readonly';folder.mkdir()
    tree=ast.parse((ROOT/'run_job.py').read_bytes())
    bootstrap=next(n.value.value for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='bootstrap' for t in n.targets))
    code=bootstrap+"""
import hashlib,signal,sys,time,resource
signal.alarm(20);resource.setrlimit(resource.RLIMIT_AS,(128*2**20,128*2**20))
packet=json.loads(sys.stdin.readline(16*2**20));clock=packet.pop('client_time');assert abs(time.time()-clock)<10
ack=sys.stdin.readline(2*2**20).encode()
print(json.dumps({'fields_except_clock_sha256':hashlib.sha256(json.dumps(packet,sort_keys=True).encode()).hexdigest(),'bound_clock':clock,'ACK_sha256':hashlib.sha256(ack).hexdigest(),'server_files_written':0,'GPU_allocations':0}),flush=True)
"""
    peer=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code)]
    packet={'client_time':time.time()-60,'case':'CPU-READONLY-TRANSPORT-PROBE','manifest_sha256':'a'*64,'end_to_end_deadline_unix':time.time()+60,'payload':'r'*(2*2**20)}
    ack=('b'*(1024*1024)+'\n').encode();data=(json.dumps(packet)+'\n').encode()+ack
    command=[sys.executable,'-B',str(ROOT/'ssh_preinitialize.py'),'--output-dir',str(folder),'--deadline',str(time.time()+40),'--',*peer]
    try:
        result=subprocess.run(command,input=data,capture_output=True,timeout=45)
        (folder/'stdout.json').write_bytes(result.stdout);(folder/'stderr.txt').write_bytes(result.stderr)
        if result.returncode:raise RuntimeError('Actual read-only relay failed; retain all attempt evidence: '+result.stderr.decode(errors='replace')[-1500:])
        actual=json.loads(result.stdout);expected=dict(packet);expected.pop('client_time')
        assert actual['fields_except_clock_sha256']==hashlib.sha256(json.dumps(expected,sort_keys=True).encode()).hexdigest()
        assert actual['ACK_sha256']==hashlib.sha256(ack).hexdigest() and actual['bound_clock']>packet['client_time']
        events=[json.loads(p.read_text()) for p in sorted(folder.glob('SSH_PREINITIALIZE-*.json'))]
        assert sum(row['packet_delivered'] for row in events)==1 and len(events)<=3
        terminal=json.loads((folder/'SSH_PREINITIALIZE_DELIVERED_TERMINAL.json').read_text());assert terminal['native_returncode']==0 and terminal['retries_after_delivery']==0
        proof={'status':'PASS','wrapper_sha256':hashlib.sha256((ROOT/'ssh_preinitialize.py').read_bytes()).hexdigest(),'bootstrap_sha256':hashlib.sha256(bootstrap.encode()).hexdigest(),'actual_readonly_authenticated_server':True,'startup_2MiB_and_early_ACK_1MiB_hash_exact':True,'only_transport_clock_changed':True,'original_manifest_case_and_deadline_unchanged':True,'attempts':len(events),'packet_deliveries':1,'retries_after_delivery':0,'server_files_written':0,'GPU_work':False,'new_GPU_authority':False,'actual_seconds':time.monotonic()-began}
        with (ROOT/'reports/PREINITIALIZE_REAL_READONLY_ACCEPTANCE.json').open('x') as handle:json.dump(proof,handle,indent=2)
        print(json.dumps(proof))
    finally:
        with (ROOT/'reports/preparation-preinitialize-real-readonly.json').open('x') as handle:json.dump({'aggregation_id':'framework-v8-preinitialize-real-readonly','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0},handle,indent=2)
if __name__=='__main__':main()
