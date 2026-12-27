"""SQLite repository; a completed shared turn is saved atomically."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS campaigns (id TEXT PRIMARY KEY, title TEXT NOT NULL, updated TEXT NOT NULL, body TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS benchmarks (id TEXT PRIMARY KEY, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, body TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS memory_checks (campaign_id TEXT NOT NULL, model TEXT NOT NULL, turn INTEGER NOT NULL, body TEXT NOT NULL, PRIMARY KEY(campaign_id,model,turn))")
            db.execute("CREATE TABLE IF NOT EXISTS ratings (campaign_id TEXT NOT NULL, model TEXT NOT NULL, turn INTEGER NOT NULL, body TEXT NOT NULL, PRIMARY KEY(campaign_id, model, turn))")
    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()
    def create(self, campaign):
        with self.connect() as db:
            db.execute("INSERT INTO campaigns VALUES (?, ?, ?, ?)", (campaign["id"], campaign["title"], campaign["updated"], json.dumps(campaign, ensure_ascii=False)))
    def get(self, ident):
        with self.connect() as db:
            row = db.execute("SELECT body FROM campaigns WHERE id=?", (ident,)).fetchone()
            return json.loads(row[0]) if row else None
    def list(self):
        with self.connect() as db:
            rows = db.execute("SELECT body FROM campaigns ORDER BY updated DESC").fetchall()
        return [{**{k: c[k] for k in ("id", "title", "turn", "mode", "models", "updated")}, "benchmark":bool(c.get("benchmark"))} for c in (json.loads(row[0]) for row in rows)]
    def delete_campaign(self, ident, expected_turn):
        """Remove a standalone campaign and its research rows atomically."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT body FROM campaigns WHERE id=?", (ident,)).fetchone()
            if row is None:
                raise LookupError("Campaign not found.")
            c=json.loads(row[0])
            if c.get("benchmark"):
                raise ValueError("This campaign belongs to a benchmark and cannot be deleted separately.")
            # Protect benchmark cases even if a legacy campaign lacks its marker.
            for (raw,) in db.execute("SELECT body FROM benchmarks"):
                if any(case.get("campaign_id")==ident for case in json.loads(raw).get("cases", [])):
                    raise ValueError("This campaign belongs to a benchmark and cannot be deleted separately.")
            if type(expected_turn) is not int or expected_turn!=c["turn"]:
                raise ValueError("Campaign changed. Refresh and confirm deletion again.")
            db.execute("DELETE FROM ratings WHERE campaign_id=?", (ident,))
            db.execute("DELETE FROM memory_checks WHERE campaign_id=?", (ident,))
            db.execute("DELETE FROM campaigns WHERE id=?", (ident,))

    def save(self, campaign, expected_turn):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT body FROM campaigns WHERE id=?", (campaign["id"],)).fetchone()
            if row is None or json.loads(row[0])["turn"] != expected_turn:
                raise ValueError("Campaign changed before save.")
            db.execute("UPDATE campaigns SET title=?, updated=?, body=? WHERE id=?", (campaign["title"], campaign["updated"], json.dumps(campaign, ensure_ascii=False), campaign["id"]))

    def ratings(self, ident):
        with self.connect() as db:
            rows = db.execute("SELECT body FROM ratings WHERE campaign_id=? ORDER BY turn, model", (ident,)).fetchall()
            return [json.loads(row[0]) for row in rows]
    def save_rating(self, ident, rating):
        with self.connect() as db:
            db.execute("INSERT INTO ratings(campaign_id,model,turn,body) VALUES(?,?,?,?) ON CONFLICT(campaign_id,model,turn) DO UPDATE SET body=excluded.body",
                       (ident, rating["model"],rating["turn"],json.dumps(rating,ensure_ascii=False)))

    def create_benchmark(self,b):
        with self.connect() as db:
            db.execute("INSERT INTO benchmarks(id,body) VALUES(?,?)",(b["id"],json.dumps(b,ensure_ascii=False)))
    def get_benchmark(self,ident):
        with self.connect() as db:
            row=db.execute("SELECT body FROM benchmarks WHERE id=?",(ident,)).fetchone()
            return json.loads(row[0]) if row else None
    def save_benchmark(self,b):
        with self.connect() as db:
            db.execute("UPDATE benchmarks SET body=?,updated=CURRENT_TIMESTAMP WHERE id=?",(json.dumps(b,ensure_ascii=False),b["id"]))
    def list_benchmarks(self):
        with self.connect() as db:
            rows=db.execute("SELECT body FROM benchmarks ORDER BY updated DESC").fetchall()
        return [{k:b[k] for k in ("id","suite","mode","status","seed_count","models","max_requests")} for b in (json.loads(row[0]) for row in rows)]

    def memory_results(self, ident):
        with self.connect() as db:
            rows=db.execute("SELECT body FROM memory_checks WHERE campaign_id=? ORDER BY turn,model",(ident,)).fetchall()
            return [json.loads(row[0]) for row in rows]
    def save_memory_result(self,ident,row):
        with self.connect() as db:
            db.execute("INSERT INTO memory_checks(campaign_id,model,turn,body) VALUES(?,?,?,?) ON CONFLICT(campaign_id,model,turn) DO UPDATE SET body=excluded.body",(ident,row["model"],row["turn"],json.dumps(row,ensure_ascii=False)))
