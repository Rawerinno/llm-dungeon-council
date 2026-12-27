import csv
import io
import tempfile
import time
import unittest
from pathlib import Path
from dungeon import research
from dungeon.campaigns import Manager
from dungeon.store import Store
from test_dungeon import setup_payload, fake_env, M

class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.store=Store(Path(self.temp.name)/"test.sqlite3")
        mgr=Manager(self.store,status=fake_env)
        self.c=mgr.create(setup_payload())
        mgr.start(self.c["id"],{"kind":"investigate","text":"Look","expected_turn":0})
        until=time.monotonic()+3
        while mgr.snapshot(self.c["id"])["pending"] and time.monotonic()<until:time.sleep(.01)
        self.c=self.store.get(self.c["id"])
    def test_blind_review_and_persistent_rating(self):
        review=research.review(self.c,1,[])
        self.assertEqual(len(review["rows"]),2)
        self.assertEqual(set(research.codes(self.c,1)),{"A","B"})
        self.assertTrue(all("model" not in row for row in review["rows"]))
        rating=research.validate_rating(self.c,{"turn":1,"code":"A","scores":{k:4 for k in research.RUBRIC},"notes":"Good scene"})
        self.store.save_rating(self.c["id"],rating)
        other=Store(self.store.path).ratings(self.c["id"])
        self.assertEqual(other,[rating])
        row=research.review(self.c,1,other)["rows"][0]
        self.assertEqual(row["rating"]["scores"]["agency"],4)
        rating["scores"]["agency"]=2;self.store.save_rating(self.c["id"],rating)
        self.assertEqual(len(self.store.ratings(self.c["id"])),1)
        result=research.summary(self.c,self.store.ratings(self.c["id"]))
        rated=next(r for r in result["rows"] if r["rated_turns"])
        self.assertEqual(rated["mean_human_rating"],3.6)
        self.assertEqual(rated["rating_coverage"],1)
        self.assertEqual(result["mode"],"demo")
        rows=list(csv.DictReader(io.StringIO(research.to_csv(self.c,[rating]).decode("utf-8-sig"))))
        self.assertEqual(len(rows),2);self.assertEqual(rows[0]["mode"],"demo")
    def test_invalid_ratings(self):
        valid={"turn":1,"code":"A","scores":{k:3 for k in research.RUBRIC}}
        for override in ({"turn":0},{"code":"Z"},{"scores":{"agency":5}},{"scores":{k:True for k in research.RUBRIC}},{"notes":"x"*501}):
            with self.assertRaises(ValueError):research.validate_rating(self.c,{**valid,**override})
        self.c["branches"][research.codes(self.c,1)["A"]]["history"][0]["status"]="invalid_output"
        with self.assertRaises(ValueError):research.validate_rating(self.c,valid)
    def test_empty_means(self):
        result=research.summary(self.c,[])
        self.assertTrue(all(r["mean_human_rating"] is None for r in result["rows"]))
        self.assertTrue(all(r["rating_coverage"]==0 for r in result["rows"]))
