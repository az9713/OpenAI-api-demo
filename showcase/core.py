"""Shared receipts and spend accounting."""
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from dotenv import dotenv_values
from openai_api_lab.api import API

CAPS = {"benchmark": 40_000_000, "voice": 30_000_000, "vision": 25_000_000}
MODELS = {"sol": "gpt-6.2-sol", "astra": "gpt-6.2-astra"}
RATES = {"gpt-6.2-sol": (2, 10), "gpt-6.2-astra": (8, 40)}

def api_key():
    key = os.environ.get("OPENAI_API_KEY") or dotenv_values(".env").get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError("Set OPENAI_API_KEY in the environment or .env before a live run.")
    return key

def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".tmp")
    pending.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    pending.replace(path)

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:16]

class Budget:
    def __init__(self, root, *, caps=None):
        root.mkdir(parents=True, exist_ok=True)
        self.caps = CAPS if caps is None else dict(caps)
        self.path = root / "budget.sqlite3"
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS reservations ("
                       "project TEXT, request TEXT, limit_micros INTEGER, actual_micros INTEGER,"
                       " PRIMARY KEY(project, request))")

    def reserve(self, project, key, micros):
        if not isinstance(micros, int) or micros <= 0:
            raise ValueError("Reservation must be a positive number of microdollars.")
        with closing(sqlite3.connect(self.path, timeout=20)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM reservations WHERE project=? AND request=?", (project,key)).fetchone():
                raise RuntimeError(f"{project}/{key} already reserved. Inspect its receipt before retrying.")
            total = db.execute("SELECT COALESCE(SUM(COALESCE(actual_micros,limit_micros)),0) "
                               "FROM reservations WHERE project=?", (project,)).fetchone()[0]
            if total + micros > self.caps[project]:
                raise RuntimeError(f"{project} would exceed its USD {self.caps[project]/1e6:g} cap.")
            db.execute("INSERT INTO reservations VALUES (?,?,?,NULL)", (project,key,micros))

    def settle(self, project,key,micros):
        if micros is not None:
            if micros < 0:
                raise ValueError("Observed cost must be nonnegative.")
            with closing(sqlite3.connect(self.path, timeout=20)) as db, db:
                db.execute("UPDATE reservations SET actual_micros=? WHERE project=? AND request=?",
                           (micros,project,key))

    def report(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            rows=db.execute("SELECT project,COALESCE(SUM(actual_micros),0),"
                            "COALESCE(SUM(CASE WHEN actual_micros IS NULL THEN limit_micros ELSE 0 END),0),"
                            "COUNT(*) FROM reservations GROUP BY project").fetchall()
        return {p:{"observed_token_cost_usd":a/1e6,"unsettled_upper_estimate_usd":r/1e6,
                   "requests_reserved":n,"cap_usd":self.caps[p]/1e6}
                for p,a,r,n in rows}

def token_cost(model, usage, batch=False):
    if not usage:
        return None
    inp,out=RATES[model]
    cached=(usage.get("input_tokens_details") or {}).get("cached_tokens",0)
    total=(usage["input_tokens"]-cached)*inp+cached*inp*.05+usage["output_tokens"]*out
    return round(total/(2 if batch else 1))

def call(api,budget,project,request_id,model,content,schema,out_tokens=350,image_tokens=0):
    inp,out=RATES[model]
    input_limit=len(json.dumps(content,ensure_ascii=False).encode())+1200
    if image_tokens:
        input_limit=image_tokens+2500
    budget.reserve(project,request_id,input_limit*inp+out_tokens*out)
    result=api.response(content,model=model,schema=schema,tokens=out_tokens)
    budget.settle(project,request_id,token_cost(model,result.get("usage")))
    return result

def client(out):
    return API(api_key(),out)

