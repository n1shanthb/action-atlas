import sys,os,datetime,subprocess,json,re,urllib.request,urllib.error,time,types
from pathlib import Path
sys.path.insert(0,str(Path('runner').resolve())); import runner as lab
assert datetime.datetime.now(datetime.timezone.utc).date()==datetime.date(2026,12,11)
key=os.environ['SUBQ_API_KEY']
case=json.loads(Path('rollout-case.json').read_text());oracle=json.loads(Path('rollout-oracle.json').read_text())
calls=[]
def arr():return {'type':'array','items':{'type':'string'}}
props={'verdict':{'type':'string','enum':['COUNTEREXAMPLE','NO_EVIDENCE']},'witness':arr(),'search':arr(),'evidence':{'type':'array','items':{'type':'object','properties':{'path':{'type':'string'},'start':{'type':'integer'},'end':{'type':'integer'}},'required':['path','start','end'],'additionalProperties':False}}}
schema={'type':'object','properties':props,'required':list(props),'additionalProperties':False}
nowarm=''
def invoke(messages):
    if len(calls)>=3:raise ValueError('Predeclared cap: three direct API requests total')
    entry={'arm':nowarm,'request':len(calls)+1};calls.append(entry);t=time.monotonic()
    body={'model':'subq-savant-1.4','messages':messages,'max_tokens':17000,'reasoning_effort':'low','response_format':{'type':'json_schema','json_schema':{'name':'rollout_discovery','strict':True,'schema':schema}}}
    req=urllib.request.Request(lab.ENDPOINT,data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
    try:
        with urllib.request.build_opener(lab.NoRedirect()).open(req,timeout=150) as r:
            entry['http']=r.status;j=json.load(r)
        entry['usage']=j.get('usage') or {};entry['finish_reason']=(j.get('choices') or [{}])[0].get('finish_reason');entry['model']=j.get('model')
        return lab.parse_completion(j,17000)
    except urllib.error.HTTPError as e:
        entry['http']=e.code
        try:
            err=json.loads(e.read(14000)).get('error',{}); message=str(err.get('message','')).replace(key,'[redacted]')
            entry['provider_code']=str(err.get('code',''))[:120];entry['provider_message']=message[:300]
        except Exception: pass
        raise ValueError('provider HTTP '+str(e.code)) from None
    except (urllib.error.URLError,TimeoutError) as e:
        entry['network_issue']=type(e).__name__;entry['network_detail']=str(getattr(e,'reason',e)).replace(key,'[redacted]')[:160]
        raise ValueError('network or timeout: '+type(e).__name__) from None
    finally:
        entry['elapsed_seconds']=round(time.monotonic()-t,3)
        Path('sequential/requests.json').write_text(json.dumps(calls,indent=2));print(json.dumps(entry),flush=True)
for nowarm,b in [('full',524288),('retrieval',65536)]:
    print('starting',nowarm,flush=True)
    args=types.SimpleNamespace(arm=nowarm,budget=b,universe=524288,tiers=[65536,262144,524288],rounds=2,mock=None,live_verified_free=True)
    try:
        q=lab.execute(args,case,oracle,invoke)
        Path('sequential/'+nowarm+'.json').write_text(json.dumps(q,indent=2));print(nowarm,q['answer']['verdict'],flush=True)
    except Exception as e:
        msg=str(e).replace(key,'[redacted]')[:350]
        Path('sequential/'+nowarm+'.status.json').write_text(json.dumps({'error':type(e).__name__,'message':msg}))
        print(nowarm,'incomplete',msg,flush=True)
        if calls and calls[-1].get('http') in (401,402,403,429):break
del key
