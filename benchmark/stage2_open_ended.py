"""Stage 2/3 Open-Ended Multi-Bug Discovery Harness.

Compares:
  - full: Full-context Savant
  - bm25: Adaptive same-model BM25 retrieval (Pass 1 + Pass 2)
  - strong_retrieval: Symbol lookup + 2-hop call-graph traversal + iterative expansion
  - oracle: Curated end-to-end evidence slices for independently established bugs

Never executes model text. Persists prompts, manifests, and raw streaming responses.
"""
import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'runner'))
import runner as lab

spec = importlib.util.spec_from_file_location('transport', ROOT / 'stream-results/transport.py')
transport = importlib.util.module_from_spec(spec)
spec.loader.exec_module(transport)

MODEL = 'subq-savant-1.4'

TASK_PROMPT = (
    "Identify distinct rollout and migration failure paths supported by the supplied source code. "
    "Provide exact source references, triggering conditions, expected failure behavior and a minimal "
    "executable reproduction for every candidate."
)

SYSTEM_PROMPT = (
    "Return JSON only. Cite exact path/start/end ranges within the supplied SOURCE blocks; "
    "do not cite unseen files. Report only concrete, distinct failure paths grounded in the supplied code. "
    "If you need additional source context for a follow-up pass, provide up to 6 specific symbol or file "
    "queries in 'search'."
)

SPAN = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['path', 'start', 'end'],
    'properties': {
        'path': {'type': 'string'},
        'start': {'type': 'integer'},
        'end': {'type': 'integer'},
    },
}

CANDIDATE = {
    'type': 'object',
    'additionalProperties': False,
    'required': [
        'id',
        'title',
        'invariant',
        'evidence',
        'triggering_conditions',
        'expected_failure_behavior',
        'minimal_reproduction',
    ],
    'properties': {
        'id': {'type': 'string'},
        'title': {'type': 'string'},
        'invariant': {'type': 'string'},
        'evidence': {'type': 'array', 'items': SPAN},
        'triggering_conditions': {'type': 'array', 'items': {'type': 'string'}},
        'expected_failure_behavior': {'type': 'string'},
        'minimal_reproduction': {'type': 'array', 'items': {'type': 'string'}},
    },
}

PROPS = {
    'candidates': {'type': 'array', 'items': CANDIDATE},
    'search': {'type': 'array', 'items': {'type': 'string'}},
}


def atomic(path: Path, obj):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, indent=2), encoding='utf-8')
    tmp.replace(path)


def collect_corpus_paths(corpus: Path, allowed_roots: set[str]) -> list[str]:
    paths = []
    for f in sorted(corpus.rglob('*')):
        if not f.is_file():
            continue
        rel = f.relative_to(corpus)
        if not rel.parts or rel.parts[0] not in allowed_roots:
            continue
        if f.suffix not in {'.go', '.md', '.sql', '.yaml', '.yml', '.json'}:
            continue
        if f.name.endswith('_test.go') or 'testdata' in f.parts or 'testutils' in f.parts:
            continue
        if f.stat().st_size > 250_000:
            continue
        paths.append(rel.as_posix())
    return paths


FUNC_DEF_RE = re.compile(r'^\s*func\s+(?:\([^)]+\)\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*\(', re.MULTILINE)
CALL_RE = re.compile(r'\b([A-Za-z_][A-Za-z0-9_]*)\s*\(')
GO_KEYWORDS = {
    'if', 'for', 'switch', 'select', 'func', 'return', 'defer', 'go', 'make', 'new', 'len',
    'cap', 'append', 'copy', 'delete', 'close', 'panic', 'recover', 'print', 'println',
    'string', 'int', 'int64', 'bool', 'error', 'fmt', 'errors', 'strings', 'slices',
}


def build_symbol_graph(chunks):
    """Map symbol definitions -> chunks and chunk -> called symbols."""
    sym_to_chunks = {}
    chunk_calls = {}
    for idx, c in enumerate(chunks):
        for m in FUNC_DEF_RE.finditer(c.text):
            sym_to_chunks.setdefault(m.group(1), []).append(idx)
        calls = set()
        for m in CALL_RE.finditer(c.text):
            name = m.group(1)
            if name not in GO_KEYWORDS and len(name) > 2:
                calls.add(name)
        chunk_calls[idx] = calls
    return sym_to_chunks, chunk_calls


def strong_retrieve(chunks, queries: list[str], budget_bytes: int, existing=None):
    """Symbol lookup + 2-hop call-graph traversal + BM25 ranking."""
    existing_keys = {(c.path, c.start, c.end) for c in (existing or [])}
    sym_to_chunks, chunk_calls = build_symbol_graph(chunks)
    index = lab.Index(chunks)

    # 1. Seed with BM25 hits and exact symbol name matches from queries
    ranked_bm25 = list(index.rank(queries))
    seed_indices = []
    chunk_key_to_idx = {(c.path, c.start, c.end): i for i, c in enumerate(chunks)}

    query_tokens = set()
    for q in queries:
        for tok in re.findall(r'[A-Za-z_][A-Za-z0-9_]{2,}', q):
            query_tokens.add(tok)

    for tok in query_tokens:
        for idx in sym_to_chunks.get(tok, []):
            if idx not in seed_indices:
                seed_indices.append(idx)

    for c in ranked_bm25[:25]:
        idx = chunk_key_to_idx[(c.path, c.start, c.end)]
        if idx not in seed_indices:
            seed_indices.append(idx)

    # 2. 2-hop call-graph traversal from seeds
    visited = set(seed_indices)
    frontier = list(seed_indices)
    ordered_indices = list(seed_indices)
    for _hop in range(2):
        next_frontier = []
        for idx in frontier:
            for callee in sorted(chunk_calls.get(idx, ())):
                for target_idx in sym_to_chunks.get(callee, []):
                    if target_idx not in visited:
                        visited.add(target_idx)
                        ordered_indices.append(target_idx)
                        next_frontier.append(target_idx)
        frontier = next_frontier

    # 3. Append remaining BM25 hits
    for c in ranked_bm25:
        idx = chunk_key_to_idx[(c.path, c.start, c.end)]
        if idx not in visited:
            visited.add(idx)
            ordered_indices.append(idx)

    selected = list(existing or [])
    used_bytes = sum(lab.size(c.render()) for c in selected)
    for idx in ordered_indices:
        c = chunks[idx]
        key = (c.path, c.start, c.end)
        if key in existing_keys:
            continue
        sz = lab.size(c.render())
        if used_bytes + sz > budget_bytes:
            continue
        selected.append(c)
        existing_keys.add(key)
        used_bytes += sz
    return selected


def prepare(args):
    corpus = Path(args.corpus).resolve()
    allowed_roots = set(args.roots.split(','))
    paths = collect_corpus_paths(corpus, allowed_roots)
    chunks = list(lab.chunkize({'root': str(corpus), 'paths': paths}))

    if args.tier_bytes > 0:
        universe = lab.prefix(chunks, args.tier_bytes)
    else:
        universe = chunks

    if args.arm == 'oracle':
        if not args.oracle_slices:
            raise SystemExit('--oracle-slices is required for oracle arm')
        slices = json.loads(Path(args.oracle_slices).read_text(encoding='utf-8'))
        blocks = []
        for path, ranges in slices['paths'].items():
            raw = (corpus / path).read_bytes()
            lines = raw.decode('utf-8', errors='replace').splitlines()
            for l, h in ranges:
                assert 0 < l <= h <= len(lines), (path, l, h)
                blocks.append(lab.Chunk(path, l, h, '\n'.join(lines[l - 1:h]), hashlib.sha256(raw).hexdigest()))
    elif args.arm == 'full':
        blocks = universe
    elif args.arm in ('bm25', 'strong_retrieval'):
        seed_queries = [
            TASK_PROMPT,
            'migration start execute alter column change type constraint backfill duplicate',
            'trigger schema view validation error rollback check constraint identifier',
        ]
        if args.followup:
            first = json.loads(Path(args.followup).read_text(encoding='utf-8'))
            if first.get('status') != 'completed':
                raise SystemExit('Follow-up requires a completed first response')
            old_manifest = json.loads(Path(args.followup).with_name(Path(args.followup).stem + '.inputs.json').read_text(encoding='utf-8'))
            wanted = {(x['path'], x['start'], x['end']) for x in old_manifest['sources']}
            existing = [c for c in universe if (c.path, c.start, c.end) in wanted]
            queries = json.loads(first['output']).get('search', [])[:6]
            if not queries:
                queries = seed_queries
            if args.arm == 'bm25':
                index = lab.Index(universe)
                existing_keys = {(c.path, c.start, c.end) for c in existing}
                extra = [c for c in index.rank([TASK_PROMPT, *[q[:200] for q in queries]]) if (c.path, c.start, c.end) not in existing_keys]
                budget_left = max(0, args.retrieval_bytes - sum(lab.size(c.render()) for c in existing))
                blocks = existing + lab.prefix(extra, budget_left)
            else:
                blocks = strong_retrieve(universe, [TASK_PROMPT, *[q[:200] for q in queries]], args.retrieval_bytes, existing=existing)
        else:
            budget = args.retrieval_bytes * 2 // 3 if args.reserve_followup else args.retrieval_bytes
            if args.arm == 'bm25':
                index = lab.Index(universe)
                blocks = lab.prefix(list(index.rank(seed_queries)), budget)
            else:
                blocks = strong_retrieve(universe, seed_queries, budget)
    else:
        raise SystemExit(f'Unknown arm: {args.arm}')

    rendered = '\n'.join(c.render() for c in blocks)
    prompt = SYSTEM_PROMPT + '\n\n' + TASK_PROMPT + '\n\n' + rendered
    manifest = {
        'arm': args.arm,
        'corpus': str(corpus),
        'tier_bytes': args.tier_bytes,
        'universe_source_bytes': sum(lab.size(c.render()) for c in universe),
        'selected_source_bytes': sum(lab.size(c.render()) for c in blocks),
        'prompt_bytes': len(prompt.encode('utf-8')),
        'prompt_sha256': hashlib.sha256(prompt.encode('utf-8')).hexdigest(),
        'num_blocks': len(blocks),
        'sources': [dict(path=c.path, start=c.start, end=c.end, sha256=c.digest) for c in blocks],
    }
    return prompt, manifest, blocks


def load_key_and_guard(free_json: Path):
    m = json.loads(free_json.read_text(encoding='utf-8'))
    now = dt.datetime.now(dt.timezone.utc)
    at, until = (dt.datetime.fromisoformat(m[k].replace('Z', '+00:00')) for k in ('verified_at_utc', 'free_until_utc'))
    if not (
        m.get('confirmed_no_charge_for_account') is True
        and m.get('model') == MODEL
        and m.get('endpoint') == 'https://api.subq.ai/v1/responses'
        and at <= now < until
        and now - at < dt.timedelta(hours=2)
    ):
        raise SystemExit('Blocked: fresh account-specific zero-cost confirmation is required')
    if not os.environ.get('SUBQ_API_KEY'):
        for env_path in (ROOT / '.env', ROOT.parent / '.env'):
            if env_path.is_file():
                for line in env_path.read_text(encoding='utf-8').splitlines():
                    s = line.strip()
                    if s and not s.startswith('#') and s.startswith('SUBQ_API_KEY='):
                        val = s.split('=', 1)[1].strip().strip('"').strip("'")
                        if val:
                            os.environ['SUBQ_API_KEY'] = val
                            break
                if os.environ.get('SUBQ_API_KEY'):
                    break
    key = os.environ.get('SUBQ_API_KEY', '')
    if not key:
        raise SystemExit('Set SUBQ_API_KEY in environment or .env')
    return key


def check_citations(candidates, blocks):
    """Check whether each candidate's cited spans fall within presented SOURCE blocks."""
    total_spans = 0
    in_context_spans = 0
    # Merge adjacent chunks per file so multi-chunk spans are not falsely penalized
    merged = {}
    for b in blocks:
        merged.setdefault(b.path, []).append((b.start, b.end))
    merged_ranges = {}
    for path, spans in merged.items():
        spans.sort()
        out = []
        for st, en in spans:
            if out and st <= out[-1][1] + 1:
                out[-1] = (out[-1][0], max(out[-1][1], en))
            else:
                out.append((st, en))
        merged_ranges[path] = out

    per_candidate = []
    for c in candidates:
        c_total = 0
        c_valid = 0
        for ev in c.get('evidence', []):
            c_total += 1
            total_spans += 1
            p, st, en = ev['path'], ev['start'], ev['end']
            if any(mst <= st and en <= men for mst, men in merged_ranges.get(p, [])):
                c_valid += 1
                in_context_spans += 1
        per_candidate.append({
            'id': c.get('id'),
            'title': c.get('title'),
            'citations_valid': c_valid,
            'citations_total': c_total,
            'cross_file': len({ev['path'] for ev in c.get('evidence', [])}) > 1,
        })
    return {
        'candidate_count': len(candidates),
        'total_spans': total_spans,
        'in_context_spans': in_context_spans,
        'per_candidate': per_candidate,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--corpus', default=str(ROOT / 'pgroll'))
    p.add_argument('--roots', default='cmd,pkg,docs,examples,internal')
    p.add_argument('--arm', choices=['oracle', 'full', 'bm25', 'strong_retrieval'], required=True)
    p.add_argument('--tier-bytes', type=int, default=0, help='0 = full corpus')
    p.add_argument('--retrieval-bytes', type=int, default=90000)
    p.add_argument('--reserve-followup', action='store_true')
    p.add_argument('--followup', type=Path)
    p.add_argument('--oracle-slices', type=Path)
    p.add_argument('--run-id', required=True)
    p.add_argument('--output', type=Path, default=ROOT / 'stage2-runs')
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

    prompt, manifest, blocks = prepare(a)
    base.with_suffix('.prompt.txt').write_text(prompt, encoding='utf-8')
    atomic(base.with_suffix('.inputs.json'), manifest)

    if not a.live_verified_free:
        print(f"Prepared {a.arm}: {manifest['prompt_bytes']} bytes ({manifest['num_blocks']} blocks); no request made.")
        return

    key = load_key_and_guard(a.live_verified_free)
    transport.OUTPUT = a.output
    result = transport.invoke(a.run_id, prompt, PROPS, key, a.max_output_tokens, a.hard_timeout)
    if result.get('status') == 'completed':
        try:
            ans = json.loads(result['output'])
            summary = check_citations(ans.get('candidates', []), blocks)
            summary['behavioral_verifier'] = 'Pending independent execution'
            atomic(base.with_suffix('.score.json'), summary)
        except Exception as e:
            atomic(base.with_suffix('.score.json'), {'unscorable': f'{type(e).__name__}: {e}'})
    else:
        atomic(base.with_suffix('.score.json'), {'unscorable': result.get('status')})


if __name__ == '__main__':
    main()
