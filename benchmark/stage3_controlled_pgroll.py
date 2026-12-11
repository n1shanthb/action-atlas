"""Stage 3 Controlled pgroll Multi-Trial Experiment.

Explicitly excludes intended validation errors, documented limitations, and expected error returns.
Targets unintended implementation defects, silent invariant violations, and failures under valid inputs.
Supports configurable reasoning.effort across matched full-context and strong_retrieval arms.
"""
import argparse
import hashlib
import json
import re
import sys
import time
import threading
import signal
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import stage2_open_ended as s2

TASK_PROMPT = (
    "Identify distinct unintended implementation defects, silent invariant violations, and start-time "
    "or execution failures that occur under otherwise valid PostgreSQL schema and migration inputs in "
    "this pgroll snapshot. Explicitly EXCLUDE intended CLI/schema validation errors, documented "
    "limitations, and expected error-return paths (such as missing tables or columns, unknown flags, "
    "active-migration locks, or unsupported feature rejections). For every candidate defect, provide "
    "exact source references within the supplied SOURCE blocks, triggering preconditions under valid "
    "inputs, expected vs. actual failing behavior, and a minimal executable reproduction."
)

SYSTEM_PROMPT = (
    "Return JSON only. Cite exact path/start/end ranges within the supplied SOURCE blocks; "
    "do not cite unseen files. Report only concrete, unintended implementation bugs grounded in the "
    "supplied code—never list intended validation rejections or generic error propagation. "
    "If you need additional source context for a follow-up pass, provide up to 6 specific symbol or "
    "file queries in 'search'."
)


def invoke_with_effort(output_dir: Path, label: str, prompt: str, key: str, effort: str, limit: int = 30000, hard: int = 660):
    p = {
        'model': s2.MODEL,
        'input': prompt,
        'stream': True,
        'reasoning': {'effort': effort},
        'max_output_tokens': limit,
        'text': {
            'format': {
                'type': 'json_schema',
                'name': 'rollout_witness',
                'strict': True,
                'schema': {
                    'type': 'object',
                    'properties': s2.PROPS,
                    'required': list(s2.PROPS),
                    'additionalProperties': False,
                },
            }
        },
    }
    req = urllib.request.Request(
        'https://api.subq.ai/v1/responses',
        json.dumps(p).encode(),
        {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json', 'Accept': 'text/event-stream'},
        method='POST',
    )
    opener = s2.transport.opener
    t = time.monotonic()
    sec = lambda: round(time.monotonic() - t, 3)
    e = dict(label=label, prompt_bytes=len(prompt.encode()), max_output_tokens=limit, reasoning_effort=effort, strict=True)
    path = output_dir / (label + '.json')

    def save():
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(e, indent=2))
        tmp.replace(path)

    def timed_out(*_):
        raise TimeoutError('hard deadline')

    has_sigalrm = hasattr(signal, 'SIGALRM')
    if has_sigalrm:
        signal.signal(signal.SIGALRM, timed_out)
        signal.alarm(hard)
    timer = None
    active_resp = [None]
    timed_out_flag = [False]

    def _timer_abort():
        timed_out_flag[0] = True
        if active_resp[0] is not None:
            try:
                active_resp[0].close()
            except Exception:
                pass

    if not has_sigalrm:
        timer = threading.Timer(hard, _timer_abort)
        timer.daemon = True
        timer.start()

    e['status'] = 'started'
    save()
    try:
        with opener.open(req, timeout=min(300, hard)) as r:
            active_resp[0] = r
            e.update(http=r.status, headers_s=sec(), x_request_id=r.headers.get('x-request-id'))
            for raw in r:
                if timed_out_flag[0] or (time.monotonic() - t) > hard:
                    raise TimeoutError('hard deadline')
                if not raw.startswith(b'data:'):
                    continue
                e.setdefault('first_event_s', sec())
                j = json.loads(raw[5:])
                ev = j.get('type')
                if ev == 'response.created':
                    e['request_id'] = j['response'].get('id')
                    save()
                if ev == 'response.output_item.added' and j.get('item', {}).get('type') == 'reasoning':
                    e.setdefault('reasoning_started_s', sec())
                    save()
                if ev == 'response.reasoning_text.delta' and j.get('delta'):
                    e.setdefault('first_reasoning_token_s', sec())
                if ev == 'response.output_text.delta' and j.get('delta'):
                    if 'first_answer_token_s' not in e:
                        e['first_answer_token_s'] = sec()
                        save()
                    e['output'] = e.get('output', '') + j['delta']
                if ev in ('response.completed', 'response.incomplete', 'response.failed'):
                    q = j.get('response', {})
                    e.update(
                        status=ev.split('.')[1],
                        usage=q.get('usage'),
                        finish_reason=(q.get('incomplete_details') or {}).get('reason') or ev.split('.')[1],
                    )
                    if ev == 'response.failed':
                        e['provider_code'] = (q.get('error') or {}).get('code')
                    final = ''.join(
                        c.get('text', '')
                        for i in q.get('output', [])
                        if i.get('type') == 'message'
                        for c in i.get('content', [])
                        if c.get('type') == 'output_text'
                    )
                    if final:
                        e['output'] = final
                    break
            else:
                if timed_out_flag[0]:
                    raise TimeoutError('hard deadline')
                e['status'] = 'stream_closed_without_terminal_event'
    except urllib.error.HTTPError as x:
        e.update(status='http_error', http=x.code, x_request_id=x.headers.get('x-request-id'))
        try:
            body = x.read(12000).decode('utf-8', errors='replace')
            e['provider_error'] = body[:500]
            e['provider_code'] = json.loads(body).get('error', {}).get('code')
        except Exception:
            pass
    except Exception as x:
        if timed_out_flag[0] and not isinstance(x, TimeoutError):
            e.update(status='client_error', error_type='TimeoutError', error='hard deadline')
        else:
            e.update(status='client_error', error_type=type(x).__name__, error=str(getattr(x, 'reason', x)).replace(key, '[redacted]')[:150])
    finally:
        if has_sigalrm:
            signal.alarm(0)
        if timer is not None:
            timer.cancel()
        e['elapsed_s'] = sec()
        save()
    print(json.dumps({k: v for k, v in e.items() if k != 'output'}), flush=True)
    return e


def main():
    # Override prompts in stage2_open_ended module
    s2.TASK_PROMPT = TASK_PROMPT
    s2.SYSTEM_PROMPT = SYSTEM_PROMPT

    p = argparse.ArgumentParser()
    p.add_argument('--arm', choices=['full', 'strong_retrieval', 'bm25'], required=True)
    p.add_argument('--retrieval-bytes', type=int, default=90000)
    p.add_argument('--reserve-followup', action='store_true')
    p.add_argument('--followup', type=Path)
    p.add_argument('--reasoning-effort', choices=['low', 'medium', 'high'], default='medium')
    p.add_argument('--run-id', required=True)
    p.add_argument('--output', type=Path, default=ROOT / 'stage3-runs')
    p.add_argument('--live-verified-free', type=Path)
    p.add_argument('--max-output-tokens', type=int, default=30000)
    p.add_argument('--hard-timeout', type=int, default=660)
    a = p.parse_args()

    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', a.run_id):
        p.error('Unsafe run ID')
    a.output.mkdir(parents=True, exist_ok=True)
    base = a.output / a.run_id
    if base.with_suffix('.json').exists():
        p.error('Result already exists; preserve it and choose a new run ID')

    prep_args = argparse.Namespace(
        corpus=str(ROOT / 'pgroll'),
        roots='cmd,pkg,docs,examples,internal',
        arm=a.arm,
        tier_bytes=0,
        retrieval_bytes=a.retrieval_bytes,
        reserve_followup=a.reserve_followup,
        followup=a.followup,
        oracle_slices=None,
    )
    prompt, manifest, blocks = s2.prepare(prep_args)
    manifest['reasoning_effort'] = a.reasoning_effort
    base.with_suffix('.prompt.txt').write_text(prompt, encoding='utf-8')
    s2.atomic(base.with_suffix('.inputs.json'), manifest)

    if not a.live_verified_free:
        print(f"Prepared {a.arm} ({a.reasoning_effort}): {manifest['prompt_bytes']} bytes ({manifest['num_blocks']} blocks); no request made.")
        return

    key = s2.load_key_and_guard(a.live_verified_free)
    result = invoke_with_effort(a.output, a.run_id, prompt, key, a.reasoning_effort, a.max_output_tokens, a.hard_timeout)
    if result.get('status') == 'completed':
        try:
            ans = json.loads(result['output'])
            summary = s2.check_citations(ans.get('candidates', []), blocks)
            summary['behavioral_verifier'] = 'Pending independent execution'
            s2.atomic(base.with_suffix('.score.json'), summary)
        except Exception as e:
            s2.atomic(base.with_suffix('.score.json'), {'unscorable': f'{type(e).__name__}: {e}'})
    else:
        s2.atomic(base.with_suffix('.score.json'), {'unscorable': result.get('status')})


if __name__ == '__main__':
    main()
