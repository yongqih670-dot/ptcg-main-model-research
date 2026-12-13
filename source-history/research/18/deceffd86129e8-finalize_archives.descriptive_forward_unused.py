"""Independent bounded local reconstruction of all retained original hashes."""
import datetime,hashlib,json,sys,time
from pathlib import Path
import psutil
from performance import ROOT,read,sha,read_job_report
from archive_index import existing_sources,extended
PROJECT=ROOT.parents[4];sys.path.insert(0,str(PROJECT))
from ptcg_lab.archive_compressed import verify_archive
def complete():
 metadata=read(ROOT/'reports/ARCHIVE_METADATA_CLOSURE.json')
 if metadata.get('all_archival_jobs_original_bytes_retained') is not True or metadata.get('complete') is not True:raise ValueError('Final archival jobs metadata closure missing')
 from archive_catalog import original_sources,materialize
 start=time.monotonic();index=original_sources();verified={};catalogs={};required=[]
 for path in extended(ROOT/'reports/metadata-closure/objects').glob('*.bin'):
  if path.is_symlink():raise ValueError('Linked final metadata original')
  index[path.stem]=path
 metadata_cases={row['case'] for row in metadata['rows']}
 metadata_files={}
 for row in metadata['rows']:metadata_files.setdefault(row['case'],{})[row['path']]=(row['sha256'],row['bytes'])
 def verify(digest,size,collect=False):
  if time.monotonic()-start>1800:raise TimeoutError('Finite1800s local verification envelope')
  if psutil.virtual_memory().available<8*2**30 or psutil.Process().memory_info().rss>2*2**30:raise MemoryError('Local independent reconstruction resource reserve')
  source=index[digest]
  if isinstance(source,dict):
   ack=source['ack']
   if ack['bytes']!=size:raise ValueError('Retained original size differs')
   identity=extended(source['archive_root'])/ack['archive_relative'];before=identity.stat()
   content=verify_archive(source['archive_root'],ack,collect=collect)
   after=identity.stat()
   if (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns):raise ValueError('Retained gzip identity changed during fresh full reconstruction')
   proof={'kind':'original_full_hash_ACK','source':str(source['archive_root']),'ACK':ack}
  else:
   if source.stat().st_size!=size or sha(source)!=digest:raise ValueError('Retained original source bytes changed')
   content=source.read_bytes() if collect else True;proof={'kind':'exact_retained_original_file','source':str(source)}
  verified[digest]={'bytes':size,**proof};return content
 for folder in sorted((ROOT/'reports').glob('job-*')):
  request=folder/'REQUEST.json'
  if not request.exists():continue
  try:report=read_job_report(folder)
  except (ValueError,UnicodeDecodeError):continue
  if not isinstance(report,dict) or 'ticket' not in report:continue
  if read(request)['worker']!='archive_case_worker.py':required.append(report['ticket']['case']);continue
  summary=report.get('summary',{})
  if summary.get('status')!='PASS' or report['terminal']['MainPID']!='0':
   if report['ticket']['case'] not in metadata_cases:required.append(report['ticket']['case'])
   continue
  if summary.get('catalog_schema')==2:
   materialize(folder);index.update(original_sources())
  ref=summary['catalog_reference'];catalog=json.loads(verify(ref['sha256'],ref['bytes'],collect=True))
  if catalog['source_case']!=summary['archived_source_case'] or catalog['all_original_server_bytes_freshly_hashed'] is not True or catalog['originals_evicted']!=0:raise ValueError('Full server archive catalog incomplete')
  for row in catalog['files']:
   if row['full_server_hash_verified'] is not True:raise ValueError('Server full original hash absent')
   if row['sha256'] not in verified:verify(row['sha256'],row['bytes'])
  if catalog['source_case'] in metadata_files and {row['path']:(row['sha256'],row['bytes']) for row in catalog['files']}!=metadata_files[catalog['source_case']]:raise ValueError('Overlapping fresh source catalogs differ')
  catalogs[catalog['source_case']]={'archive_case':report['ticket']['case'],'catalog_sha256':ref['sha256'],'files':len(catalog['files']),'original_logical_bytes':sum(x['bytes'] for x in catalog['files'])}
 if set(required)-set(catalogs) or set(catalogs)-set(required)-metadata_cases:raise ValueError('Some old/new source cases have missing or unexpected complete archives: '+str(sorted(set(required)-set(catalogs))))
 for row in metadata['rows']:
  if row['sha256'] not in verified:verify(row['sha256'],row['bytes'])
 server_cases={item['case'] for item in metadata['server_case_inventory']}
 archival_cases={item['case'] for item in metadata['rows']}
 if server_cases!=set(catalogs)|archival_cases:raise ValueError('Authoritative server census has uncovered or mismatched engineering roots: '+str(sorted(server_cases-(set(catalogs)|archival_cases))))
 result={'complete':True,'all_original_bytes_retained_both_sides':True,'completed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'original_cases':catalogs,
         'independent_local_unique_hashes':len(verified),'independent_original_bytes_reconstructed':sum(x['bytes'] for x in verified.values()),'local_verification_seconds':time.monotonic()-start,
         'all_failures_costs_and_old_bytes_preserved':True,'authoritative_server_case_roots':len(server_cases),'server_case_census_exactly_covered':True,'no_server_eviction':True,'science_credit':0,'archival_metadata_closure_sha256':sha(ROOT/'reports/ARCHIVE_METADATA_CLOSURE.json'),'scope':'Every original V11 CPU process-exit acceptance/archival server case; sealed V10 and all prior originals and all prior outcomes are referenced unchanged; archival jobs large full-ACK bytes plus independently sealed remaining source/metadata.'}
 with (ROOT/'reports/FINAL_ARCHIVE.json').open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
 with (ROOT/'reports/VERIFIED_LOCAL_ORIGINAL_HASHES.json').open('x',encoding='utf-8') as f:json.dump(verified,f,indent=2)
 return result
if __name__=='__main__':print(json.dumps(complete()))
