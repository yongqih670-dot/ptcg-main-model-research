"""Isolated official callable, with workspace-independent package reads."""
import contextlib
import json
import os
from pathlib import Path
import runpy
import sys
import time


def main():
    package=Path(sys.argv[1]).resolve()
    os.chdir(package)
    runtime=[package,Path(sys.prefix).resolve(),Path(sys.base_prefix).resolve()]
    if "SystemRoot" in os.environ:
        runtime.append(Path(os.environ["SystemRoot"]).resolve())

    def guard(event,args):
        if event.startswith("socket.") or event in ("subprocess.Popen","os.system","os.spawn"):
            raise PermissionError("The packaged evaluation policy cannot use the network or launch processes")
        if event=="open" and not isinstance(args[0],int):
            name=Path(os.fsdecode(args[0])).resolve()
            if not any(name.is_relative_to(base) for base in runtime):
                raise PermissionError(f"Entry attempted to open an external asset: {name}")

    with contextlib.redirect_stdout(sys.stderr):
        import torch
        torch.set_num_threads(1)
        sys.addaudithook(guard)
        namespace=runpy.run_path(str(package/"main.py"),run_name="submission_entry")
        choose=namespace["agent"]
    print(json.dumps({"ready":True}),flush=True)
    for line in sys.stdin:
        value=json.loads(line)
        if value.get("stop"):
            break
        started=time.process_time()
        with contextlib.redirect_stdout(sys.stderr):
            result=choose(value["observation"])
        print(json.dumps({"action":result,"CPU_seconds":time.process_time()-started}),flush=True)


if __name__=="__main__":
    main()
