"""Isolated deterministic FP32 diagnostic GEMM and capped owned-file IO; NO PPO."""
import json,os,pathlib,sys,time
R=pathlib.Path(__file__).resolve().parent
def main():
    assert os.environ.get('CUDA_VISIBLE_DEVICES')=='4'
    import torch
    torch.set_num_threads(1);torch.backends.cuda.matmul.allow_tf32=False
    torch.manual_seed(1709);torch.cuda.manual_seed_all(1709)
    a=torch.randn((4096,4096),device='cuda',dtype=torch.float32);b=torch.randn_like(a)
    c=a@b;torch.cuda.synchronize();reference=float(c[0,0].item())
    data=R/'diagnostic-input.bin'
    with data.open('xb') as f:f.write(bytes(4*2**20));f.flush();os.fsync(f.fileno())
    started=time.monotonic();iterations=reads=0;last=started
    print(json.dumps({'diagnostic_GPU_load_started':True,'pid':os.getpid(),'at_mono':started,'optimizer_steps':0,'dtype':'FP32','science_credit':0}),flush=True)
    while time.monotonic()-started<900:
        c=a@b;torch.cuda.synchronize();iterations+=1
        now=time.monotonic()
        if now-last>=1:
            with data.open('rb') as f:assert len(f.read(4*2**20))==4*2**20
            reads+=1;last=now
        if iterations%100==0:
            progress={'iterations':iterations,'elapsed_seconds':time.monotonic()-started,'read_bytes':reads*4*2**20,'optimizer_steps':0,'science_credit':0}
            temp=R/'diagnostic-progress.partial';temp.write_text(json.dumps(progress));os.replace(temp,R/'diagnostic-progress.json')
        time.sleep(.005)
    error=abs(float(c[0,0].item())-reference)
    result={'status':'PASS' if error==0 else 'FAIL','actual_kernel_iterations':iterations,'actual_load_seconds':time.monotonic()-started,'dtype':'FP32','TF32':False,'sample_repeat_abs_error':error,'peak_GPU_allocated_bytes':torch.cuda.max_memory_allocated(),'read_bytes':reads*4*2**20,'read_rate_cap_MiB_s':4,'optimizer_steps':0,'scientific_training':False,'model_state_read_or_written':False}
    (R/'gpu-load-result.json').write_text(json.dumps(result,indent=2));print(json.dumps(result),flush=True)
    sys.exit(error!=0)
if __name__=='__main__':main()
