"""Preserve the failed scope; prepare forward CPU-only continuation bytes."""
import pathlib,json,hashlib,ast
R=pathlib.Path(__file__).resolve().parents[1];D=R/'reports/remaining-CPU-draft';D.mkdir()
old=(R/'client.py').read_text(encoding='utf-8');text=old
text=text.replace('self.current=None;self.exported=0;self.rows=[];folder.mkdir(exist_ok=True)','self.current=None;self.exported=0;self.rows=[];self.stream=None;folder.mkdir(exist_ok=True)')
text=text.replace('if self.stream:self.stream.close();self.stream=None','stream=self.stream;self.stream=None\n  if stream:stream.close()')
text=text.replace("finally:timer.cancel();sink.close_partial()", """finally:
   timer.cancel()
   try:sink.close_partial()
   except BaseException as cleanup:
    save(folder/'CLEANUP_FAILURE.json',{'type':type(cleanup).__name__,'error':str(cleanup),'primary_error_retained':error is not None,'science_credit':0})
    if error is None:raise""")
text=text.replace("self.local_guard()\n  if self.sequence", """self.local_guard()
  if request.get('action') not in ('census','shard'):raise ValueError('CPU census/shard role only')
  if request['action']=='shard':
   validate_rows(request['rows'])
   if request['source'] not in self.specs or request['request_rows_sha256']!=digest(request['rows']) or type(request['shard_id']) is not int or request['shard_id']<0:raise ValueError('Exact fixed source/shard binding required')
   if not 0<request['work_bytes_upper']<=2**30 or sum(2*r['bytes']+64*2**10 for r in request['rows'])>request['work_bytes_upper'] or len(request['rows'])>1000:raise ValueError('Fixed shard read envelope')
   if len(request['known_hashes'])>50000 or any(not re.fullmatch('[0-9a-f]{64}',h) for h in request['known_hashes']):raise ValueError('Exact retained hash envelope')
  if self.sequence""")
text=text.replace("PARENT=ROOT.parent/'v13_20261108_full_B_lifecycle'", "PARENT=ROOT.parent/'v13_20261108_full_B_lifecycle'\nCOST_PARENT=ROOT.parent/'v14_20261108_bounded_archive_cpu_plan'")
text=text.replace("PARENT/'reports/FINAL_COST_LEDGER.json'", "COST_PARENT/'reports/FINAL_COST_LEDGER.json'")
text=text.replace("['cumulative_unaggregated_prior_and_v13_hours']", "['cumulative_unaggregated_prior_and_v14_hours']")
text=text.replace("'cumulative_unaggregated_prior_and_v14_hours':pending", "'cumulative_unaggregated_prior_and_v15_hours':pending")
text=text.replace("framework-v14-CPU-", "framework-v15-CPU-")
text=text.replace("'phase_CPU_max_seconds':3600", "'phase_CPU_max_seconds':2700")
text=text.replace("'preparation_allowance_seconds':180", "'preparation_allowance_seconds':60")
text=text.replace('elapsed=time.monotonic()-self.start+300', 'elapsed=time.monotonic()-self.start+180').replace('min(3600-elapsed,', 'min(2700-elapsed,')
text=text.replace('self.sequence>=20', 'self.sequence>=15')
text=text.replace('charged=elapsed+300', 'charged=elapsed+180')
text=text.replace("'preparation_upper_allowance_seconds':180", "'preparation_upper_allowance_seconds':60")
text=text.replace("'CPU_phase_seconds_max':3600", "'CPU_phase_seconds_max':2700")
text=text.replace('charged>3600', 'charged>2700')
ast.parse(text);(D/'client.py').write_text(text,encoding='utf-8')
for name in ['server_readonly.py','archive_protocol.py']:(D/name).write_bytes((R/name).read_bytes())
report={'status':'FORWARD_CPU_CLEANUP_REPAIR_DRAFT_NOT_ACTIVATED','original_client_sha256':hashlib.sha256((R/'client.py').read_bytes()).hexdigest(),'draft_client_sha256':hashlib.sha256(text.encode()).hexdigest(),'original_execution_source_unchanged':True,'cause':'Sink.stream initialized only after FILE, but CPU census has no FILE; unconditional finally cleanup then raised after native0/census PASS','changes':['Initialize empty sink stream','Idempotent close; clear owned stream before close','Preserve primary failure when cleanup itself fails; retain separate cleanup error','Validate CPU-only fixed source/shard roles before any subprocess','Proposed remaining-work CPU scope2700seconds/15jobs; failed507.297seconds stay in parent cost, original grouped3600seconds budget preserved'],'not_authorized_or_started':True,'new_GPU_jobs':0,'no_B4':True}
(D/'REPAIR_DIFF.json').open('x',encoding='utf-8').write(json.dumps(report,indent=2));print(json.dumps(report))
