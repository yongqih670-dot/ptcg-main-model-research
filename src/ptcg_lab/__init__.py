"""Public development package. Resolve unchanged modules from the December archive."""
from pathlib import Path

__path__.append(str(Path(__file__).resolve().parents[2] / "source" / "ptcg_lab"))
