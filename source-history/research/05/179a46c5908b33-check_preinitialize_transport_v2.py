"""Faults before/after packet delivery and a large bidirectional CPU fixture."""
import hashlib,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
FAKE=r'''
import hashlib,json,pathlib,sys
folder=pathlib.Path(sys.argv[1]);mode=sys.argv[2];counter=folder/'peer-count';index=int(counter.read_text())+1 if counter.exists() else 1;counter.write_text(str(index))
if mode=='always-block' or mode=='block-twice' and index<3:
 print('Exceeded MaxStartups\nConnection closed',file=sys.stderr);raise SystemExit(255)
if mode=='bad-marker':print('WRONG',flush=True);sys.stdin.readline();raise SystemExit(0)
print('PTCG_V8_READONLY_AUTHENTICATED_READY',flush=True)
packet=json.loads(sys.stdin.readline(16*2**20));(folder/('delivered-'+str(index))).write_text(packet['case'])
if mode=='fail-after-delivery':raise SystemExit(255)
ack=sys.stdin.readline(2*2**20).encode();clock=packet.pop('client_time')
print(json.dumps({'fields_except_clock_sha256':hashlib.sha256(json.dumps(packet,sort_keys=True).encode()).hexdigest(),'bound_clock':clock,'ACK_sha256':hashlib.sha256(ack).hexdigest()}),flush=True)
'''

def main():
    began=time.monotonic();folder=ROOT/'reports/preinitialize-CPU-fixtures-v2';folder.mkdir();peer=folder/'peer.py';peer.write_text(FAKE)
    packet={'client_time':time.time()-30,'case':'CPU-transport-fixture','manifest_sha256':'b'*64,'end_to_end_deadline_unix':time.time()+90,'payload':'q'*(12*2**20)}
    ack=('a'*(1024*1024)+'\n').encode();data=(json.dumps(packet)+'\n').encode()+ack;checks=[]
    def run(mode,deadline=None):
        target=folder/mode;target.mkdir()
        command=[sys.executable,'-B',str(ROOT/'ssh_preinitialize.py'),'--output-dir',str(target),'--deadline',str(time.time()+40 if deadline is None else deadline),'--',sys.executable,'-B',str(peer),str(target),mode]
        result=subprocess.run(command,input=data,capture_output=True,timeout=40)
        return target,result
    target,result=run('block-twice');assert result.returncode==0,result.stderr
    row=json.loads(result.stdout);expected=dict(packet);expected.pop('client_time')
    assert row['fields_except_clock_sha256']==hashlib.sha256(json.dumps(expected,sort_keys=True).encode()).hexdigest() and row['ACK_sha256']==hashlib.sha256(ack).hexdigest() and row['bound_clock']>packet['client_time'];checks.append('12MiB_packet_and_1MiB_early_ACK_relay_exact_except_transport_clock')
    events=[json.loads(p.read_text()) for p in sorted(target.glob('SSH_PREINITIALIZE-*.json'))]
    assert len(events)==3 and [e['packet_delivered'] for e in events]==[False,False,True] and len(list(target.glob('delivered-*')))==1;checks.append('two_MaxStartups_failures_then_one_single_delivery')
    target,result=run('fail-after-delivery');assert result.returncode==255 and len(list(target.glob('SSH_PREINITIALIZE-*.json')))==1 and len(list(target.glob('delivered-*')))==1;checks.append('no_retry_after_any_packet_delivery_even_exit255')
    target,result=run('always-block');assert result.returncode==255 and len(list(target.glob('SSH_PREINITIALIZE-*.json')))==3 and not list(target.glob('delivered-*'));checks.append('three_readonly_attempts_exhaust_without_remote_job_packet')
    target,result=run('bad-marker');assert result.returncode!=0 and len(list(target.glob('SSH_PREINITIALIZE-*.json')))==1 and not list(target.glob('delivered-*'));checks.append('unexpected_handshake_fails_without_retry_or_delivery')
    target,result=run('expired',deadline=time.time()-1);assert result.returncode!=0 and not (target/'peer-count').exists();checks.append('expired_original_deadline_never_starts_peer')
    receipt={'status':'PASS','checks':checks,'check_count':len(checks),'wrapper_sha256':hashlib.sha256((ROOT/'ssh_preinitialize.py').read_bytes()).hexdigest(),'all_case_ids_manifest_fields_original_deadlines_unchanged':True,'GPU_work':False,'new_GPU_authority':False,'actual_seconds':time.monotonic()-began}
    with (ROOT/'reports/PREINITIALIZE_CPU_ACCEPTANCE.json').open('x') as handle:json.dump(receipt,handle,indent=2)
    with (ROOT/'reports/preparation-preinitialize-CPU-acceptance.json').open('x') as handle:json.dump({'aggregation_id':'framework-v8-preinitialize-CPU-acceptance','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0},handle,indent=2)
    print(json.dumps(receipt))
if __name__=='__main__':main()
