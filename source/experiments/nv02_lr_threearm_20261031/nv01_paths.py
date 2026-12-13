"""Shared paths for NV02 tooling."""
from pathlib import Path
NV02=Path(__file__).resolve().parent
PROJECT=NV02.parents[1]
NV01=PROJECT/'experiments'/'nv01_m1_overnight_20261031'
NV01_RUNS=NV01/'runs'
