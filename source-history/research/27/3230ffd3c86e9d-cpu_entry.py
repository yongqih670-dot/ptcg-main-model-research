import pathlib,subprocess,sys
R=pathlib.Path(__file__).resolve().parent
def main():
    for name in ['test_window.py','test_archive.py','test_storage.py']:
        with (R/(name+'.stdout')).open('xb') as out,(R/(name+'.stderr')).open('xb') as err:
            q=subprocess.run([sys.executable,'-I','-B',str(R/name)],stdout=out,stderr=err,timeout=90)
        if q.returncode:raise SystemExit(q.returncode)
    raise SystemExit(subprocess.run([sys.executable,'-I','-B',str(R/'preflight.py')],timeout=380).returncode)
if __name__=='__main__':main()
