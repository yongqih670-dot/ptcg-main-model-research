import sys,importlib,json
from pathlib import Path
p=Path(__file__).parent/"package"
sys.path.insert(0,str(p))
for name in ['pb1_server_worker', 'pb1_train', 'pb1_bc_train', 'pb1_prepare', 'pb1_cold_recovery', 'pb1_gpu_checks', 'pb1_bc_repeatability', 'pb1_clock_health', 'pb1_live_clock']:importlib.import_module("ptcg_lab."+name)
for name,value in list(sys.modules.items()):
 if name.startswith("ptcg_lab") and getattr(value,"__file__",None):assert Path(value.__file__).resolve().is_relative_to(p.resolve()),name
print(json.dumps({"isolated_runtime_imports":True,"model_or_optimizer_created":False,"GPU_calls":0}))
