"""Assemble and test the public anti-Crustle addition to the frozen DM2 rule."""
import gzip
import json
from textwrap import wrap

from dm3_common import DM2, ROOT, STAGE, load, ref, save, utcnow, verify

V1=DM2/"ENERGY_RULE_FROM_LIVE_ENTRY.py"
V2=STAGE/"energy_rule_v2.py"
METADATA=ROOT/"ptcg_lab/public_cg/metadata.json"
ANCHOR=b"def choose_active_energy(view,original):\n"
GUARD_ANCHOR=b"    def fills(option):\n"
GUARD=b"""    opp = cur['players'][1 - cur['yourIndex']]
    if any(c and c.get('id') == 345 and c.get('hp', 0) > 0 for c in opp['active']):
        return None
    if action.get('inPlayArea') == 5:
        original_target = card_target(action, player)
        if (original_target and original_target.get('id') != DRAGAPULT
                and original_target.get('id') not in _PUBLIC_EX_IDS
                and any(c and c.get('id') in (344, 345) for c in (*opp['active'], *opp['bench']))):
            return None

"""


def namespace(raw, filepath):
    scope={}
    exec(compile(raw,filepath.name,"exec"),scope)
    return scope["choose_active_energy"]


def fixture(seat):
    player={"active":[{"id":121,"hp":300,"serial":121,"energies":[2]}],
            "bench":[{"id":120,"hp":90,"serial":120},{"id":112,"hp":110,"serial":112},{"id":121,"hp":300,"serial":122}],
            "hand":[{"id":5}]}
    opp={"active":[{"id":120,"hp":90}],"bench":[]}
    players=[player,opp] if seat==0 else [opp,player]
    menu=[{"type":8,"area":2,"index":0,"inPlayArea":5,"inPlayIndex":i} for i in range(3)]
    menu.append({"type":8,"area":2,"index":0,"inPlayArea":4,"inPlayIndex":0})
    return {"current":{"yourIndex":seat,"players":players},"select":{"context":0,"option":menu}}


def test_targeted(v1,v2):
    checks=0
    for seat in (0,1):
        for where, card_id, hp, expected_kept in (
                ("bench", 999, 50, (False,False,False)),
                ("active",345,120,(True,True,True)),
                ("active",345,0,(True,True,False)),
                ("bench",345,120,(True,True,False)),
                ("active",344,70,(True,True,False)),
                ("bench",344,70,(True,True,False))):
            view=fixture(seat)
            view["current"]["players"][1-seat][where]=[{"id":card_id,"hp":hp}]
            for action,keep in enumerate(expected_kept):
                old=v1(view,[action])
                assert old is not None and old["action"]==[3]
                assert v2(view,[action])==(None if keep else old)
                checks+=1
    return checks


def test_native_replays(v1,v2):
    results=load(verify(load(DM2/"PANEL_A.json")["raw"]))
    chosen={}
    for row in sorted(results,key=lambda r:r["task"]["id"]):
        t=row["task"]
        if t["arm"] in ("D1_ZERO","DM2_D1") and t["replicate"]<2:
            chosen[(t["opponent"],t["seat"],t["arm"],t["replicate"])]=row
    checks=0
    v1_edits=0
    refs=[]
    for row in chosen.values():
        source=row["replay"]
        with gzip.open(verify(source),"rt",encoding="utf-8") as f:
            episode=json.load(f)
        refs.append(source)
        for i,pair in enumerate(episode["steps"][:-1]):
            for seat,item in enumerate(pair):
                view=item.get("observation") or {}
                if item["status"]!="ACTIVE" or not view.get("select"):
                    continue
                cur=view["current"]
                opponent=cur["players"][1-cur["yourIndex"]]
                if any(c and c.get("id") in (344,345) for c in (*opponent["active"],*opponent["bench"])):
                    continue
                action=episode["steps"][i+1][seat]["action"]
                if isinstance(action,dict):
                    action=action["action"]
                old=v1(view,action)
                if v2(view,action)!=old:
                    raise ValueError("A native replay without Dwebble/Crustle differs from v1")
                checks+=1
                v1_edits+=old is not None
    if not checks or not v1_edits:
        raise ValueError("Native parity fixtures must exercise real v1 modifications")
    return checks,v1_edits,refs


def main():
    source=V1.read_bytes()
    for anchor in (ANCHOR,GUARD_ANCHOR):
        if source.count(anchor)!=1:
            raise ValueError("The frozen v1 insertion site changed")
    cards=load(METADATA)["cards"]
    ids=sorted(c["cardId"] for c in cards if c["ex"] or c["megaEx"])
    if 121 not in ids or {112,120,344,345}&set(ids):
        raise ValueError("Public ex class bits disagree with the anti-wall rule")
    literal="\n".join(wrap(", ".join(map(str,ids))+",",width=86,initial_indent="    ",subsequent_indent="    "))
    count_bytes=("_PUBLIC_EX_IDS = frozenset((\n"+literal+"\n))\n\n\n").encode("ascii")
    data=source.replace(ANCHOR,count_bytes+ANCHOR).replace(GUARD_ANCHOR,GUARD+GUARD_ANCHOR)
    if data.replace(count_bytes,b"").replace(GUARD,b"")!=source:
        raise ValueError("Code outside the frozen public anti-wall guard changed")
    if V2.exists() and V2.read_bytes()!=data:
        raise ValueError("An already frozen energy_rule_v2 has different bytes")
    if not V2.exists():
        with V2.open("xb") as f:
            f.write(data)
    v1,v2=namespace(source,V1),namespace(data,V2)
    targeted=test_targeted(v1,v2)
    tested,edits,replays=test_native_replays(v1,v2)
    path=STAGE/"ENERGY_RULE_V2_ACCEPTANCE.json"
    if not path.exists():
        save(path,{"at":utcnow(),"v1":ref(V1),"v2":ref(V2),"public_card_metadata":ref(METADATA),
                   "other_v1_bytes_unchanged":True,"synthetic_full_branch_checks":targeted,
                   "without_344_or_345_native_decisions":tested,
                   "native_v1_override_count_checked_exact":edits,
                   "exact_output_match":True,"frozen_native_replays":replays,
                   "hidden_state_used":False})
    print(ref(path),targeted,tested,edits,flush=True)


if __name__=="__main__":
    main()
