import csv
import io
import tempfile
import threading
import time
import unittest
from pathlib import Path
from dungeon import benchmark
from dungeon.art import ArtManager
from dungeon.campaigns import Manager
from dungeon.store import Store
from test_dungeon import M, fake_env, valid

class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.store=Store(Path(self.temp.name)/"test.sqlite3")
        self.manager=Manager(self.store,status=fake_env)
        self.runner=benchmark.BenchmarkManager(self.manager)
    def wait(self, ident, timeout=30):
        until=time.monotonic()+timeout
        while time.monotonic()<until:
            b=self.runner.snapshot(ident)
            if not b["active"]:return b
            # Avoid repeatedly reading the growing SQLite report on slow Windows CI.
            time.sleep(.1)
        self.fail("Benchmark timed out.")
    def test_build_and_complete(self):
        config={"suite":"quick","mode":"demo","models":M[:2],"seed_count":1,"concurrency":2}
        spec=benchmark.build(config)
        self.assertEqual(len(spec["cases"]),2);self.assertEqual(spec["max_requests"],32)
        ident=self.runner.create(config);b=self.wait(ident)
        self.assertEqual(b["status"],"completed");self.assertEqual(len(b["report"]["cases"]),2)
        self.assertTrue(all(c["completed_turns"]==8 for c in b["cases"]))
        for case in b["cases"]:
            c=self.store.get(case["campaign_id"])
            self.assertEqual(c["benchmark"]["id"],ident)
            self.assertEqual(c["seed"],11);self.assertFalse(c["illustrations"]["auto_start"])
            self.assertEqual(c["actions"][0]["kind"],case["scenario"]["actions"][0]["kind"])
        rows=list(csv.DictReader(io.StringIO(self.runner.csv(b).decode("utf-8-sig"))))
        self.assertEqual(len(rows),2);self.assertEqual(rows[0]["attempted"],"16")
    def test_pause_resume_and_exclusion(self):
        entered=threading.Event();release=threading.Event()
        def gen(*args):
            entered.set();release.wait(3)
            return valid({"kind":"none","target":"","detail":""}),{"eval_count":7}
        self.manager.generate=gen
        ident=self.runner.create({"mode":"live","models":M[:1],"suite":"quick"})
        self.assertTrue(entered.wait(2))
        before=self.runner.snapshot(ident);cid=before["cases"][0]["campaign_id"]
        with self.assertRaises(ValueError):self.manager.start(cid,{"kind":"rest","text":"Rest","expected_turn":0})
        with self.assertRaises(ValueError):ArtManager(self.manager,lambda c,k:b"").start(cid)
        self.runner.stop(ident);release.set()
        paused=self.wait(ident);self.assertEqual(paused["status"],"paused")
        self.assertEqual(self.store.get(cid)["turn"],1)
        self.runner.resume(ident);done=self.wait(ident)
        self.assertEqual(done["status"],"completed")
        self.assertEqual(len(self.store.list()),2)
        self.assertEqual(done["report"]["rows"][0]["attempted"],16)
    def test_validation_and_interrupted(self):
        for p in ({"suite":"unknown"},{"seed_count":4},{"concurrency":True}):
            with self.assertRaises(ValueError):benchmark.build({"models":M[:1],**p})
        b=benchmark.build({"models":M[:1]});b["status"]="running";self.store.create_benchmark(b)
        self.assertEqual(self.runner.snapshot(b["id"])["status"],"interrupted")
        self.runner.resume(b["id"]);self.assertEqual(self.wait(b["id"])["status"],"completed")
