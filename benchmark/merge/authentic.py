import csv, hashlib, json, re, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent
UP=ROOT/'upstream'; REV={
    "base":"d0fb48c2b89128158950f4b32a61d50d52d981ea",
    "left":"196c4d59132170a3e849e445da54cefc6ea2db45",
    "right":"99b2d6616ff03d3b0e4751880ff652dd6641c586",
    "merged":"69ff2669eec265e25721dbc27cb00f6c381d0b41"}
def local_oracle(content, tag):
    # Embed exact field initializer and set methods in a minimal source-launcher class.
    # Stock ANTLR package/build/test runner is not reconstructed.
    array=re.search(r"protected static final String\[\] python[23]Keywords = \{.*?\};",content,re.S).group()
    methods='\n'.join(re.search(pattern,content,re.S).group() for pattern in (r"protected final Set<String> badWords = [^;]+;", r"public Set<String> getBadWords\(\) \{.*?\n\t\}", r"protected void addBadWords\(\) \{.*?\n\t\}"))
    body='import java.util.*;\nclass Witness {\n'+array+'\n'+methods+'''
      public static void main(String[] args) {
        Witness w = new Witness();
        for(String word : new TreeSet<String>(w.getBadWords())) System.out.println(word);
      }
    }
    '''
    p=ROOT/'extracted'/f'{tag}.java';p.parent.mkdir(exist_ok=True);p.write_text(body)
    result=subprocess.run(['java',str(p)],check=True,capture_output=True,text=True,timeout=18)
    assert result.stdout.strip()
    return set(result.stdout.splitlines()),p
def summary(sets,automerge):
    b,l,r,m=(sets[x] for x in REV)
    intended=(b - ((b-l)|(b-r))) | ((l-b)|(r-b))
    return {'lengths':{k:len(v) for k,v in sets.items()},
      'left_add':sorted(l-b),'right_add':sorted(r-b),
      'left_removed':sorted(b-l),'right_removed':sorted(b-r),
      'merged_add':sorted(m-b),
      'merged_matches_combined_additive_intents':m==intended,
      'merged_equals_left_snapshot':m==l,'merged_equals_right_snapshot':m==r,
      'git_auto_merge_matches_committed_behavior':automerge==m,
      'neutral_controls':{x:{k:x in w for k,w in sets.items()} for x in ['dict','no_such_keyword_here']}}
def run():
    commit=json.loads((UP/'merge-commit.json').read_text())
    assert [v['sha'] for v in commit['parents']]==[REV['left'],REV['right']]
    report={}
    for target in ('Python2Target','Python3Target'):
      f={k: UP/f'{k}-{target}.java' for k in REV}; sets={}
      for k,p in f.items(): sets[k],_=local_oracle(p.read_text(),f'{k}-{target}')
      merges=subprocess.run(['git','merge-file','-p',*(str(f[k]) for k in ('left','base','right'))],capture_output=True,text=True)
      am=None
      if merges.returncode==0: am,_=local_oracle(merges.stdout,'auto-'+target)
      row=summary(sets,am);row['git_merge_exit_code']=merges.returncode
      row['source_sha256']={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in f.items()}
      row['source_urls']={k:f'https://raw.githubusercontent.com/antlr/antlr4/{sha}/tool/src/org/antlr/v4/codegen/target/{target}.java' for k,sha in REV.items()}
      assert row['left_add']==['return'] and row['right_add']==['del'],row
      assert row['merged_matches_combined_additive_intents'] and row['git_auto_merge_matches_committed_behavior'],row
      assert all(row['neutral_controls']['dict'].values()) and not any(row['neutral_controls']['no_such_keyword_here'].values()),row
      report[target]=row
    sam=[{'tool':r['tool'],'jar_type':r['jar_type'],'criterion':r['criteria'],'parent':r['parent_commit_test_suites'],'target':r['class_under_analysis'],'failures':r['failed_test_cases']}
         for r in csv.DictReader((UP/'sam-results.csv').open()) if r['merge_commit']==REV['merged'] and r['jar_type']=='original']
    output={'source':'https://github.com/antlr/antlr4/commit/'+REV['merged'],'revisions':REV,'targets':report,
       'sam_reported_original_jar_test_rows_not_rerun':sam,
       'oracle_scope':'Java source launcher executes exact upstream keyword initializers and addBadWords/getBadWords methods inside a reduced class; not upstream ANTLR build or regression suite. This merge differs in behavior from either parent, but clean Git merge preserves both additive intents, so this does not show a harmful conflict or long-context need.'}
    (ROOT/'authentic-results.json').write_text(json.dumps(output,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'results':report,'sam_original_jar_records':len(sam)},indent=2))
if __name__=='__main__': run()
