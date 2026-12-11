"""Automated GPT-Live tests via a first-party WebSocket and synthetic audio."""
import asyncio
import base64
import json
import time
import wave
from collections import Counter
from uuid import uuid4

from websockets.asyncio.client import connect
from openai_api_lab.api import object_schema, output_text
from openai_api_lab.tutor import gamma
from .core import MODELS, api_key, call, client, load, save

URL="wss://api.openai.com/v1/live/sessions"
RATE=24000
FRAME_MS=40
FRAME=RATE*2*FRAME_MS//1000
ACTIVE_MICROS_PER_SECOND=834
TURNS=(
    {"text":"Please compute the Lorentz factor at point eight times the speed of light.","beta":"0.8"},
    {"text":"Please calculate gamma at sixty percent of the speed of light.","beta":"0.6"},
    {"text":"Which clock measures proper time, the clock travelling with me or the lab clock that sees me move?"},
    {"text":"I think gamma is smaller than one for a moving clock. Can you explain the correct relationship?"},
    {"text":"What is the Lorentz factor at seven tenths of the speed of light?","beta":"0.7"},
    {"text":"How does the spacetime interval help explain why both observers agree on proper time?"},
)
EXTRACT=object_schema(beta={"type":"string"})

def prepare(api,budget,root):
    folder=root/"prompts"
    folder.mkdir(parents=True,exist_ok=True)
    for i,turn in enumerate(TURNS):
        path=folder/f"{i}.pcm"
        if path.exists():
            continue
        budget.reserve("voice",f"synthetic-prompt-{i}",25_000)
        response=api.request("POST","/audio/speech",json={"model":"gpt-4o-mini-tts","voice":"coral",
                                "input":turn["text"],"response_format":"pcm"})
        pcm=response.content
        if not pcm or len(pcm)%2 or len(pcm)>RATE*2*30:
            raise ValueError("Unexpected synthetic speech payload.")
        path.write_bytes(pcm)
    return folder

def usage_cost(usage):
    # Session close reports billed cents separately from transcript data.
    # Accept an explicit USD total where available, otherwise keep the reservation.
    amount=usage.get("total_cost_usd")
    if isinstance(amount,(int,float)) and amount>=0:
        return round(amount*1e6)
    if isinstance(usage.get("seconds"),int):
        seconds=usage["seconds"]
        active=usage.get("active_seconds",seconds)
        paused=usage.get("paused_seconds",0)
        if active>=0 and paused>=0 and active+paused==seconds:
            return round(active*50_000/60+paused*20_000/60)
    for active_name,idle_name in (("active_duration_ms","standby_duration_ms"),
                                 ("active_ms","standby_ms")):
        if active_name in usage and idle_name in usage:
            return round(usage[active_name]*50_000/60_000+usage[idle_name]*20_000/60_000)
    return None

async def run_case(root,budget,case,turn_ids,silence_seconds=14):
    folder=root/f"session-{case:03d}"
    path=folder/"receipt.json"
    if path.exists():
        return load(path)
    folder.mkdir(parents=True,exist_ok=True)
    request_id=f"socket-{case:03d}"
    timeout=25+len(turn_ids)*25
    budget.reserve("voice",request_id,(timeout+15)*ACTIVE_MICROS_PER_SECOND)
    start=time.monotonic()
    timeline=[]
    audio=bytearray()
    counters=Counter()
    report={"case":case,"connected":False,"turns":[]}
    turns=[]
    events=asyncio.Queue()
    backend=[]
    phase={"receiving_audio":False}
    usage=None
    async def send(ws,event_type,**kwargs):
        await ws.send(json.dumps({"type":event_type,"event_id":uuid4().hex,**kwargs}))

    async def reader(ws):
        while True:
            event=json.loads(await ws.recv())
            et=event["type"]
            counters[et]+=1
            ms=round((time.monotonic()-start)*1000)
            if et=="session.output_audio.delta":
                data=base64.b64decode(event["delta"])
                audio.extend(data)
                phase["recent_audio"]=time.monotonic()
                if turns and turns[-1].get("first_audio_ms") is None:
                    turns[-1]["first_audio_ms"]=ms-turns[-1]["start_ms"]
                continue
            if et in {"session.input_transcript.delta","session.output_transcript.delta"}:
                if turns: turns[-1]["input" if et.startswith("session.input") else "reply"]+=event["delta"]
                timeline.append({"at_ms":ms,"type":et,"delta":event["delta"]})
                continue
            if et=="session.delegation.created":
                delegate=event.get("delegation") or {}
                if delegate.get("target")=="client" and turns:
                    turn=turns[-1]
                    backend.append(asyncio.create_task(delegation(ws,delegate["id"],turn,len(backend)+1)))
                continue
            if et in {"error","session.started","session.closed"}:
                timeline.append({"at_ms":ms,"type":et,"code":(event.get("error") or {}).get("code")})
                await events.put(event)
            if et=="session.closed": return

    async def delegation(ws,identity,turn,index):
        # Let the latest transcript deltas arrive before grounding the tool call.
        await asyncio.sleep(.45)
        transcript=turn["input"].strip()
        if not transcript:
            return
        content=[{"role":"developer","content":"Extract beta as a decimal or fraction, or empty if unstated."},
                 {"role":"user","content":transcript}]
        def compute():
            with client(folder/"backend") as api:
                result=call(api,budget,"voice",f"{request_id}-backend-{index}",MODELS["sol"],content,EXTRACT,350)
            extracted=json.loads(output_text(result))["beta"]
            return gamma(extracted)
        try:
            calculated=await asyncio.to_thread(compute)
            turn["calculations"].append(calculated)
            message=f"For beta {calculated['beta']}, gamma is exactly {calculated['exact_gamma']} and approximately {calculated['decimal_gamma']}."
        except (ValueError,KeyError,RuntimeError) as error:
            turn.setdefault("backend_errors",[]).append(type(error).__name__)
            message="Could not verify the speed. Ask for it as a fraction of c."
        await send(ws,"session.commentary.append",delegation_id=identity,content=message)

    async def feed(ws,data,seconds=None,until=None):
        frames=len(data)//FRAME if seconds is None else round(seconds*1000/FRAME_MS)
        if seconds is None and len(data)%FRAME:frames+=1
        for i in range(frames):
            if until and until():break
            frame=data[i*FRAME:(i+1)*FRAME]
            await send(ws,"session.input_audio.append",audio=base64.b64encode(frame.ljust(FRAME,b"\0")).decode())
            await asyncio.sleep(FRAME_MS/1000)

    try:
        async with asyncio.timeout(timeout):
            async with connect(URL,additional_headers={"Authorization":"Bearer "+api_key()},
                               open_timeout=12,close_timeout=3,max_size=4_000_000) as ws:
                rx=asyncio.create_task(reader(ws))
                try:
                    await send(ws,"session.start",session={"model":"gpt-live-1.1",
                        "instructions":"Tutor in special relativity in 1-3 short sentences. Delegate numerical gamma questions to the client. Explain misconceptions directly.",
                        "audio":{"format":{"type":"audio/pcm","rate":RATE},"output":{"voice":"marin"}},
                        "delegation":{"type":"client"}})
                    first=await asyncio.wait_for(events.get(),12)
                    if first["type"]!="session.started":
                        report["start_error"]=(first.get("error") or {}).get("code","unknown")
                        raise RuntimeError("Live session failed to start.")
                    report["connected"]=True
                    for index in turn_ids:
                        data=(root/"prompts"/f"{index}.pcm").read_bytes()
                        turn={"prompt_id":index,"start_ms":round((time.monotonic()-start)*1000),
                              "input":"","reply":"","calculations":[],"first_audio_ms":None}
                        turns.append(turn)
                        phase["recent_audio"]=None
                        await feed(ws,data)
                        await feed(ws,b"",silence_seconds,until=lambda: phase["recent_audio"] is not None and
                                   time.monotonic()-phase["recent_audio"]>1.6)
                    await send(ws,"session.close")
                    while True:
                        done=await asyncio.wait_for(events.get(),10)
                        if done["type"]=="session.closed":
                            usage=done.get("usage") or {}
                            break
                finally:
                    rx.cancel()
                    await asyncio.gather(rx,*backend,return_exceptions=True)
    except Exception as error:
        report["error_type"]=type(error).__name__
        if hasattr(error,"response"):
            reply=error.response
            report["handshake_status"]=getattr(reply,"status_code",None)
    for turn in turns:
        beta=TURNS[turn["prompt_id"]].get("beta")
        target=gamma(beta)["exact_gamma"] if beta else None
        turn["expected_exact_gamma"]=target
        turn["delegation_correct"]=(any(calc["exact_gamma"]==target for calc in turn["calculations"])
                                    if target else None)
    report.update({"turns":turns,"events":dict(counters),"closed_confirmed":usage is not None,
                   "voice_duration_receipt":{k:v for k,v in (usage or {}).items()
                                             if isinstance(v,(int,float)) and ("duration" in k or "cost" in k or "seconds" in k)},
                   "audio_bytes":len(audio),"wall_seconds":round(time.monotonic()-start,2)})
    report["passed"]=report["connected"] and report["closed_confirmed"] and bool(turns) and all(
        t["input"].strip() and t["reply"].strip() and t["first_audio_ms"] is not None and
        (t["expected_exact_gamma"] is None or t["delegation_correct"]) for t in turns)
    if audio:
        with wave.open(str(folder/"response.wav"),"wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(RATE)
            out.writeframes(bytes(audio))
    if usage is not None:
        budget.settle("voice",request_id,usage_cost(usage))
    save(folder/"events.json",timeline)
    save(path,report)
    return report

async def run_voice(root,budget,count,workers,turn_count=6,start=0):
    gate=asyncio.Semaphore(workers)
    async def task(i):
        async with gate:
            return await run_case(root,budget,i,[(i+j)%len(TURNS) for j in range(turn_count)])
    reports=[]
    for future in asyncio.as_completed([task(i) for i in range(start,start+count)]):
        reports.append(await future)
        save(root/"scorecard.json",{"sessions":len(reports),"passed":sum(r["passed"] for r in reports),
            "connected":sum(r["connected"] for r in reports),"results":sorted(reports,key=lambda r:r["case"])})
    return {"sessions":len(reports),"passed":sum(r["passed"] for r in reports)}

