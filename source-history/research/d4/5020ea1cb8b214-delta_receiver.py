"""Local fixture imports the same shipped inverse implementation."""
import importlib,sys,types
from pathlib import Path
name='_v4_shipped_wire_package'
package=types.ModuleType(name);package.__path__=[str(Path(__file__).resolve().parent/'candidate/ptcg_lab')];sys.modules[name]=package
module=importlib.import_module(name+'.tr17_delta_receiver')
reconstruct=module.reconstruct
