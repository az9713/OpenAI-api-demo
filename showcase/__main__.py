"""CLI for reproducible offline plans and bounded OpenAI API runs."""
import argparse
import asyncio
import json
from pathlib import Path

from .core import Budget, client, load, save

def flags():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=Path("lab-output/scale"))
    parser.add_argument("--live",action="store_true",help="Permit billable OpenAI API requests.")
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("status")
    for name in ("batch-plan","batch-submit","batch-collect"):
        child=sub.add_parser(name)
        child.add_argument("--tag",default="pilot")
        child.add_argument("--cases",type=int,default=4)
        child.add_argument("--repeats",type=int,default=1)
        child.add_argument("--start",type=int,default=0)
    vision=sub.add_parser("vision")
    vision.add_argument("--cases",type=int,default=4)
    vision.add_argument("--start",type=int,default=0)
    vision.add_argument("--workers",type=int,default=3)
    vision.add_argument("--manifest",type=Path)
    sub.add_parser("vision-canary")
    voice=sub.add_parser("voice")
    voice.add_argument("--sessions",type=int,default=1)
    voice.add_argument("--start",type=int,default=0)
    voice.add_argument("--turns",type=int,default=2)
    voice.add_argument("--workers",type=int,default=2)
    return parser

def main():
    parser=flags()
    args=parser.parse_args()
    if args.command not in {"status","batch-plan"} and not args.live:
        parser.error("Live commands require --live before the command name.")
    if not 0<=getattr(args,"start",0)<=10000:
        parser.error("--start must be 0-10000")
    if not 1<=getattr(args,"cases",1)<=1000 or not 1<=getattr(args,"repeats",1)<=5:
        parser.error("Use 1-1000 cases and 1-5 replicates.")
    if not 1<=getattr(args,"workers",1)<=12 or not 1<=getattr(args,"turns",1)<=6:
        parser.error("Use 1-12 workers and 1-6 turns.")
    if not 1<=getattr(args,"sessions",1)<=300:
        parser.error("Use 1-300 sessions.")
    if hasattr(args,"tag") and not args.tag.replace("-","").replace("_","").isalnum():
        parser.error("Use a simple batch tag without path separators.")
    out=args.out
    budget=Budget(out)
    if args.command=="status":
        result=budget.report()
    elif args.command.startswith("batch-"):
        from .benchmark import collect, requests, reserve_cost, submit
        from .core import MODELS
        target=out/"benchmark"
        if args.command=="batch-plan":
            result={m:{"requests":args.cases*args.repeats*3,
                       "estimated_ceiling_usd":reserve_cost(list(requests(args.cases,args.repeats,m,args.start)),m)/1e6}
                    for m in MODELS.values()}
        else:
            with client(target) as api:
                if args.command=="batch-submit":
                    result={"manifest":str(submit(api,budget,target,args.cases,args.repeats,args.tag,start=args.start))}
                else:
                    data=collect(api,budget,target,args.tag)
                    result={m:{k:v for k,v in row.items() if k!="records"} for m,row in data.items()}
    elif args.command.startswith("vision"):
        from .vision_eval import canary, run_vision
        target=out/"vision"
        with client(target/"canary") as api:
            checked=canary(api,budget,target)
        if not all(row["passed"] for row in checked.values()):
            parser.error("The live image-delivery canary failed. Inspect vision/canary.json.")
        if args.command=="vision-canary":
            result=checked
        else:
            destination=out/("vision-corpus" if args.manifest else "vision-geometry")
            result=run_vision(budget,destination,args.cases,args.workers,args.manifest,start=args.start)
    else:
        from .voice_eval import prepare, run_voice
        target=out/"voice-websocket"
        with client(target/"tts") as api:
            prepare(api,budget,target)
        result=asyncio.run(run_voice(target,budget,args.sessions,args.workers,args.turns,start=args.start))
    print(json.dumps(result,indent=2))
    if result.get("failures",0) or ("passed" in result and result["passed"]<result["sessions"]):
        return 1
    return 0

if __name__=="__main__":
    raise SystemExit(main())

