"""Wire-aware bounded grouping; original source/RPC/Sink remain unchanged."""
from common import *
from archive_link import Archive
from archive_protocol import validate_rows,digest,complete
import math
def forecast(rows,known):
    work=sum(2*r['bytes']+64*2**10 for r in rows)
    wire=sum(r['gzip_wire_bytes_upper'] for r in rows if r['sha256'] not in known)
    return work,wire,math.ceil((work/(4*2**20)+wire/(128*2**10))*1.3+30)
def wire_plan(rows,known):
    validate_rows(rows);groups=[];current=[]
    for row in sorted(rows,key=lambda r:r['path']):
        work,wire,seconds=forecast([row],known)
        if work>128*2**20 or seconds>180:raise ValueError('One original cannot fit measured-wire/read+30pct archive bound')
        work,wire,seconds=forecast(current+[row],known)
        if current and (work>128*2**20 or seconds>180 or len(current)>=1000):groups.append(current);current=[]
        current.append(row)
    if current:groups.append(current)
    return [{'id':i,'rows':g,'sha256':digest(g),'work_bytes_upper':forecast(g,known)[0],'missing_wire_upper_bytes':forecast(g,known)[1],'whole_seconds_forecast_with30pct':forecast(g,known)[2]} for i,g in enumerate(groups)]
class FinalArchive(Archive):
    def run(self):
        initial=self.rpc({'action':'census','work_bytes_upper':256*2**20})['census'];groups=wire_plan(initial,self.index);results=[]
        assert len(list((R/'reports').glob('archive-rpc-*.json')))+len(groups)+1<=8
        save(self.folder/'FIXED_WIRE_AND_READ_PLAN.json',{'shards':groups,'algorithm':'Greedy whole-file groups with BOTH actual immutable gzip wire bound and raw read bound, plus30pct; source path/hash/identity fixed; no omitted file.'})
        for group in groups:
            value=self.rpc({'action':'shard','rows':group['rows'],'known_hashes':sorted(self.index),'shard_id':group['id'],'request_rows_sha256':group['sha256'],'work_bytes_upper':group['work_bytes_upper']})
            results.append(value['shard'])
        final=self.rpc({'action':'census','work_bytes_upper':256*2**20})['census'];value=complete(initial,final,groups,results)
        save(self.folder/'VERIFIED_ORIGINALS.json',self.index);save(self.folder/'COMPLETE_ARCHIVE.json',value)
        print(json.dumps({'status':'NEW_ALL_ORIGINALS_AND_FINAL_CENSUS_COMPLETE','files':len(value['files']),'raw_bytes':sum(r['bytes'] for r in value['files'])}));return value
if __name__=='__main__':
    index={h:{'kind':'exact_retained_original_file','source':str(R/n),'bytes':(R/n).stat().st_size} for n,h in read(R/'reports/FROZEN_SOURCES.json').items()}
    FinalArchive('new-archive',read(R/'reports/NEW_SOURCE.json'),index).run()
