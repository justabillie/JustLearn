"""Question types shared by formal test authoring, snapshots and grading."""
import json,unicodedata
TYPES=("mcq","true_false","multiple","matching","fill","short","essay")
def normalize(v):return unicodedata.normalize("NFKC",str(v)).strip().casefold()
def author(form):
    kind=form.get("kind","mcq")
    if kind not in TYPES:raise ValueError("Unknown question type.")
    lines=[x.strip() for x in form.get("options","").splitlines() if x.strip()]
    if form.get("builder")=="1":
        choices=[x.strip() for x in form.getlist("choice")]
        lines=[x for x in choices if x]
        if kind=="matching":
            lines=[a.strip()+" | "+b.strip() for a,b in zip(form.getlist("left"),form.getlist("right")) if a.strip() or b.strip()]
        if kind in ("mcq","multiple"):
            chosen=form.getlist("correct_choice")
            if any(not x.isdigit() or int(x)>=len(choices) or not choices[int(x)] for x in chosen):
                raise ValueError("Choose a correct answer from the filled choices.")
            indices=[sum(bool(v) for v in choices[:int(x)+1]) for x in chosen]
            raw=",".join(str(i) for i in indices)
    if kind in ("mcq","true_false","multiple"):
        options=["True","False"] if kind=="true_false" else lines
        if not 2<=len(options)<=6 or len(set(options))!=len(options) or any(len(x)>1000 for x in options):raise ValueError("Enter 2–6 distinct choices.")
        raw=raw if form.get("builder")=="1" and kind in ("mcq","multiple") else form.get("key","").strip() or form.get("correct","1")
        if form.get("builder")=="1" and kind in ("mcq","multiple") and not raw: raise ValueError("Choose a correct answer.")
        keys=sorted(set(int(x.strip())-1 for x in raw.split(",")))
        if not keys or min(keys)<0 or max(keys)>=len(options) or (kind!="multiple" and len(keys)!=1):raise ValueError("Enter valid correct choice numbers.")
        if kind=="mcq":return options,keys[0]
        return dict(kind=kind,options=options,key=keys if kind=="multiple" else keys[0]),0
    if kind=="matching":
        pairs=[tuple(x.strip() for x in line.split("|",1)) for line in lines]
        if not 2<=len(pairs)<=8 or any(len(p)!=2 or not all(p) or any(len(x)>500 for x in p) for p in pairs) or len({p[0] for p in pairs})!=len(pairs) or len({p[1] for p in pairs})!=len(pairs):raise ValueError("Enter 2–8 distinct left | right pairs.")
        return dict(kind=kind,pairs=pairs),0
    if kind=="essay":return dict(kind=kind,key=form.get("key","")[:4000]),0
    keys=[normalize(x) for x in form.get("key","").splitlines() if x.strip()]
    if not keys or any(len(x)>500 for x in keys):raise ValueError("Enter accepted answers, one per line.")
    return dict(kind=kind,key=keys),0
def snapshot(q,rng,manual):
    raw=json.loads(q["options"]);kind=raw.get("kind","mcq") if isinstance(raw,dict) else "mcq"
    item=dict(qid=q["id"],prompt=q["prompt"],image=bool(q["image"]),kind=kind,manual=bool(manual or kind=="essay"))
    if kind in ("mcq","true_false","multiple"):
        options=raw["options"] if isinstance(raw,dict) else raw
        order=list(range(len(options)))
        if isinstance(raw,dict) and "source" in raw:
            item["source"]=raw["source"]
        else: rng.shuffle(order)
        key=raw["key"] if isinstance(raw,dict) else q["correct"]
        item.update(options=[options[i] for i in order],correct=sorted(order.index(i) for i in key) if kind=="multiple" else order.index(key))
    elif kind=="matching":
        pairs=raw["pairs"];order=list(range(len(pairs)));rng.shuffle(order)
        item.update(left=[p[0] for p in pairs],options=[pairs[i][1] for i in order],correct=[order.index(i) for i in range(len(pairs))])
    else:item.update(options=[],correct=raw["key"])
    return item
def read_answer(item,form):
    kind=item.get("kind","mcq")
    if kind in ("mcq","true_false"):
        n=form.get("selected",type=int);return n if n is not None and 0<=n<len(item["options"]) else None
    if kind=="multiple":
        vals=sorted(set(form.getlist("selected",type=int)))
        return vals if vals and all(0<=v<len(item["options"]) for v in vals) else None
    if kind=="matching":
        vals=[form.get("match_"+str(i),type=int) for i in range(len(item["left"]))]
        return vals if all(v is not None and 0<=v<len(item["options"]) for v in vals) else None
    text=form.get("text_answer","").strip()
    return text[:4000 if kind=="essay" else 500] if text else None
def correct(item,answer):
    kind=item.get("kind","mcq")
    if answer is None or kind=="essay":return False
    if kind in ("fill","short"):return normalize(answer) in item["correct"]
    return answer==item["correct"]
def display_answer(item,value):
    if value is None:return "Not answered"
    kind=item.get("kind","mcq")
    if kind in ("mcq","true_false"):return item["options"][value]
    if kind=="multiple":return ", ".join(item["options"][i] for i in value)
    if kind=="matching":return "; ".join(a+" → "+item["options"][i] for a,i in zip(item["left"],value))
    if isinstance(value,list):return " / ".join(str(x) for x in value)
    return str(value)
