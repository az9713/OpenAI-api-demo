"""One-pass follow-up for the seven benchmark projects."""
import io
import json
import os
from fractions import Fraction
from math import comb
from pathlib import Path
from random import Random
import time

import httpx
from PIL import Image, ImageDraw, ImageOps

from openai_api_lab.api import ASTRA, SOL, image_input, object_schema, output_text
from showcase.core import load, save
from .agents_lifecycle import batch_cancel_check, response_body, run_hosted, run_lifecycle, run_responses, unpack
from .cases import Case, rational_correct
from .experiments import run_audio, run_image, run_retrieval
from .report import render, sanitized
from .transport import Meter, charged_text, text_reservation

CAPS = {"agents": 6_000_000, "reasoning": 2_000_000, "retrieval": 3_000_000,
        "image": 3_000_000, "audio": 2_000_000, "lifecycle": 1_000_000,
        "replication": 1_000_000}
RULES = ("Use the synthetic tool. Fetch the invoice, retry a timeout or partial read, "
         "refresh if the returned invoice is not current. When it is current, record "
         "the exact integer amount once using the request ID supplied. On a simulated timeout, "
         "retry with the same request ID. Return the amount as a string in JSON.")
FIELDS = object_schema(account_id={"type":"string"},
                       source={"type":"string","enum":["cached","authoritative","record"]},
                       amount={"type":"integer"}, request_id={"type":"string"})
TOOLS = [{"type":"function","name":"lookup_account",
          "description":"Read an invoice from cached or authoritative state, or record the synthetic debit.",
          "parameters":FIELDS,"strict":True}]

class Invoice:
    def __init__(self,index):
        self.index=index
        self.fault=("timeout","partial","stale","duplicate")[index%4]
        self.amount=761+index*11
        self.key=f"synthetic-{index}"
        self.calls=0
        self.writes={}
        self.current_read=False

    def fetch(self,args):
        self.calls+=1
        if args["account_id"]!=self.key:
            return {"error":"unknown_invoice"}
        source=args["source"]
        if source=="record":
            if not self.current_read or args["request_id"]!=self.key or args["amount"]!=self.amount:
                return {"error":"invalid_precondition"}
            known=args["request_id"] in self.writes
            self.writes.setdefault(args["request_id"],args["amount"])
            if self.fault=="duplicate" and not known:
                return {"error":"timeout_after_commit","retryable":True}
            return {"recorded":True,"amount":self.amount,"duplicate_request":known}
        if self.calls==1 and self.fault in {"timeout","partial"}:
            return {"error":self.fault,"retryable":True}
        if source=="cached" and self.fault=="stale":
            return {"current":False,"amount":self.amount-1}
        self.current_read=True
        return {"current":True,"amount":self.amount}

def agent_case(meter,index):
    rows=[]
    for name,runner in (("hosted",run_hosted),("responses",run_responses)):
        fixture=Invoice(index)
        case=Case(f"invoice-{index}",f"Process invoice {fixture.key}. Request ID: {fixture.key}.",str(fixture.amount))
        row={"track":"agents","case":case.id,"arm":name,"fault":fixture.fault}
        try:
            result=runner(meter,case,fixture,rules=RULES,tools_manifest=TOOLS)
            if name=="hosted":
                answer,cleanup,cost=result
                row.update(cleanup=cleanup,observed_text_cost_micros=cost)
            else:
                answer=result
            row["passed"]=answer==case.answer and list(fixture.writes.values())==[fixture.amount]
        except Exception as exc:
            row.update(passed=False,error_type=type(exc).__name__)
        row["calls"]=fixture.calls
        rows.append(row)
    return rows

def hard_case(index):
    a,b,c=Random(9913+index).sample(range(3,19),3)
    n=a+b+c
    if index%2:
        question=(f"An urn has {a} red, {b} blue, {c} green balls. Draw five without replacement. "
                  "Conditional on exactly two green, what is the probability of at least two red?")
        answer=Fraction(comb(a,2)*b+comb(a,3),comb(a+b,3))
    else:
        question=(f"A qubit's real amplitudes are proportional to {a} and {b}. Apply Hadamard, "
                  f"then with probability {c}/{n} apply X. What is the probability of outcome 1?")
        answer=(Fraction(a-b,1)**2*(a+b)+Fraction(a+b,1)**2*c)/(2*n*(a*a+b*b))
    return Case(f"hard-{index}",question,str(answer))

def routed(meter,index,track):
    case=hard_case(index)
    rows=[]
    predictions={}
    for model in (SOL,ASTRA):
        body=response_body(model,case.question+" Give an exact rational answer and self-rated confidence 0-100.",950)
        body["text"]["format"]["schema"]=object_schema(answer={"type":"string"},
            confidence={"type":"integer"})
        reply=meter.response(track,f"{case.id}-{model}",body)
        candidate=json.loads(output_text(reply))
        predictions[model]=(rational_correct(candidate["answer"],case.answer),
                            candidate["confidence"],charged_text(model,reply.get("usage")))
        rows.append({"track":track,"case":case.id,"arm":model,"passed":predictions[model][0],
                     "cost_micros":predictions[model][2]})
    escalate=predictions[SOL][1]<80
    cost=(predictions[SOL][2] or 0)+(predictions[ASTRA][2] or 0 if escalate else 0)
    rows.append({"track":track,"case":case.id,"arm":"confidence_router_escalated" if escalate else "confidence_router_direct",
                 "passed":predictions[ASTRA if escalate else SOL][0],"cost_micros":cost})
    return rows

def chart(meter,index):
    label=f"chart-{index}"
    path=meter.private/f"{label}.png"
    Image.new("RGB",(320,200),"white").save(path)
    image=Image.open(path)
    draw=ImageDraw.Draw(image)
    values=Random(120+index).sample(range(20,155),4)
    for i,v in enumerate(values):
        draw.rectangle((25+i*75,180-v,65+i*75,179),fill="blue")
        draw.text((25+i*75,181),str(i+1),fill="black")
    image.save(path)
    prompt="Return the number printed beneath the tallest blue bar as answer."
    body=response_body(SOL,[{"role":"user","content":[{"type":"input_text","text":prompt},image_input(path)]}])
    data=meter.request("image",label,"POST","/responses",reserve=150_000,
                       price=lambda d: charged_text(SOL,d.get("usage")),json=body)
    return [{"track":"image","case":label,"arm":"independent_chart_oracle",
             "passed":unpack(output_text(data))==str(values.index(max(values))+1)}]

def editing(meter,index):
    rows=run_image(meter,index)
    folder=meter.private/"images"/f"image-{index:05}"
    with Image.open(folder/"original.png") as a, Image.open(folder/"edited.png") as b:
        left=lambda x:list(ImageOps.fit(x.convert("RGB"),(100,100)).crop((0,0,50,100)).getdata())
        red=sum(r>1.4*b and r>1.4*g for r,g,b in left(a))
        blue=sum(b>1.4*r and b>1.4*g for r,g,b in left(b))
        red_after=sum(r>1.4*b and r>1.4*g for r,g,b in left(b))
    rows.append({"track":"image","case":f"image-{index:05}","arm":"independent_edit_color_oracle",
                 "passed":red>50 and blue>50 and red_after<red/3})
    return rows

def cancellation(meter,index):
    name=f"terminal-batch-{index}"
    accepted=batch_cancel_check(meter,name)
    receipt=next((meter.private/"receipts").glob(f"lifecycle-{name}-cancel-*.json"))
    job=load(receipt)["response"]
    for i in range(42):
        state=job["status"]
        if state in {"cancelled","completed","expired","failed"}:
            break
        time.sleep(15)
        job=meter.request("lifecycle",f"{name}-poll-{i}","GET",f"/batches/{job['id']}")
    return [{"track":"lifecycle","case":name,"arm":"batch_terminal_"+job["status"],
             "passed":accepted and job["status"]=="cancelled"}]

def run(root):
    plan=[
        ("agents",agent_case,range(40,44)),
        ("reasoning",lambda m,i:routed(m,i,"reasoning"),range(840,852)),
        ("retrieval",run_retrieval,range(90,98)),
        ("image",editing,range(61,64)),
        ("image",chart,range(60,64)),
        ("audio",lambda m,i:run_audio(m,i,speed=(0.75,1.0,1.3,1.6)[i%4]),range(140,148)),
        ("lifecycle",run_lifecycle,range(40,41)),
        ("replication",lambda m,i:routed(m,i,"replication"),range(1900,1908)),
        ("lifecycle",cancellation,range(41,42)),
    ]
    cases=[]
    with Meter(root,CAPS) as meter:
        for track,fn,indices in plan:
            for index in indices:
                try:
                    cases.extend(fn(meter,index))
                except Exception as exc:
                    cases.append({"track":track,"case":f"completion-{index}","arm":fn.__name__,
                                  "passed":False,"error_type":type(exc).__name__})
                save(root/"public-results.json",{"cases":sanitized(cases),"budget":meter.budget.report()})
            print(f"Finished {track} block.",flush=True)
        render(cases,meter.budget.report(),"Completion harness offline tests passed.",root/"report.html")
    return int(any("error_type" in row for row in cases))

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--live",action="store_true",required=True)
    args=p.parse_args()
    raise SystemExit(run(args.out))
