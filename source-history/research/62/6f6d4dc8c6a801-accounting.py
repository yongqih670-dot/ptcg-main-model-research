from single_accounting import *
if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("--seal",action="store_true");a=p.parse_args();print(json.dumps(snapshot(a.seal)))
