"""One finite serial original-source archival queue; never starts a GPU job."""
import argparse,datetime,json,subprocess,sys,time
from pathlib import Path
from performance import ROOT,read,read_job_report,sha,save_new
from archive_catalog import materialize

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--label',required=True);parser.add_argument('--yield-on-approved-benchmark',action='store_true');args=parser.parse_args()
    if not args.label.isdecimal():raise ValueError('Unique numeric archival queue label required')
    project=ROOT.parents[4]
    if (project/'research/autonomy/job.lock').exists():raise ValueError('Another controlled task is active')
    started=time.monotonic();maximum=4*3600;stage=0
    journal=ROOT/'reports'/('VERIFIED_FRAMEWORK_PROGRESS-source-archive-'+args.label+'.json')
    if journal.exists():raise ValueError('Never overwrite an old queue journal')
    def publish(phase,**fields):
        nonlocal stage
        value={'phase':phase,'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'elapsed_seconds':time.monotonic()-started,'maximum_seconds':maximum,'science_credit':0,**fields}
        save_new(ROOT/'reports'/f'source-archive-{args.label}-stage-{stage:03d}.json',value);stage+=1
        journal.write_text(json.dumps(value,indent=2),encoding='utf-8');print(json.dumps(value),flush=True)
    try:
        covered=set();targets=[]
        for folder in sorted((ROOT/'reports').glob('job-*')):
            if not (folder/'REQUEST.json').exists():continue
            request=read(folder/'REQUEST.json')
            try:report=read_job_report(folder)
            except (ValueError,UnicodeDecodeError):continue  # True prelaunch cases have no server root; final census checks this.
            if request['worker']=='archive_case_worker.py':
                if report['returncode']==0 and report.get('summary',{}).get('status')=='PASS':covered.add(report['summary']['archived_source_case'])
                continue  # Every terminal archival job is sealed by metadata closure, including failures.
            if report['terminal'].get('MainPID')!='0':raise ValueError('Original source is not terminal')
            source_path=None
            for name in ('stdout.json','terminal-report.json'):
                try:
                    if (folder/name).exists() and read(folder/name)==report:source_path=folder/name;break
                except (ValueError,UnicodeDecodeError):pass
            if source_path is None:raise ValueError('Original report byte source not found')
            targets.append({'case':report['ticket']['case'],'manifest_sha256':report['ticket']['manifest_sha256'],'report_file':source_path.name,'report_sha256':sha(source_path),'original_returncode':report['returncode']})
        targets=[row for row in targets if row['case'] not in covered]
        save_new(ROOT/'reports'/('SOURCE_ARCHIVE_TARGETS-'+args.label+'.json'),{'registered_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'fixed_targets':targets,'covered_sources':sorted(covered),'scope':'CPU only, original files retained, no failed outcome rewritten, no scientific work','ordinary_job_seconds':1800,'science_credit':0})
        publish('CPU_ORIGINAL_SOURCE_ARCHIVAL_QUEUE_STARTED',remaining=len(targets))
        for index,item in enumerate(targets):
            if args.yield_on_approved_benchmark and (ROOT/'FORWARD_BENCHMARK_AUTHORITY.json').exists() or (ROOT/'reports/ARCHIVAL_QUEUE_YIELD.json').exists():
                publish('ARCHIVAL_QUEUE_YIELDED_AT_CASE_BOUNDARY',remaining=len(targets)-index);return
            if time.monotonic()-started+2100>maximum:
                publish('FINITE_ARCHIVAL_QUEUE_WINDOW_COMPLETE',remaining=len(targets)-index);return
            publish('CPU_ORIGINAL_SOURCE_ARCHIVING',original_case=item['case'],original_returncode=item['original_returncode'],remaining=len(targets)-index)
            before=set((ROOT/'reports').glob('job-*'))
            command=[sys.executable,'-B',str(ROOT/'run_job.py'),'archive_case_worker.py','--kind','CPU','--seconds','1800','--reserve-gib','1','--cores','1','--interactive-archive','--archive-case',item['case']]
            with (ROOT/'reports'/f'source-archive-{args.label}-{index:03d}.stdout').open('x') as out,(ROOT/'reports'/f'source-archive-{args.label}-{index:03d}.stderr').open('x') as err:
                result=subprocess.run(command,stdout=out,stderr=err,timeout=2100)
            fresh=set((ROOT/'reports').glob('job-*'))-before
            if result.returncode or len(fresh)!=1:raise RuntimeError('Bounded original archive failed; retain it and stop for exact terminal review')
            folder=fresh.pop();audit_started=time.monotonic()
            try:proof=materialize(folder)
            finally:
                stamp=folder.name.removeprefix('job-')
                save_new(ROOT/'reports'/('preparation-original-inverse-'+stamp+'.json'),{'aggregation_id':'framework-v11-original-inverse-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-audit_started,'method':'Actual local original bundle inverse and SHA proof; remote job wall already billed, no queue idle wait added.','science_credit':0})
            publish('CPU_ORIGINAL_SOURCE_ARCHIVE_PASS',original_case=item['case'],archive_case=proof['archive_case'],original_files=proof['all_original_files'],original_bytes=proof['all_original_bytes'],remaining=len(targets)-index-1)
        publish('CURRENT_ORIGINAL_SOURCE_ARCHIVAL_QUEUE_COMPLETE',remaining=0,final_global_metadata_census_and_local_hashes_still_required=True)
    except BaseException as exc:
        publish('ARCHIVAL_QUEUE_STOPPED_PRESERVE_ALL_EVIDENCE',error_type=type(exc).__name__,error=str(exc));raise

if __name__=='__main__':main()
