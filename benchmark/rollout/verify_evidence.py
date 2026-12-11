from pathlib import Path
import json, hashlib
r=Path(__file__).resolve().parent
def read(path): return (r/path).read_text()
def dig(path): return hashlib.sha256((r/path).read_bytes()).hexdigest()
test = 'red/pkg/migrations/op_change_type_test.go'
assert dig(test) == dig('green/pkg/migrations/op_change_type_test.go')
red=read('logs/red.log')
green=read('logs/green.log')
assert read('logs/red.exit').strip()=='1' and 'pq: relation "users" does not exist' in red and '--- FAIL: TestChangeColumnType/' in red
assert read('logs/green.exit').strip()=='0' and '--- PASS: TestChangeColumnType/' in green
for p in ('good','early','rollback'):
    log=read(f'logs/doc-{p}.log')
    assert 'OLD=<NULL>' in log and 'NEW=description for Bob' in log
assert 'EARLY_OLD_CLIENT_FAILED_SQLSTATE=42P01' in read('logs/doc-early.log')
assert 'CONTRACTED_NEW_PRESERVED=true' in read('logs/doc-good.log')
assert 'ROLLBACK_OLD_PRESERVED=true' in read('logs/doc-rollback.log')
pinned_inputs=[
('downloads/red.tar.gz','https://codeload.github.com/xataio/pgroll/tar.gz/c560500'),
('downloads/green.tar.gz','https://codeload.github.com/xataio/pgroll/tar.gz/5572955'),
('downloads/go.tar.gz','https://go.dev/dl/go1.24.4.linux-amd64.tar.gz'),
('downloads/pg.deb','https://deb.debian.org/debian/pool/main/p/postgresql-17/postgresql-17_17.12-0+deb13u1_amd64.deb'),
('downloads/pgclient.deb','https://deb.debian.org/debian/pool/main/p/postgresql-17/postgresql-client-17_17.12-0+deb13u1_amd64.deb')
]
report={
  'verification':'executable calibrated; model context advantage not evaluated',
  'authentic_upstream_regression':{
    'pr':'https://github.com/xataio/pgroll/pull/831/files',
    'test':'TestChangeColumnType/can_change_the_type_of_a_column_on_a_table_with_a_case-sensitive_name',
    'identical_test_source_sha256':dig(test),
    'negative':{'pin':'c560500','test_result':'FAIL','exit':1,'observed':'Start failed during backfill of Users; PostgreSQL relation users does not exist.','log':'logs/red.log'},
    'positive':{'pin':'5572955','test_result':'PASS','exit':0,'observed':'Identical upstream test passes start, rollback cleanup, and completion assertions.','log':'logs/green.log'},
    'test_harness_delta':'Same Go overlay for both revisions replaces Docker bootstrapping with private loopback Postgres; upstream oracle and application files unchanged.',
    'scope':'Named pgroll migration regression only, not application-wide mixed-fleet coverage.'
  },
  'executed_tutorial_fixture':{
    'source':'https://github.com/xataio/pgroll/blob/5572955/docs/tutorial.md',
    'classification':'public tutorial migrations executed exactly; hand-authored test schedule and independent psql assertions',
    'migration_files':['fixtures/01_create_users_table.yaml','fixtures/02_user_description_set_nullable.yaml'],
    'mixed_version_readback':{'old':None,'new':'description for Bob'},
    'positive_forward':'New client still read expected transformed value after completion.',
    'positive_rollback':'Old client still read expected NULL after pre-completion rollback.',
    'negative_schedule':'Intentional early completion removed the still-used old view; old query failed SQLSTATE 42P01 while new client still read expected value.',
    'log_files':['logs/doc-good.log','logs/doc-early.log','logs/doc-old-client-after-early.log','logs/doc-rollback.log'],
    'scope':'Reproducible mixed-client schedule control; not a second historical production regression.'
  },
  'synthetic_sqlite_calibration':{'json':'synthetic_calibration.json','classification':'synthetic; excluded from authentic count','shortest_data_witness':['expand','upgrade_a'],'late_failure_can_pass_final_only':True},
  'pinned_input_hashes':[{'file':p,'source':url,'sha256':dig(p)} for p,url in pinned_inputs],
  'runtime':{'go':'1.24.4','postgres':'17.12','local_only':True,'model_calls_in_suite':0},
  'savant_full_context_run':{'status':'not run','reason':'Coordinator reported the first authorized free-provider smoke returned HTTP 429; no retry in this suite, no paid call.'}
}
(r/'rollout_evidence.json').write_text(json.dumps(report,indent=2)+'\n')
print('PASS: authenticated test-pair outputs and both tutorial controls verified; generated rollout_evidence.json')

