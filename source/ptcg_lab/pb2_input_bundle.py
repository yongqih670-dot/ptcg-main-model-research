"""Exact-byte input shards: avoid thousands of independent network RPCs."""
from pathlib import Path
import hashlib,json,os,re,tarfile,uuid

SHARD_BYTES=64*2**20
def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        while block:=f.read(2**20):h.update(block)
    return h.hexdigest()

def build(originals,folder):
    folder=Path(folder);folder.mkdir(exist_ok=False);groups=[];current=[];size=0
    for sha,path in sorted(originals.items()):
        path=Path(path);length=path.stat().st_size
        if length>=128*2**20 or digest(path)!=sha:raise ValueError('Bound original input changed or exceeds its original blob limit')
        if current and size+length+1024>SHARD_BYTES:groups.append(current);current=[];size=0
        current.append((sha,path,length));size+=length+1024
    if current:groups.append(current)
    shards=[];files=[]
    for index,rows in enumerate(groups):
        path=folder/('inputs-%03d.tar'%index)
        with tarfile.open(path,'w',format=tarfile.USTAR_FORMAT) as archive:
            for sha,source,length in rows:
                info=tarfile.TarInfo(sha+'.blob');info.size=length;info.mode=0o600;info.mtime=0;info.uid=info.gid=0
                with source.open('rb') as stream:archive.addfile(info,stream)
                files.append({'file':sha+'.blob','sha256':sha,'bytes':length,'expanded_bytes':0})
        with path.open('r+b') as stream:os.fsync(stream.fileno())
        sha=digest(path);shards.append({'file':sha+'.blob','sha256':sha,'bytes':path.stat().st_size,'expanded_bytes':0,'local_path':str(path)})
    return {'schema':1,'original_files':files,'shards':shards,'total_original_bytes':sum(x['bytes'] for x in files)}

def install(stage,spec,marker):
    """Only regular content-addressed members; verify every original full SHA."""
    stage=Path(stage);marker=Path(marker)
    bound=hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if marker.exists():
        previous=json.loads(marker.read_text())
        if previous.get('bundle_spec_sha256')!=bound or not previous.get('complete'):raise ValueError('Input-bundle materialization identity differs')
        return previous
    expected={x['file']:x for x in spec['original_files']}
    if len(expected)!=len(spec['original_files']) or len(expected)>10000 or sum(x['bytes'] for x in expected.values())>2*2**30:
        raise ValueError('Declared input bundle exceeds its bounded original set')
    for name,x in expected.items():
        if not re.fullmatch('[0-9a-f]{64}\\.blob',name) or name!=x['sha256']+'.blob' or not 0<=x['bytes']<128*2**20:raise ValueError('Unsafe or oversized original bundle member')
    seen=set()
    for shard in spec['shards']:
        path=stage/shard['file']
        if path.is_symlink() or path.stat().st_size!=shard['bytes'] or digest(path)!=shard['sha256']:raise ValueError('Original input shard differs')
        with tarfile.open(path,'r:') as archive:
            for member in archive:
                if not member.isfile() or member.name not in expected or member.name in seen or member.size!=expected[member.name]['bytes']:
                    raise ValueError('Unexpected type, name, duplicate or length in input bundle')
                seen.add(member.name);target=stage/member.name
                if target.exists():
                    if target.is_symlink() or target.stat().st_size!=member.size or digest(target)!=expected[member.name]['sha256']:raise ValueError('Never replace a different original staged object')
                    continue
                temp=stage/('.bundle-'+uuid.uuid4().hex+'.partial');h=hashlib.sha256();written=0
                try:
                    with archive.extractfile(member) as source,temp.open('xb') as out:
                        while block:=source.read(2**20):out.write(block);h.update(block);written+=len(block)
                        out.flush();os.fsync(out.fileno())
                    if written!=member.size or h.hexdigest()!=expected[member.name]['sha256']:raise ValueError('Original staged input full SHA differs')
                    os.replace(temp,target)
                finally:
                    if temp.exists():temp.unlink()
    if seen!=set(expected):raise ValueError('A declared original input is missing from the complete bundle')
    result={'complete':True,'bundle_spec_sha256':bound,'original_files':len(expected),'shards':len(spec['shards']),
        'all_original_bytes_and_full_SHA256_verified':True,'no_model_optimizer_or_RNG_operations':True}
    with marker.open('x') as out:json.dump(result,out);out.flush();os.fsync(out.fileno())
    return result
