"""Bounded inverse for CPU-only original-file metadata bundles."""
import argparse,hashlib,json,os,re,struct,sys,time
from pathlib import Path,PurePosixPath
import psutil
from performance import ROOT,read_job_report,read,sha
from archive_index import existing_sources,extended

def original_sources():
    result=existing_sources()
    for path in extended(ROOT/'reports/bundled-originals').glob('*.bin'):
        if path.is_symlink() or not re.fullmatch('[0-9a-f]{64}',path.stem):raise ValueError('Invalid retained original metadata file')
        result[path.stem]=path
    return result

def decode_bundle(blob,rows):
    """Reject omitted, overlapping, truncated or changed original segments."""
    if not 0<len(blob)<=4*2**20:raise ValueError('Bounded original bundle size differs')
    segments={};result={}
    for row in rows:
        offset=row['bundle_offset'];size=row['bytes'];digest=row['sha256']
        if type(offset) is not int or type(size) is not int or offset<8 or not 0<=size<=2**20 or offset+size>len(blob) or not re.fullmatch('[0-9a-f]{64}',digest):raise ValueError('Original segment bound differs')
        if struct.unpack('<Q',blob[offset-8:offset])[0]!=size:raise ValueError('Original segment length header differs')
        data=blob[offset:offset+size]
        if hashlib.sha256(data).hexdigest()!=digest:raise ValueError('Original segment SHA differs')
        old=segments.setdefault(offset,(size,digest))
        if old!=(size,digest):raise ValueError('Conflicting original segment aliases')
        if digest in result and result[digest]!=data:raise ValueError('Conflicting original bytes')
        result[digest]=data
    cursor=0
    for offset,(size,digest) in sorted(segments.items()):
        if offset!=cursor+8:raise ValueError('Unreferenced or overlapping original bundle bytes')
        cursor=offset+size
    if cursor!=len(blob):raise ValueError('Unreferenced original bundle tail')
    return result

def materialize(folder):
    folder=Path(folder);started=time.monotonic();proc=psutil.Process();minimum=psutil.virtual_memory().available;peak=0
    def guard():
        nonlocal minimum,peak
        minimum=min(minimum,psutil.virtual_memory().available);peak=max(peak,proc.memory_info().rss)
        if time.monotonic()-started>1800 or minimum<8*2**30 or peak>512*2**20:raise RuntimeError('Bounded local original-bundle audit reserve')
    report=read_job_report(folder);summary=report.get('summary',{})
    if report['returncode']!=0 or report['terminal']['MainPID']!='0' or summary.get('status')!='PASS' or 'catalog_reference' not in summary:raise ValueError('Actual terminal CPU archival PASS required')
    index=original_sources();ref=summary['catalog_reference'];source=index[ref['sha256']]
    if ref['bytes']>16*2**20 or not isinstance(source,dict) or source['ack']['bytes']!=ref['bytes']:raise ValueError('Bounded full-ACK catalog missing')
    sys.path.insert(0,str(ROOT.parents[4]));from ptcg_lab.archive_compressed import verify_archive
    guard();catalog=json.loads(verify_archive(source['archive_root'],source['ack'],collect=True))
    if catalog.get('schema') not in (1,2) or catalog['source_case']!=summary['archived_source_case'] or not catalog['all_original_server_bytes_freshly_hashed'] or catalog['originals_evicted']!=0:raise ValueError('Complete original catalog identity differs')
    request=read(folder/'ARCHIVE_REQUEST.json')
    if catalog['source_case']!=request['case'] or catalog['original_source_manifest_sha256']!=request['manifest_sha256']:raise ValueError('Original source ticket manifest differs')
    rows=catalog['files'];names=set();groups={};references={}
    if summary['all_original_file_count']!=len(rows) or summary['all_original_bytes']!=sum(row['bytes'] for row in rows):raise ValueError('Original file count/bytes differ')
    for row in rows:
        path=PurePosixPath(row['path'])
        if path.is_absolute() or '..' in path.parts or str(path) in names or row['full_server_hash_verified'] is not True:raise ValueError('Original catalog paths/hashes differ')
        names.add(str(path))
        if type(row['bytes']) is not int or not 0<=row['bytes']<=128*2**20 or not re.fullmatch('[0-9a-f]{64}',row['sha256']):raise ValueError('Original file size/SHA envelope differs')
        if 'bundle_reference' in row:
            b=row['bundle_reference'];digest=b['sha256']
            if digest in references and references[digest]!=b:raise ValueError('Conflicting original bundle reference')
            references[digest]=b;groups.setdefault(digest,[]).append(row)
    if catalog.get('schema')==2 and {b['sha256']:b for b in catalog['small_original_bundles']}!=references:raise ValueError('Unreferenced or missing original bundle')
    store=extended(ROOT/'reports/bundled-originals');store.mkdir(exist_ok=True);new=0;restored={}
    for digest,b in references.items():
        guard();source=index[digest]
        if b['bytes']>4*2**20 or not isinstance(source,dict) or source['ack']['bytes']!=b['bytes']:raise ValueError('Original bundle full ACK differs')
        blob=verify_archive(source['archive_root'],source['ack'],collect=True)
        for original,data in decode_bundle(blob,groups[digest]).items():
            path=store/(original+'.bin')
            if path.exists():
                if path.is_symlink() or path.stat().st_size!=len(data) or sha(path)!=original:raise ValueError('Retained original metadata changed')
            else:
                with path.open('xb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
                new+=1
            index[original]=path;restored[original]=len(data)
    missing=[row['path'] for row in rows if row['sha256'] not in index or (index[row['sha256']]['ack']['bytes'] if isinstance(index[row['sha256']],dict) else index[row['sha256']].stat().st_size)!=row['bytes']]
    if missing:raise ValueError('Some exact original files are not locally resolvable: '+str(missing[:8]))
    guard();result={'status':'PASS','source_case':catalog['source_case'],'archive_case':report['ticket']['case'],'catalog_sha256':ref['sha256'],'catalog_schema':catalog['schema'],'all_original_files':len(rows),'all_original_bytes':sum(row['bytes'] for row in rows),'all_catalog_originals_locally_resolvable':True,'all_bundled_originals_fresh_local_SHA_verified':True,'bundles':len(references),'bundled_unique_originals':len(restored),'new_local_originals':new,'source_originals_evicted':0,'source_sha256':sha(Path(__file__)),'peak_RSS_bytes':peak,'minimum_host_available_bytes':minimum,'actual_wall_seconds':time.monotonic()-started,'science_credit':0}
    number=1
    while (folder/f'bundle-materialization-{number:03d}.json').exists():number+=1
    with (folder/f'bundle-materialization-{number:03d}.json').open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--archive-case',required=True);args=parser.parse_args()
    if not re.fullmatch('framework-v10-[0-9TZ]+-[0-9a-f]{10}',args.archive_case):raise ValueError('Exact owned archival case required')
    print(json.dumps(materialize(ROOT/'reports'/('job-'+args.archive_case))))
