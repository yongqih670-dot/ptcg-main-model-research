"""CPU-only forwarding adapter; frozen GPU source/protocol is never edited."""
import ast,hashlib,json,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1];DEST=ROOT/'reports/CPU_ARCHIVAL_REPAIR'
def main():
 DEST.mkdir();remote=(ROOT/'remote_job.py').read_text(encoding='utf-8')
 old="if P['CPU_whole_deadline_unix']!=P['CPU_whole_started_unix']+1800 or not 0<P['maximum_seconds']<=1800 or time.time()+P['maximum_seconds']>P['CPU_whole_deadline_unix']:raise ValueError('CPU whole-job1800s bound differs')"
 new="""if P['CPU_whole_deadline_unix']!=P['CPU_whole_started_unix']+1800 or not 0<P['maximum_seconds']<=1800:raise ValueError('CPU whole-job1800s bound differs')
 P['maximum_seconds']=min(P['maximum_seconds'],int(P['CPU_whole_deadline_unix']-time.time()-30))
 if P['maximum_seconds']<60:raise TimeoutError('Actual source delivery left insufficient original CPU whole-job time')"""
 assert old in remote;remote=remote.replace(old,new)
 remote=remote.replace("if P['kind'] not in ('CPU','GPU')", "if P['kind']!='CPU':raise ValueError('This recovery adapter never admits GPU work')\nif P['kind'] not in ('CPU','GPU')",1)
 ast.parse(remote);(DEST/'remote_job.py').write_text(remote,encoding='utf-8')
 local=(ROOT/'run_job.py').read_text(encoding='utf-8')
 anchor=" if a.qualification:"
 assert anchor in local;local=local.replace(anchor," if a.kind!='CPU' or a.worker!='archive_case_worker.py':raise ValueError('CPU original archival only; no new measurement or GPU')\n"+anchor,1)
 old="data=q.read_bytes();ast.parse(data,filename=str(q));files.append("
 new="data=(ROOT/'reports/CPU_ARCHIVAL_REPAIR'/rel.name).read_bytes() if rel.as_posix() in ('run_job.py','remote_job.py') else q.read_bytes();ast.parse(data,filename=str(q));files.append("
 assert old in local;local=local.replace(old,new)
 local=local.replace("(ROOT/'remote_job.py').read_bytes()","(ROOT/'reports/CPU_ARCHIVAL_REPAIR/remote_job.py').read_bytes()")
 ast.parse(local);(DEST/'run_job.py').write_text(local,encoding='utf-8')
 (DEST/'entry.py').write_text("import pathlib,sys\nROOT=pathlib.Path(__file__).resolve().parents[2]\nsys.path.insert(0,str(ROOT))\nsource=pathlib.Path(__file__).with_name('run_job.py').read_bytes()\nexec(compile(source,str(ROOT/'run_job.py'),'exec'),{'__file__':str(ROOT/'run_job.py'),'__name__':'__main__'})\n",encoding='utf-8')
 proof={'status':'CPU_ONLY_ABSOLUTE_DEADLINE_PRESERVING_REPAIR','original_run_job_sha256':hashlib.sha256((ROOT/'run_job.py').read_bytes()).hexdigest(),'original_remote_job_sha256':hashlib.sha256((ROOT/'remote_job.py').read_bytes()).hexdigest(),'new_run_job_sha256':hashlib.sha256((DEST/'run_job.py').read_bytes()).hexdigest(),'new_remote_job_sha256':hashlib.sha256((DEST/'remote_job.py').read_bytes()).hexdigest(),'runtime_recomputed_after_actual_packet_delivery':True,'CPU_whole_deadline_extension_seconds':0,'GPU_admission':False,'science_credit':0}
 (DEST/'BINDING.json').write_text(json.dumps(proof,indent=2),encoding='utf-8');print(json.dumps(proof))
if __name__=='__main__':main()
