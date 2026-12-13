"""Inventory completed local delivery; preserve old manifests and large proofs."""
import hashlib,json,os,time
from pathlib import Path
HERE=Path(__file__).resolve().parent;V3=HERE.parents[1]
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(2**20),b''):h.update(block)
    return h.hexdigest()
def main():
    final=read(V3/'reports/FINAL.json')
    if final['status']!='local_engineering_complete_server_gate_pending':raise ValueError('Incomplete engineering delivery')
    before=HERE/'before/HANDOFF.md'
    if not before.exists():before.write_bytes((V3/'HANDOFF.md').read_bytes())
    (V3/'HANDOFF.md').write_text('# 本地 v3 对照交接\n\n四例冻结同量CPU工程对照与无损保留已完成。性能及资源门槛实际判定见REPORT.md和reports/PERFORMANCE.json。\n\n11月1日关机中断的未完成候选原现场、旧running收据、零更新两点复核及全部费用保留于resumptions/20261101T080300Z/；旧票据未延长。首个基线未重做。\n\n仅本地固定记录回放，科学新增量0、GPU用量0；未激活服务器候选，TR12/TR13/TR14/LM02结果和根policy/state不改写。后续不得凭本交接自动启动科学或服务器作业。\n',encoding='utf-8')
    files={};large=[]
    # Existing completed retained bundles already have independent whole-archive
    # verification and SHA receipts. Reuse them with explicit digest provenance.
    bundles={}
    for receipt in (V3/'retained').glob('*.json'):
        x=read(receipt)
        bundle=receipt.with_suffix('.tar.gz')
        if bundle.exists() and 'bundle_sha256' in x:
            if bundle.stat().st_size!=x['bundle_bytes'] or not x['full_archive_verified']:raise ValueError('Retained bundle identity mismatch')
            bundles[bundle.resolve()]=dict(bytes=x['bundle_bytes'],sha256=x['bundle_sha256'],digest_source=str(receipt.relative_to(V3)),verification='Reused completed independent full-archive proof; byte size rechecked')
    for p in sorted(V3.rglob('*')):
        if not p.is_file() or p.name.endswith('.partial') or '__pycache__' in p.parts:continue
        name=str(p.relative_to(V3)).replace('\\','/')
        if name in ('DELIVERY.json','controller.lock'):continue
        if p.resolve() in bundles:files[name]=bundles[p.resolve()];continue
        if p.stat().st_size>8*2**20:
            # Keep large original dependencies and interrupted raw files in
            # place. Do not label metadata-only inventory as a fresh hash.
            large.append(dict(path=name,bytes=p.stat().st_size,mtime_ns=p.stat().st_mtime_ns,sha256=None,verification='Preserved original file; referenced input/recovery proofs remain authoritative, no fresh whole-file checksum in this inventory'))
        else:files[name]=dict(bytes=p.stat().st_size,sha256=sha(p))
    value=dict(at=time.time(),scope='Completed Windows CPU fixed-input engineering comparison, descriptive local threshold only',files=files,large_preserved_files=large,large_inventory_is_not_a_new_integrity_certificate=True,all_completed_retained_bundle_digests_reused_with_provenance=True,original_delivery_preserved_in=str((HERE/'before/DELIVERY.json').relative_to(V3)),interrupted_attempt_preserved_in=str((HERE/'interrupted').relative_to(V3)),science_credit=0,GPU_hours=0,server_activation=False)
    tmp=V3/'DELIVERY.json.partial';tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,V3/'DELIVERY.json')
    print(json.dumps(dict(inventory_files=len(files),large_preserved_files=len(large),retained_bundles=len(bundles),server_activation=False)))
if __name__=='__main__':main()
