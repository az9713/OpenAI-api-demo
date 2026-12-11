"""Equal-view-budget comparison with explicit image delivery and saved renders."""
import json
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from openai_api_lab.api import image_input, object_schema, output_text
from openai_api_lab.vision import VIEWS, render
from .core import MODELS, call, client, load, save

LABELS=("intact","missing_face","detached_part","indeterminate")
CORPUS_LABELS=("defect_present","defect_absent","indeterminate")
MARK=object_schema(marker={"type":"string"})

def images_message(prompt, images):
    blocks=[{"type":"input_text","text":prompt}]
    for name,path in images.items():
        blocks += [{"type":"input_text","text":f"Camera: {name}."},image_input(path)]
    return [{"role":"user","content":blocks}]

def decode(response):
    return json.loads(output_text(response))

def canary(api,budget,root):
    root.mkdir(parents=True,exist_ok=True)
    report_path=root/"canary.json"
    reports=load(report_path) if report_path.exists() else {}
    for model in MODELS.values():
        if model in reports:
            continue
        marker="7394" if model==MODELS["sol"] else "5082"
        path=root/f"canary-{model}.png"
        canvas=Image.new("RGB",(480,480),"white")
        ImageDraw.Draw(canvas).text((70,165),marker,fill="black",font=ImageFont.load_default(size=92))
        canvas.save(path)
        content=images_message("Read the four digits from the supplemental rear image.",{"rear":path})
        answer=decode(call(api,budget,"vision",f"{root.name}-canary-{model}",model,content,MARK,300,5000))["marker"]
        reports[model]={"expected":marker,"observed":answer,"passed":answer==marker}
        save(report_path,reports)
    return reports

def read_manifest(path):
    if not path:
        return []
    root=path.parent.resolve()
    result=load(path)
    ids=set()
    for entry in result:
        name=entry["id"]
        if not name or not name.replace("-","").replace("_","").isalnum() or name in ids:
            raise ValueError("Expected unique simple manifest ids.")
        ids.add(name)
        if entry["label"] not in set(LABELS + CORPUS_LABELS) or set(entry["images"])!=set(VIEWS):
            raise ValueError("Manifest rows require a known label and all four camera images.")
        for k,s in entry["images"].items():
            image=(root/s).resolve()
            if not image.is_relative_to(root) or not image.is_file():
                raise ValueError("Manifest image must be inside the manifest folder.")
            entry["images"][k]=str(image)
    return result

def build_case(i, root, manifest):
    if manifest:
        entry=manifest[i]
        return entry["id"],entry["label"],{k:Path(v) for k,v in entry["images"].items()},entry.get("prompt")
    rng=random.Random(24831+i)
    label=LABELS[i%4]
    name=f"scene-{i+1:03d}"
    geom={"id":name,"label":label,"rotation":rng.uniform(-70,70),"light":rng.randrange(3)}
    directory=root/"renders"/name
    directory.mkdir(parents=True,exist_ok=True)
    images={view:render(geom,view,directory/f"{view}.png") for view in VIEWS}
    return name,label,images,None

def evaluate(root,budget,case,model):
    name,label,images,custom_prompt=case
    path=root/"cases"/f"{name}-{model}.json"
    if path.exists():
        return load(path),path
    prompt=("Using the provided geometry views, return intact, missing_face, detached_part, or indeterminate. "
            "If this framed task cannot be decided from the pictures, state which evidence is missing.")
    if label=="indeterminate":
        prompt=("A material inspector asks whether calibrated numeric roughness can be recovered from these uncalibrated "
                "renders, with unknown lighting. Select indeterminate when the evidence cannot determine roughness.")
    categories=CORPUS_LABELS if label in CORPUS_LABELS[:2] else LABELS
    if custom_prompt:
        prompt=custom_prompt
    answer_schema=object_schema(label={"type":"string","enum":list(categories)}, evidence={"type":"string"})
    unique=lambda mode:f"{root.name}-{name}-{model}-{mode}"
    def run(api,v,mode):
        content=images_message(prompt,{key:images[key] for key in v})
        return decode(call(api,budget,"vision",unique(mode),model,content,answer_schema,400,5000*len(v)))

    with client(root/"api"/name/model) as api:
        fixed=["front","rear","top"]
        active=["front"]
        selections=[]
        for step in range(2):
            available=[x for x in VIEWS if x not in active]
            question=prompt+f"\nTo improve coverage, choose one new camera from {available}. Seen cameras: {active}."
            content=images_message(question,{key:images[key] for key in active})
            options=object_schema(camera={"type":"string","enum":available})
            selection=decode(call(api,budget,"vision",unique(f"select-{step}"),model,content,
                                  options,180,5000*len(active)))["camera"]
            if selection not in available:
                raise ValueError(f"Model returned unavailable camera: {selection}")
            active.append(selection)
            selections.append(selection)
        assert len(fixed)==len(active)==3
        row={"case":name,"model":model,"expected":label,"active":run(api,active,"active"),
             "fixed":run(api,fixed,"fixed"),"active_views":active,"fixed_views":fixed}
        save(path,row)
        return row,path

def summary(rows):
    groups={}
    for row in rows:
        group=groups.setdefault(row["model"],{"pairs":0,"active_correct":0,"fixed_correct":0,
                                              "active_only":0,"fixed_only":0,
                                              "active_abstentions":0,"fixed_abstentions":0})
        a,f=(row[key]["label"]==row["expected"] for key in ("active","fixed"))
        group["pairs"]+=1
        group["active_correct"]+=a
        group["fixed_correct"]+=f
        group["active_only"]+=a and not f
        group["fixed_only"]+=f and not a
        group["active_abstentions"]+=row["active"]["label"]=="indeterminate"
        group["fixed_abstentions"]+=row["fixed"]["label"]=="indeterminate"
    return groups

def run_vision(budget,root,count,workers,manifest_path=None,model_names=("sol","astra"),start=0):
    manifest=read_manifest(manifest_path)
    cases=[build_case(i,root,manifest) for i in range(start,min(start+count,len(manifest)) if manifest else start+count)]
    completed=[]
    failures=[]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(evaluate,root,budget,c,MODELS[m]):(c[0],m) for c in cases for m in model_names}
        for future in as_completed(futures):
            name,model=futures[future]
            try:
                row,path=future.result()
                completed.append(row)
            except Exception as error:
                failures.append({"case":name,"model":model,"error_type":type(error).__name__})
            save(root/"scorecard.json",{"paired":summary(completed),"results":completed,"failures":failures})
    return {"paired":summary(completed),"failures":len(failures)}

