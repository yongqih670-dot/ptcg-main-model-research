import pathlib,sys,json,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import finalize_archives as base
original=base.extended
canonical=ROOT/'reports/metadata-closure/objects'
recovered=ROOT/'reports/metadata-closure-after-maxstartups/objects'
def extended(path):
 return original(recovered if pathlib.Path(path)==canonical else path)
base.extended=extended
if __name__=='__main__':print(json.dumps(base.complete()))
