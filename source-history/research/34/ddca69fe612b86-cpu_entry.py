import pathlib,subprocess,sys
R=pathlib.Path(__file__).resolve().parent
def main():
    # One actual Linux fault suite, then 300 fresh complete idle inventories.
    with (R/'linux-tests.stdout').open('xb') as out,(R/'linux-tests.stderr').open('xb') as err:
        p=subprocess.run([sys.executable,'-I','-B',str(R/'test_window.py')],stdout=out,stderr=err,timeout=90)
    if p.returncode:raise SystemExit(p.returncode)
    raise SystemExit(subprocess.run([sys.executable,'-I','-B',str(R/'preflight.py')],timeout=380).returncode)
if __name__=='__main__':main()
