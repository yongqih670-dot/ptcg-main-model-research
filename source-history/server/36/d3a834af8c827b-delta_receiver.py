"""Local fixture imports the same shipped inverse implementation."""
import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location('_v4_shipped_wire_inverse',Path(__file__).resolve().parent/'candidate/ptcg_lab/tr17_delta_receiver.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
reconstruct=module.reconstruct
