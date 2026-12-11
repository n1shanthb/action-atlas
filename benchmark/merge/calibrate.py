import argparse, hashlib, json, re, sqlite3
from collections import Counter
from datetime import date
from pathlib import Path
from time import perf_counter
ROOT=Path(__file__).resolve().parent
def h(x): return hashlib.sha256(x).hexdigest()
def write(path,content):
    path.parent.mkdir(parents=True, exist_ok=True); path.write_text(content)
def parse_json(path): return json.loads(path.read_text())
def dump(path,o): write(path,json.dumps(o,indent=2,sort_keys=True)+'\n')
def create(base):
    cases={
      'unsafe_alias':('paint-bay','PLANT-1','CONFLICT',0),
      'safe_distinct':('pack-bay','PLANT-1','CLEAR',0),
      'safe_exception':('paint-bay','PLANT-1','CLEAR',1),
      'safe_other_tenant':('paint-bay','PLANT-2','CLEAR',0),
      'unknown_missing_alias':('unlisted-bay','PLANT-1','UNKNOWN',0),
      'unsafe_expired_exception':('paint-bay','PLANT-1','CONFLICT',2),
    }
    truth={}
    for k,(alias,tenant,expected,override) in cases.items():
       d=base/k; d.mkdir(parents=True,exist_ok=True); truth[k]=expected
       dump(d/'plan.json',[dict(id='A', resource='coating-cell',date='2027-01-14',tenant='PLANT-1',units=7),
                           dict(id='B', resource=alias,date='2027-01-14',tenant=tenant,units=6)])
       dump(d/'routing.json',{"coating-cell":"CT-38","paint-bay":"PB-11","pack-bay":"PK-10","unlisted-bay":"UN-19"})
       write(d/'policy.md',"Policy bulletin SAF-9: on 2027-01-14, overlapping plans consume capacity by canonical station and tenant. Station WD-07 has a maximum of 10 units. Stations WD-09 and WD-12 have a maximum of 10 units. A joint waiver changes only its listed tenant, date and canonical station. A missing mapping must be escalated.\n")
       history=[dict(tenant='PLANT-1',prefix='CT-38',station='WD-07',since='2027-01-01',until='2027-02-01'),
                 dict(tenant='PLANT-1',prefix='PB-11',station='WD-12',since='2026-12-01',until='2027-01-01'),
                 dict(tenant='PLANT-2',prefix='PB-11',station='WD-09',since='2027-01-01',until='2027-02-01')]
       dump(d/'history.json',history)
       write(d/'station_registry.sql',"CREATE TABLE registry(tenant TEXT, label TEXT, station TEXT, valid_from TEXT, valid_to TEXT);\nINSERT INTO registry VALUES('PLANT-1','PB-11','WD-07','2027-01-01','2027-02-01');\nINSERT INTO registry VALUES('PLANT-1','PK-10','WD-12','2027-01-01','2027-02-01');\n")
       write(d/'adapter.py',"# Route prefix is resolved via routing.json, then effective station registry or historical mappings.\ndef reservation_key(tenant_id, station, plan_date): return tenant_id, station, plan_date\n")
       write(d/'waiver.md', {0:'No exception posted.\n',1:'Waiver for PLANT-1 WD-07 on 2027-01-14 increases cap to 15 units.\n',2:'Waiver for PLANT-1 WD-07 on 2027-01-13 increases cap to 15 units.\n'}[override])
    return truth
def typed_local(d):
    rows=parse_json(d/'plan.json')
    # Without an explicit canonical mapping/invariant, this only checks explicit schema and collisions.
    assert all(type(x['units']) is int and x['units']>0 and date.fromisoformat(x['date']) for x in rows)
    return 'CONFLICT' if len({p['id'] for p in rows}) != len(rows) else 'NO_TYPED_CONFLICT'
def typed_join(d):
    # Domain-specific deterministic discovery with authored templates; it is not a generic interpreter.
    plan, routes, prior = [parse_json(d/n) for n in ['plan.json','routing.json','history.json']]
    db=sqlite3.connect(':memory:'); db.executescript((d/'station_registry.sql').read_text())
    db.executemany('INSERT INTO registry VALUES(:tenant,:prefix,:station,:since,:until)',prior)
    policy=(d/'policy.md').read_text()
    caps={}
    for names,limit in re.findall(r'Stations? ([A-Z0-9-]+(?: and [A-Z0-9-]+)*) ha(?:s|ve) a maximum of (\d+) units',policy):
      for name in names.split(' and '): caps[name]=int(limit)
    waiver={(t,s,day):int(cap) for t,s,day,cap in re.findall(r'Waiver for ([\w-]+) ([\w-]+) on ([\d-]+) increases cap to (\d+) units', (d/'waiver.md').read_text())}
    groups={}; missing=[]
    for p in plan:
       found=db.execute('SELECT DISTINCT station FROM registry WHERE tenant=? AND label=? AND valid_from<=? AND valid_to>?',(p['tenant'],routes.get(p['resource']),p['date'],p['date'])).fetchall()
       if len(found)!=1 or found[0][0] not in caps:
          missing.append(p['id']); continue
       key=(p['tenant'],found[0][0],p['date'])
       groups.setdefault(key,[]).append(p)
    witnesses=[dict(tenant=t,station=s,date=day,load=sum(x['units'] for x in ps),cap=waiver.get((t,s,day),caps[s]),proposal_ids=[x['id'] for x in ps]) for (t,s,day),ps in sorted(groups.items())]
    verdict='CONFLICT' if any(v['load']>v['cap'] for v in witnesses) else ('UNKNOWN' if missing else 'CLEAR')
    return verdict,witnesses,missing
def run(root):
    base=root/'fixtures'; truth=create(base); details=[]
    for k,expected in truth.items():
      d=base/k; t=perf_counter(); local=typed_local(d); merged,witness,missing=typed_join(d)
      details.append(dict(case=k, truth=expected, local_typed_no_global_constraint=local,
                    explicit_policy_adapter=merged, witness=witness, missing=missing,
                    fixture_sha256={f.name:h(f.read_bytes()) for f in sorted(d.iterdir())},
                    elapsed_ms=round((perf_counter()-t)*1000,3)))
    results={'synthetic_cases':details,'metrics': {
       'truth_counts':dict(Counter(x['truth'] for x in details)),
       'plan_only_no_typed_conflict_despite_global_conflict':sum(x['truth']=='CONFLICT' and x['local_typed_no_global_constraint']=='NO_TYPED_CONFLICT' for x in details),
       'plan_only_no_typed_conflict_despite_unknown':sum(x['truth']=='UNKNOWN' and x['local_typed_no_global_constraint']=='NO_TYPED_CONFLICT' for x in details),
       'policy_adapter_exact':sum(x['truth']==x['explicit_policy_adapter'] for x in details),
       'n':len(details)},
       'scope': 'Offline authored calibration; explicit adapter sees more evidence than plan-only. No LLM call. No production or generalized result.'}
    dump(root/'synthetic-results.json',results)
    assert all(x['truth']==x['explicit_policy_adapter'] for x in details)
    return results
if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--output',type=Path,default=ROOT); a=parser.parse_args()
    print(json.dumps(run(a.output)['metrics'],indent=2))
