import json,os,pathlib,sys
R=pathlib.Path(__file__).resolve().parent;sys.path.insert(0,str(R))
from monitor_session import run_session
def main():
    ticket=json.loads((R.parent/'ticket-GPU.json').read_text())
    assert ticket['science_credit']==0 and ticket['attempt']==1 and ticket['kind']=='GPU'
    assert ticket['GPU_index']==4 and ticket['GPU_uuid']=='GPU-00000000-0000-0000-0000-12b9377cbe7e'
    assert os.environ.get('CUDA_VISIBLE_DEVICES')=='4'
    result=run_session([sys.executable,'-I','-B',str(R/'gpu_load.py')],R/'GPU-monitor',ticket['unit'],1100)
    print(json.dumps({k:v for k,v in result.items() if k not in ('samples','unknown_intervals')}),flush=True)
    sys.exit(result['status']!='PASS')
if __name__=='__main__':main()
