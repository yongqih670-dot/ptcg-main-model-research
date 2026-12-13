"""Bound local pre-delivery preparation and the original whole GPU wrapper."""
import pathlib,subprocess,time
def launch(command,folder,request_present,startup_seconds=210,whole_seconds=10260):
 started=time.monotonic()
 with (folder/'GPU_WRAPPER.stdout').open('xb') as out,(folder/'GPU_WRAPPER.stderr').open('xb') as err:
  child=subprocess.Popen(command,stdout=out,stderr=err)
  try:
   while child.poll() is None:
    elapsed=time.monotonic()-started
    if elapsed>whole_seconds or elapsed>startup_seconds and not request_present():
     child.kill();child.wait(timeout=10)
     raise subprocess.TimeoutExpired(command,whole_seconds if elapsed>whole_seconds else startup_seconds)
    time.sleep(min(.1,max(.001,whole_seconds-elapsed)))
   return subprocess.CompletedProcess(command,child.returncode,(folder/'GPU_WRAPPER.stdout').read_bytes().decode('utf-8',errors='replace'),(folder/'GPU_WRAPPER.stderr').read_bytes().decode('utf-8',errors='replace'))
  finally:
   if child.poll() is None:child.kill();child.wait(timeout=10)
