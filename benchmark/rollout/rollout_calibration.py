#!/usr/bin/env python3
"""Local SQLite calibration, not upstream pgroll and not a Savant run."""
from collections import deque
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from pathlib import Path
import argparse, json, sqlite3

@dataclass(frozen=True)
class State:
    schema: str = 'old'
    a: str = 'old'
    b: str = 'old'
    backfilled: bool = False

OPERATIONS = {
    'expand', 'backfill', 'contract', 'upgrade_a', 'upgrade_b',
    'rollback_a', 'rollback_b', 'rename_direct',
}

def apply(name, s):
    if name == 'expand' and s.schema == 'old':
        return replace(s, schema='expanded', backfilled=False)
    if name == 'backfill' and s.schema == 'expanded' and not s.backfilled:
        return replace(s, backfilled=True)
    if name == 'contract' and s.schema == 'expanded' and s.backfilled:
        return replace(s, schema='new')
    if name == 'rename_direct' and s.schema == 'old':
        return replace(s, schema='new', backfilled=True)
    if name.startswith(('upgrade_', 'rollback_')):
        actor = name[-1]
        version = 'new' if name.startswith('upgrade_') else 'old'
        if getattr(s, actor) != version:
            return replace(s, **{actor: version})
    return None

def check(db, version):
    field = {'old': 'status', 'new': 'state'}[version]
    try:
        observed = db.execute(f'SELECT {field} FROM orders WHERE id=1').fetchone()
    except sqlite3.OperationalError as e:
        return {'consumer_version':version, 'failure':'query_error', 'detail': str(e)}
    if observed != ('PAID',):
        return {'consumer_version':version, 'failure':'wrong_data', 'observed':observed}
    return None

def replay(actions, *, check_each=True, start=State()):
    db = sqlite3.connect(':memory:')
    state = start
    db.execute('CREATE TABLE orders (id INTEGER PRIMARY KEY, status TEXT NOT NULL)')
    db.execute("INSERT INTO orders VALUES (1, 'PAID')")
    changes = {
        'expand': "ALTER TABLE orders ADD COLUMN state TEXT",
        'backfill': "UPDATE orders SET state = status",
        'contract': "ALTER TABLE orders DROP COLUMN status",
        'rename_direct': "ALTER TABLE orders RENAME COLUMN status TO state",
    }
    failures = []
    snapshots = []
    for i, action in enumerate(actions):
        if action not in OPERATIONS:
            return {'valid_path':False, 'reason':'unknown action', 'at':i}
        successor = apply(action, state)
        if successor is None:
            return {'valid_path':False, 'reason':'precondition', 'at':i}
        if action in changes: db.execute(changes[action])
        state = successor
        snapshots.append(asdict(state))
        if check_each or i == len(actions) - 1:
            for actor in ('a','b'):
                failure = check(db, getattr(state, actor))
                if failure:
                    failures.append({'step':i+1,'action':action,'consumer':actor,**failure})
    db.close()
    return {'valid_path':True,'pass':not failures,'failures':failures,'states':snapshots}

def shortest(allowed, target_predicate, depth=7):
    q = deque([(State(), ())])
    while q:
        state, path = q.popleft()
        if path:
            observed = replay(path)
            if observed['valid_path'] and not observed['pass'] and target_predicate(observed['failures'][0]):
                return {'actions': list(path), 'oracle': observed}
        if len(path) < depth:
            for action in allowed:
                next_state = apply(action, state)
                if next_state is not None:
                    q.append((next_state, path + (action,)))
    return None

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path)
    args=p.parse_args()
    cases = {
        'unsafe_but_final_state_good': ['expand','upgrade_a','backfill','upgrade_b','contract'],
        'safe_staged_control': ['expand','backfill','upgrade_a','upgrade_b','contract'],
        'safe_rollback_before_contract': ['expand','backfill','upgrade_a','rollback_a'],
        'unsafe_rollback_after_contract': ['expand','backfill','upgrade_a','upgrade_b','contract','rollback_a'],
        'unsafe_direct_rename': ['rename_direct','upgrade_a','upgrade_b'],
    }
    rows = {name: {'actions':actions,'per_step':replay(actions), 'final_only':replay(actions,check_each=False)} for name,actions in cases.items()}
    witnesses = {
        'data_correctness': shortest(('expand','upgrade_a','backfill'),lambda f:f['failure']=='wrong_data'),
        'query_compatibility': shortest(('rename_direct','upgrade_a'),lambda f:f['failure']=='query_error'),
    }
    assert rows['safe_staged_control']['per_step']['pass']
    assert rows['safe_rollback_before_contract']['per_step']['pass']
    assert not rows['unsafe_rollback_after_contract']['per_step']['pass']
    assert rows['unsafe_but_final_state_good']['final_only']['pass'] and not rows['unsafe_but_final_state_good']['per_step']['pass']
    assert rows['unsafe_direct_rename']['final_only']['pass'] and not rows['unsafe_direct_rename']['per_step']['pass']
    assert len(witnesses['data_correctness']['actions']) == 2
    assert len(witnesses['query_compatibility']['actions']) == 1
    report={'status':'PASS','classification':'synthetic calibration only','production_or_upstream_claims':False,'model_calls':0,'sqlite_version':sqlite3.sqlite_version,'entry_point_sha256':sha256(Path(__file__).read_bytes()).hexdigest(),'cases':rows,'witnesses':witnesses}
    result=json.dumps(report,indent=2)+'\n'
    if args.output: args.output.write_text(result)
    else: print(result,end='')
if __name__ == '__main__': main()
