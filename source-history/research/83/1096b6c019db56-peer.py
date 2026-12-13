
import hashlib,json,pathlib,sys
folder=pathlib.Path(sys.argv[1]);mode=sys.argv[2];counter=folder/'peer-count';index=int(counter.read_text())+1 if counter.exists() else 1;counter.write_text(str(index))
if mode=='always-block' or mode=='block-twice' and index<3:
 print('Exceeded MaxStartups\nConnection closed',file=sys.stderr);raise SystemExit(255)
if mode=='bad-marker':print('WRONG',flush=True);sys.stdin.readline();raise SystemExit(0)
print('PTCG_V12_READONLY_AUTHENTICATED_READY',flush=True)
packet=json.loads(sys.stdin.readline(16*2**20));(folder/('delivered-'+str(index))).write_text(packet['case'])
if mode=='fail-after-delivery':raise SystemExit(255)
ack=sys.stdin.readline(2*2**20).encode();clock=packet.pop('client_time')
print(json.dumps({'fields_except_clock_sha256':hashlib.sha256(json.dumps(packet,sort_keys=True).encode()).hexdigest(),'bound_clock':clock,'ACK_sha256':hashlib.sha256(ack).hexdigest()}),flush=True)
