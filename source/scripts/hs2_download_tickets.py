"""Use the existing local Kaggle client; never print signed download URLs."""
from pathlib import Path
import hashlib,json,os,sys,time
from urllib.parse import urlparse,parse_qs
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow


def main():
    for key in list(os.environ):
        if key.lower() in ('http_proxy','https_proxy','all_proxy'):os.environ.pop(key)
    os.environ['NO_PROXY']='*';os.environ['no_proxy']='*'
    import requests
    old=requests.Session.__init__
    def direct(self,*a,**kw):old(self,*a,**kw);self.trust_env=False;self.proxies.clear()
    requests.Session.__init__=direct
    from kaggle.api.kaggle_api_extended import KaggleApi
    from kagglesdk.datasets.types.dataset_api_service import ApiDownloadDatasetRequest
    b=ROOT/'research/autonomy/activations/HS2-scale-prediction-20261116';packages=read_json(b/'OFFICIAL_PACKAGES_WITH_RAW_SIZES.json')['packages'];api=KaggleApi();api.authenticate();tickets={};began=time.perf_counter()
    with api.build_kaggle_client() as client:
        for package in packages:
            req=ApiDownloadDatasetRequest();req.owner_slug,req.dataset_slug=package['source'].split('/',1);req.dataset_version_number=1;req.raw=False
            with client.datasets.dataset_api_client.download_dataset(req) as response:
                response.raise_for_status();assert int(response.headers['Content-Length'])==package['bytes'];url=response.url;parsed=urlparse(url);assert parsed.hostname=='storage.googleapis.com' and parsed.scheme=='https'
                query=parse_qs(parsed.query);tickets[package['date']]={'url':url,'bytes':package['bytes'],'sha256':package['sha256'],'signed_date':query.get('X-Goog-Date',[None])[0],'valid_seconds':int(query.get('X-Goog-Expires',['0'])[0])}
    path=b/'PRIVATE_DOWNLOAD_TICKETS_001.json';atomic_json(path,{'at':utcnow(),'packages':tickets,'private_short_lived_archive_access_only':True})
    atomic_json(b/'DOWNLOAD_TICKETS_READY.json',{'at':utcnow(),'count':len(tickets),'payload_bytes':sum(p['bytes'] for p in packages),'minimum_valid_seconds':min(v['valid_seconds'] for v in tickets.values()),'direct_only':True,'URLs_or_credentials_not_logged':True,'CPU_job_wall_seconds':time.perf_counter()-began,'private_input_sha256':sha256(path)})
    print(json.dumps(read_json(b/'DOWNLOAD_TICKETS_READY.json')))


if __name__=='__main__':main()
