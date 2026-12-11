# Portable transport; invoke through resume_rollout.py for the free-only guard.
import json, os, sys, time, signal, threading, subprocess, urllib.request, urllib.error, datetime, re
from pathlib import Path
OUTPUT=Path(__file__).resolve().parent
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k): return None
opener=urllib.request.build_opener(NoRedirect())
def getkey():
    return os.environ['SUBQ_API_KEY']
def invoke(label, prompt, props, key, limit=30000, hard=660, strict=True):
    p = dict(model='subq-savant-1.4', input=prompt, stream=True, reasoning={'effort':'low'},max_output_tokens=limit)
    if strict:
        p['text']={'format':dict(type='json_schema',name='rollout_witness',strict=True,schema=dict(type='object',properties=props,required=list(props),additionalProperties=False))}
    req=urllib.request.Request('https://api.subq.ai/v1/responses',json.dumps(p).encode(),{'Authorization':'Bearer '+key,'Content-Type':'application/json','Accept':'text/event-stream'},method='POST')
    t=time.monotonic()
    sec=lambda:round(time.monotonic()-t,3)
    e=dict(label=label,prompt_bytes=len(prompt.encode()),max_output_tokens=limit,strict=strict)
    path=OUTPUT/(label+'.json')
    def save():
        tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(e,indent=2));tmp.replace(path)
    def timed_out(*_):raise TimeoutError('hard deadline')
    has_sigalrm = hasattr(signal, 'SIGALRM')
    if has_sigalrm:
        signal.signal(signal.SIGALRM,timed_out);signal.alarm(hard)
    timer = None
    active_resp = [None]
    timed_out_flag = [False]
    def _timer_abort():
        timed_out_flag[0] = True
        if active_resp[0] is not None:
            try: active_resp[0].close()
            except Exception: pass
    if not has_sigalrm:
        timer = threading.Timer(hard, _timer_abort)
        timer.daemon = True
        timer.start()
    e['status']='started';save()
    try:
        with opener.open(req,timeout=min(300, hard)) as r:
            active_resp[0] = r
            e.update(http=r.status,headers_s=sec(),x_request_id=r.headers.get('x-request-id'))
            for raw in r:
                if timed_out_flag[0] or (time.monotonic() - t) > hard:
                    raise TimeoutError('hard deadline')
                if not raw.startswith(b'data:'):continue
                e.setdefault('first_event_s',sec())
                j=json.loads(raw[5:]);ev=j.get('type')
                if ev=='response.created':e['request_id']=j['response'].get('id');save()
                if ev=='response.output_item.added' and j.get('item',{}).get('type')=='reasoning':e.setdefault('reasoning_started_s',sec());save()
                if ev=='response.reasoning_text.delta' and j.get('delta'):e.setdefault('first_reasoning_token_s',sec())
                if ev=='response.output_text.delta' and j.get('delta'):
                    if 'first_answer_token_s' not in e:
                        e['first_answer_token_s']=sec();save()
                    e['output']=e.get('output','')+j['delta']
                if ev in ('response.completed','response.incomplete','response.failed'):
                    q=j.get('response',{})
                    e.update(status=ev.split('.')[1],usage=q.get('usage'),finish_reason=(q.get('incomplete_details') or {}).get('reason') or ev.split('.')[1])
                    if ev=='response.failed':e['provider_code']=(q.get('error') or {}).get('code')
                    final=''.join(c.get('text','') for i in q.get('output',[]) if i.get('type')=='message' for c in i.get('content',[]) if c.get('type')=='output_text')
                    if final:e['output']=final
                    break
            else:
                if timed_out_flag[0]:
                    raise TimeoutError('hard deadline')
                e['status']='stream_closed_without_terminal_event'
    except urllib.error.HTTPError as x:
        e.update(status='http_error',http=x.code,x_request_id=x.headers.get('x-request-id'))
        try:e['provider_code']=json.loads(x.read(12000)).get('error',{}).get('code')
        except Exception:pass
    except Exception as x:
        if timed_out_flag[0] and not isinstance(x, TimeoutError):
            e.update(status='client_error',error_type='TimeoutError',error='hard deadline')
        else:
            e.update(status='client_error',error_type=type(x).__name__,error=str(getattr(x,'reason',x)).replace(key,'[redacted]')[:150])
    finally:
        if has_sigalrm:
            signal.alarm(0)
        if timer is not None:
            timer.cancel()
        e['elapsed_s']=sec();save()
    print(json.dumps({k:v for k,v in e.items() if k!='output'}),flush=True)
    return e
