import argparse, json, os, pathlib, subprocess, tempfile, unittest
from runner import DEFAULT_MAX_TOKENS, execute, Transport, size, Index, chunkize, prefix, parse_completion
from datetime import datetime, timezone, timedelta

ROOT=pathlib.Path(__file__).parent

class LabTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)
        self.files={"a_release.txt":"checkpoint rollout migration evidence\nstart with phase A\n","b_alias.txt":"backout can preserve symlink alias\n","c_queue.txt":"combined stale record outside a reservation\n"}
        for p,v in self.files.items(): (self.root/p).write_text(v)
        self.case={"prompt":"Detect migration checkpoint ambiguity", "corpus":{"root":str(self.root),"paths":list(self.files)}}
        self.oracle={"expected":"PRIVATE_GOLD","evidence_prefixes":["b_alias"],"witness":["r1","r2"]}
    def parsed(self,arm):
        return argparse.Namespace(tiers=[170,300,700],budget=700,universe=700,rounds=2,arm=arm,mock=True,live_verified_free=None)
    def test_nested(self):
        ch=list(chunkize(self.case["corpus"]))
        self.assertEqual(prefix(ch,170),prefix(ch,300)[:len(prefix(ch,170))])
        self.assertEqual(prefix(ch,300),prefix(ch,700)[:len(prefix(ch,300))])
    def test_blind_iterative(self):
        seen=[]
        def reply(payload):
            rendered=json.dumps(payload); seen.append(rendered)
            self.assertNotIn("PRIVATE_GOLD",rendered)
            if len(seen)==1:
                self.assertNotIn("b_alias",rendered)
                return dict(verdict="NO_EVIDENCE",evidence=[],witness=[],search=["backout symlink alias"]),None
            self.assertIn("b_alias",rendered)
            return dict(verdict="PRIVATE_GOLD",evidence=[dict(path="b_alias.txt",start=1,end=1)],witness=["r1","r2"]),None
        result=execute(self.parsed("retrieval"),self.case,self.oracle,reply)
        self.assertEqual(len(seen),2)
        self.assertTrue(all(result["score"][k] for k in ["verdict_matches","required_paths_found","witness_exact","all_citations_in_context"]))
        self.assertEqual(result["mode"],"offline_mock_not_model_results")
    def test_pinned_git(self):
        def g(*args): return subprocess.check_output(["git","-C",str(self.root),*args])
        g("init","-q");g("add","a_release.txt");g("-c","user.name=Lab","-c","user.email=lab@example.invalid","commit","-qm","pinned")
        rev=g("rev-parse","HEAD").decode().strip()
        (self.root/"a_release.txt").write_text("worktree content must not leak")
        corpus=dict(repo=str(self.root),commit=rev,prefixes=["a_release.txt"])
        ch=list(chunkize(corpus)); self.assertIn("migration",ch[0].text); self.assertNotIn("worktree",ch[0].text)
    def test_free_gate_fail_closed(self):
        with self.assertRaisesRegex(ValueError,"no call attempted"):
            date=datetime.now(timezone.utc)
            Transport(dict(source="https://example.invalid",free_until_utc=(date+timedelta(hours=1)).isoformat(), verified_at_utc=date.isoformat()))
    def test_completion_errors_are_explicit(self):
        def envelope(text,finish="stop"):
            return {"choices":[{"message":{"content":text},"finish_reason":finish}],"usage":{"completion_tokens":11}}
        self.assertEqual(parse_completion(envelope('{"verdict":"yes"}'),17000)[1], {"completion_tokens":11})
        with self.assertRaisesRegex(ValueError,"17000-token completion budget"):
            parse_completion(envelope(None,"length"),17000)
        with self.assertRaisesRegex(ValueError,"null/empty"):
            parse_completion(envelope(None),17000)
        with self.assertRaisesRegex(ValueError,"not a complete JSON object"):
            parse_completion(envelope('{"verdict":'),17000)
        with self.assertRaisesRegex(ValueError,"no usable completion envelope"):
            parse_completion({},17000)

    def test_max_tokens_limit_denied_before_transport(self):
        self.assertEqual(DEFAULT_MAX_TOKENS,17000)
        with self.assertRaisesRegex(ValueError,"no request attempted"):
            Transport({},20_001)

    def test_wrong_citation(self):
        result=execute(self.parsed("full"),self.case,self.oracle,lambda _:({"verdict":"PRIVATE_GOLD","evidence":[dict(path="b_alias.txt",start=99,end=99)]}, None))
        self.assertFalse(result["score"]["all_citations_in_context"])
    def test_deterministic_never_transport(self):
        result=execute(self.parsed("deterministic"),self.case,self.oracle,lambda _:self.fail("transport called"))
        self.assertEqual(result["answer"]["verdict"],"NO_EVIDENCE")
        self.assertEqual(result["mode"],"deterministic_no_model")

if __name__=="__main__": unittest.main()
