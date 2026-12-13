from common import *
import ast
def extract(path,names):
    source=path.read_text(encoding='utf-8');tree=ast.parse(source)
    return '\n\n'.join(ast.get_source_segment(source,n) for n in tree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name in names)
def main():
    older=ORIGINAL.parent/'v17_20261109_monitor_window_repair/audit_originals.py'
    classes=extract(ORIGINAL/'independent_audit.py',{'Object','View'});replay=extract(older,{'replay'})
    helpers="import hashlib,json,pathlib,gzip,io,xml.etree.ElementTree as ET\ndef read(p):return json.loads(p.read_text(encoding='utf-8'))\ndef sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()\n"
    (R/'replay_impl.py').write_text(helpers+classes+'\n\n'+replay+'\n',encoding='utf-8')
    save(R/'reports/INDEPENDENT_REPLAY_SOURCE.json',{'original_replay_source':str(older),'original_replay_source_sha256':sha(older),'view_source_sha256':sha(ORIGINAL/'independent_audit.py'),
      'extracted_replay_sha256':sha(R/'replay_impl.py'),'candidate_capture_metrics_session_code_imported':False,'original2s_5s_99pct_rules_unchanged':True})
if __name__=='__main__':main()
