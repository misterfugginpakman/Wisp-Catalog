#!/usr/bin/env python3
"""Validate curated data; monitor releases and discover candidates without auto-approving native code."""
import datetime, json, os, pathlib, re, sys, urllib.request, urllib.parse, urllib.error, time
ROOT=pathlib.Path(__file__).resolve().parents[1]
CAT=ROOT/"catalog/catalog.json"
REPO=re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
APP=re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_-]*){2,}$")
def read(url, github=False):
    headers={"User-Agent":"Wisp-Catalog/1","Accept":"application/json"}
    if github and os.environ.get("GH_TOKEN"): headers["Authorization"]="Bearer "+os.environ["GH_TOKEN"]
    req=urllib.request.Request(url,headers=headers)
    with urllib.request.urlopen(req,timeout=15) as f:
        raw=f.read(4*1024*1024+1)
    if len(raw)>4*1024*1024: raise ValueError("oversize response")
    return json.loads(raw)
def validate(data):
    assert data["schema"]==1 and 0<len(data["projects"])<=500
    ids=set()
    for p in data["projects"]:
        assert isinstance(p["id"],str) and 0<len(p["id"])<=80 and p["id"].lower() not in ids
        ids.add(p["id"].lower())
        assert isinstance(p["name"],str) and 0<len(p["name"])<=100
        assert isinstance(p["description"],str) and len(p["description"])<=500
        assert REPO.fullmatch(p["repository"]) and all(x not in {".",".."} for x in p["repository"].split("/"))
        assert p["category"] in {"Games","Applications"}
        assert p.get("collection") in {None,"Encore","Independent","Software"}
        assert p.get("trailerId") is None or re.fullmatch(r"[A-Za-z0-9_-]{11}",p["trailerId"])
        if p["repository"].lower().startswith("flathub/"): assert APP.fullmatch(p["repository"][8:])
    return data
def checked(url, github=False):
    try: return read(url,github),None
    except Exception as e: return None,str(e)[:160]
def main():
    data=validate(json.loads(CAT.read_text()))
    if "--validate" in sys.argv: print(f"Validated {len(data['projects'])} entries");return
    report={"checkedAt":datetime.datetime.now(datetime.timezone.utc).isoformat(),"projects":[],"candidates":[]}
    repos={p["repository"].lower() for p in data["projects"]}
    for p in data["projects"]:
        repo=p["repository"]
        if repo.lower().startswith("flathub/"):
            j,err=checked("https://flathub.org/api/v2/appstream/"+urllib.parse.quote(repo[8:],safe=""))
            row={"id":p["id"],"source":"Flathub","available":bool(j and j.get("id")==repo[8:]),"error":err}
        else:
            j,err=checked("https://api.github.com/repos/"+repo+"/releases/latest",True)
            row={"id":p["id"],"source":"GitHub","tag":j.get("tag_name") if j else None,"assets":[a.get("name") for a in j.get("assets",[]) if isinstance(a,dict)][:100] if j else [],"error":err}
        report["projects"].append(row)
        time.sleep(.15)
    for q in ["topic:recompilation topic:game","topic:decompilation topic:game","topic:recompiled"]:
        j,err=checked("https://api.github.com/search/repositories?"+urllib.parse.urlencode({"q":q,"sort":"updated","per_page":30}),True)
        if err: continue
        for x in j.get("items",[]):
            name=x.get("full_name","")
            if REPO.fullmatch(name) and name.lower() not in repos:
                repos.add(name.lower());report["candidates"].append({"repository":name,"description":str(x.get("description") or "")[:500],"url":x.get("html_url"),"review":"Required"})
    out=ROOT/"reports";out.mkdir(exist_ok=True)
    (out/"latest.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print(f"Checked {len(report['projects'])} entries; {len(report['candidates'])} candidates require review")
if __name__=="__main__": main()
