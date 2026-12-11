"""Portable staging/scoring wrapper. Dry preparation is the default. Never executes model text."""
import argparse, datetime as dt, hashlib, importlib.util, json, os, re, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'runner'))
import runner as lab
spec=importlib.util.spec_from_file_location('transport',ROOT/'stream-results/transport.py')
transport=importlib.util.module_from_spec(spec);spec.loader.exec_module(transport)
MODEL='subq-savant-1.4'
ARRAY={'type':'array','items':{'type':'string'}}
SPAN={'type':'object','additionalProperties':False,'required':['path','start','end'],'properties':{'path':{'type':'string'},'start':{'type':'integer'},'end':{'type':'integer'}}}
PROPS={'verdict':{'type':'string','enum':['COUNTEREXAMPLE','NO_EVIDENCE']},'invariant':{'type':'string'},'evidence':{'type':'array','items':SPAN},'witness':ARRAY,'search':ARRAY}
def atomic(path,obj):
    tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,indent=2),encoding='utf-8');tmp.replace(path)
def prepare(a):
    case=json.loads((ROOT/'rollout-case.json').read_text())
    corpus=ROOT/'pgroll'
    # Declared by role, not by answer: complete published production source and docs.
    paths=case['corpus']['paths'] if a.tier<=2 else [
        f.relative_to(corpus).as_posix() for f in corpus.rglob('*') if f.is_file() and
        f.relative_to(corpus).parts[0] in {'cmd','pkg','docs','examples','internal'} and
        f.suffix in {'.go','.md','.sql','.yaml','.yml','.json'} and
        not f.name.endswith('_test.go') and 'testdata' not in f.parts and 'testutils' not in f.parts]
    chunks=list(lab.chunkize({'root':str(corpus),'paths':paths}))
    task=(ROOT/'prompts/rollout.txt').read_text()
    tier_bytes={1:66000,2:165000,3:330000,4:825000,5:1650000}
    # Tier 1 is a rollout dependency slice, then a stable prefix of the remaining material.
    # Keep complete files for the primary execution path; no known-answer text in any blind prompt.
    groups={'cmd/start.go','pkg/roll/execute.go','pkg/roll/roll.go','pkg/migrations/op_change_type.go',
            'pkg/migrations/op_alter_column.go','pkg/backfill/backfill.go','pkg/schema/schema.go'}
    ordered=sorted(chunks,key=lambda c:(c.path not in groups,c.path,c.start))
    universe=lab.prefix(ordered,tier_bytes[a.tier])
    if a.arm=='oracle':
        blocks=[]
        for path,ranges in json.loads((ROOT/'oracle/rollout-slices.json').read_text())['paths'].items():
            raw=(corpus/path).read_bytes();lines=raw.decode().splitlines()
            for l,h in ranges:
                assert 0<l<=h<=len(lines),(path,l,h)
                blocks.append(lab.Chunk(path,l,h,'\n'.join(lines[l-1:h]),hashlib.sha256(raw).hexdigest()))
    elif a.arm=='full': blocks=universe
    else:
        index=lab.Index(universe)
        if a.followup:
            first=json.loads(a.followup.read_text())
            if first['status']!='completed': raise SystemExit('Follow-up requires a completed first response')
            old=json.loads(a.followup.with_name(a.followup.stem+'.inputs.json').read_text())
            wanted={(x['path'],x['start'],x['end']) for x in old['sources']}
            blocks=[c for c in universe if (c.path,c.start,c.end) in wanted]
            queries=json.loads(first['output']).get('search',[])[:4]
            if not queries: raise SystemExit('No model-proposed search queries')
            blocks+=lab.prefix([c for c in index.rank([task,*[q[:150] for q in queries]]) if c not in blocks], max(0,a.retrieval_bytes-sum(lab.size(c.render()) for c in blocks)))
        else:
            queries=[task,'start migration change column type alter table metadata schema resolve',
                     'migration execution lifecycle backfill trigger copy rows batch SQL Postgres']
            blocks=lab.prefix(list(index.rank(queries)),a.retrieval_bytes*2//3 if a.reserve_followup else a.retrieval_bytes)
    system='Return JSON only. Cite exact path/start/end ranges within the supplied SOURCE blocks; do not cite unseen files. Provide executable steps, not shell code. Keep the answer short.'
    rendered='\n'.join(c.render() for c in blocks)
    prompt=system+'\n\n'+task+'\n'+rendered
    manifest={'arm':a.arm,'tier':a.tier,'requested_ceiling_bytes':tier_bytes[a.tier], 'universe_source_bytes':sum(lab.size(c.render()) for c in universe),
              'prompt_bytes':len(prompt.encode()),'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest(),
              'sources':[dict(path=c.path,start=c.start,end=c.end,sha256=c.digest) for c in blocks]}
    return prompt,manifest,blocks
def guard(path):
    m=json.loads(path.read_text());now=dt.datetime.now(dt.timezone.utc)
    at,until=(dt.datetime.fromisoformat(m[k].replace('Z','+00:00')) for k in ('verified_at_utc','free_until_utc'))
    if not (m.get('confirmed_no_charge_for_account') is True and m.get('model')==MODEL and
            m.get('endpoint')=='https://api.subq.ai/v1/responses' and
            at<=now<until and now-at<dt.timedelta(hours=2)):
        raise SystemExit('Blocked: fresh account-specific zero-cost confirmation is required; no fallback')
def main():
    p=argparse.ArgumentParser();p.add_argument('--arm',choices=['oracle','full','retrieval'],required=True)
    p.add_argument('--tier',type=int,choices=range(1,6),default=1)
    p.add_argument('--run-id',required=True);p.add_argument('--output',type=Path,default=ROOT/'local-runs')
    p.add_argument('--retrieval-bytes',type=int,default=44000)
    p.add_argument('--reserve-followup',action='store_true');p.add_argument('--followup',type=Path)
    p.add_argument('--live-verified-free',type=Path)
    p.add_argument('--max-output-tokens',type=int,default=30000);p.add_argument('--hard-timeout',type=int,default=660)
    a=p.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',a.run_id):p.error('Unsafe run ID')
    a.output.mkdir(parents=True,exist_ok=True);base=a.output/a.run_id
    if base.with_suffix('.json').exists():p.error('Result already exists; preserve it and choose a new run ID')
    prompt,manifest,blocks=prepare(a)
    base.with_suffix('.prompt.txt').write_text(prompt,encoding='utf-8')
    atomic(base.with_suffix('.inputs.json'),manifest)
    if not a.live_verified_free:
        print(f"Prepared {a.arm}: {manifest['prompt_bytes']} bytes; no request made.");return
    guard(a.live_verified_free)
    if not os.environ.get('SUBQ_API_KEY'):
        for env_path in (ROOT/'.env', ROOT.parent/'.env'):
            if env_path.is_file():
                for line in env_path.read_text(encoding='utf-8').splitlines():
                    s=line.strip()
                    if s and not s.startswith('#') and s.startswith('SUBQ_API_KEY='):
                        val=s.split('=',1)[1].strip().strip('"').strip("'")
                        if val: os.environ['SUBQ_API_KEY']=val; break
                if os.environ.get('SUBQ_API_KEY'): break
    key=os.environ.get('SUBQ_API_KEY','')
    if not key:raise SystemExit('Set SUBQ_API_KEY in your local shell; never put it in the bundle.')
    transport.OUTPUT=a.output
    result=transport.invoke(a.run_id,prompt,PROPS,key,a.max_output_tokens,a.hard_timeout)
    if result['status']=='completed':
        try:
            ans=json.loads(result['output'])
            ruling=lab.score(ans,blocks,json.loads((ROOT/'rollout-oracle.json').read_text()))
            ruling['behavioral_verifier']='Pending independent replay; structural match only.'
            atomic(base.with_suffix('.score.json'),ruling)
        except (KeyError,ValueError,TypeError) as e:
            atomic(base.with_suffix('.score.json'),{'unscorable':type(e).__name__})
    else:atomic(base.with_suffix('.score.json'),{'unscorable':result['status']})
if __name__=='__main__':main()
