"""Correct descriptive revision text; the entire original verifier is intact."""
import hashlib,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
source=(ROOT/'finalize_archives.py').read_bytes()
old=b'Every original V8 CPU/measurement/archival server case; sealed V4/V5/V6/V7 originals and all prior outcomes are referenced unchanged; archival jobs large full-ACK bytes plus independently sealed remaining source/metadata.'
new=b'Every original V9 CPU zero-update repair/stress/archival server case; sealed V8 and all earlier failures, originals and costs remain unchanged; archival jobs large full-ACK bytes plus independently sealed source/metadata.'
assert source.count(old)==1
code=source.replace(old,new)
exec(compile(code,str(ROOT/'finalize_archives.py'),'exec'),{'__file__':str(ROOT/'finalize_archives.py'),'__name__':'__main__'})
