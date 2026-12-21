"""Public realistic story archive. Only the writing studio CLI publishes."""
import argparse
import base64
import json
import os
import re
import hashlib
from pathlib import Path
from uuid import uuid4


def check(doc):
    if not isinstance(doc, dict) or doc.get("format") != "real-v1":
        raise ValueError("需要 real-v1 写实案例")
    if doc.get("kind") not in ("原片拆解", "改编", "原创"):
        raise ValueError("请标注来源类型")
    parts = doc["parts"]
    if not isinstance(parts, list) or len(parts) != 8 or not all(
        isinstance(s, str) and s.strip() for s in [doc["source"], doc["plot"], doc["script"], *parts]
    ):
        raise ValueError("请补齐来源、剧情线、剧本和八项拆解")
    if "【导演模式】创意视觉" in doc["script"] or re.search(r"【视觉 M\d+】", doc["script"]):
        raise ValueError("创意视觉请使用独立物料库")
    if not isinstance(doc["photos"], list):
        raise ValueError("photos")
    for photo in doc["photos"]:
        if not isinstance(photo,dict) or not isinstance(photo["caption"], str) or not isinstance(photo["image"],str) or not base64.b64decode(photo["image"], validate=True).startswith(b"\xff\xd8\xff"):
            raise ValueError("仅接受带说明的 JPEG 截图")
    doc=dict(doc,photos=[dict(caption=x["caption"],image=x["image"]) for x in doc["photos"]])
    return {k:doc[k] for k in ("format","source","kind","plot","parts","script","photos")}


def key(doc):
    return hashlib.sha256(doc["script"].strip().encode()).hexdigest()


def publish(root, doc, name):
    item = check(doc)
    name = name.strip()
    if not name or name in ("待命名", "未命名"):
        raise ValueError("需用户命名")
    item.update(id=key(item), name=name)
    root.mkdir(exist_ok=True, parents=True)
    target = root / (item["id"]+".json")
    if target.exists():
        if json.loads(target.read_bytes()) == item:
            return item
        raise ValueError("此剧本已归档，保留原案例")
    temp = root / (uuid4().hex+".part")
    try:
        temp.write_text(json.dumps(item, ensure_ascii=False), encoding="utf8")
        if os.name == "nt":
            temp.rename(target)  # Windows refuses overwriting an existing target.
        else:
            os.link(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    return item


def catalog(root):
    rows, errors = [], 0
    for path in root.glob("*.json"):
        try:
            doc = json.loads(path.read_bytes())
            item = check(doc)
            if key(item) != path.stem or not isinstance(doc["name"], str) or not doc["name"].strip():
                raise ValueError("bad record")
            rows.append(dict(item, name=doc["name"], id=path.stem))
        except (ValueError, KeyError, TypeError, OSError):
            errors += 1
    rows.sort(key=lambda r:(r["name"],r["kind"]!="原片拆解",r["source"]))
    return {"cases":rows, "errors":errors}


import ctypes,hashlib,json,os,re,time,uuid,urllib.request,threading
def sha(data):return hashlib.sha256(data).hexdigest()
def safe(h):
 if not re.fullmatch('[a-f0-9]{64}',h):raise ValueError('digest')
 return h
def put(p,data):
 p.parent.mkdir(parents=True,exist_ok=True)
 tmp=p.with_name(uuid.uuid4().hex+'.part')
 try:
  tmp.write_bytes(data);os.replace(tmp,p)
 finally:tmp.unlink(missing_ok=True)
def dp(raw,enc):
 class B(ctypes.Structure):_fields_=[('n',ctypes.c_ulong),('p',ctypes.c_void_p)]
 buf=ctypes.create_string_buffer(raw);a=B(len(raw),ctypes.addressof(buf));b=B()
 fn=ctypes.windll.crypt32.CryptProtectData if enc else ctypes.windll.crypt32.CryptUnprotectData
 if not fn(ctypes.byref(a),None,None,None,None,1,ctypes.byref(b)):raise OSError('credential')
 try:return ctypes.string_at(b.p,b.n)
 finally:ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(b.p))
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args):return None
import threading, time, urllib.error
API="https://api.github.com/repos/guangxuezhang/realistic-drama-studio"
INDEX="real-index.json"
def encode(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()

def github(token):
    opener=urllib.request.build_opener(NoRedirect)
    def call(path="",payload=None,raw=False):
        if payload and not token:raise ValueError("read only")
        req=urllib.request.Request(API+path, data=encode(payload) if payload else None,
            method="PUT" if payload else "GET",
            headers={**({"Authorization":"Bearer "+token} if token else {}),"User-Agent":"GW-Real",
                     "Accept":"application/vnd.github.raw+json" if raw else "application/vnd.github+json",
                     "Content-Type":"application/json","Cache-Control":"no-cache"})
        with opener.open(req,timeout=40) as res:
            b=res.read(24*1024*1024+1)
            if len(b)>24*1024*1024:raise ValueError("size")
            return b if raw else json.loads(b)
    meta=call()
    if meta["private"] is not False or meta["full_name"]!="guangxuezhang/realistic-drama-studio":
        raise ValueError("public only")
    return call

def contents(name):return '/contents/'+name
def send(call,name,data,revision=None):
    body=dict(message="Archive approved drama material",content=base64.b64encode(data).decode())
    if revision:body["sha"]=revision
    call(contents(name),body)
    if call(contents(name),raw=True)!=data:raise ValueError("readback")

def validate_codes(codes):
    if not isinstance(codes,dict):raise ValueError("codes")
    for k,v in codes.items():
        safe(k)
        if not isinstance(v,str) or not re.fullmatch(r"XS[0-9]{3,10}",v) or v!=f"XS{int(v[2:]):03d}" or v=="XS000":
            raise ValueError("invalid code")
    if len(set(codes.values()))!=len(codes):raise ValueError("duplicate code")
    return codes

def codes_for(root):
    path=root/"numbers.map"
    return validate_codes(json.loads(path.read_bytes())) if path.exists() else {}

def numbered(root):
    result=catalog(root)
    codes=codes_for(root)
    for row in result["cases"]:
        row["code"]=codes.get(row["id"],"LOCAL-"+row["id"][:12].upper())
    return result

def by_code(root,value):
    value=value.strip().upper()
    match=re.fullmatch(r"(?:XS[- ]?)?([0-9]{1,10})",value)
    if match:value=f"XS{int(match[1]):03d}"
    rows=[r for r in numbered(root)["cases"] if r["code"]==value]
    if len(rows)!=1:raise ValueError("编号不存在或不唯一，请同步后核对。")
    return rows[0]

def exchange(root,call,writer):
    index={}
    revision=None
    try:
        info=call(contents(INDEX))
        revision=info["sha"]
        index=json.loads(base64.b64decode(info["content"]))
        if index["format"]!="real-2":raise ValueError("version")
        remote=index["cases"]
    except urllib.error.HTTPError as ex:
        if not writer or ex.code!=404:raise
        remote={}
    if not isinstance(remote,dict):raise ValueError("cases")
    codes=validate_codes(index.get("codes",{})).copy()
    if codes.keys()-remote.keys():raise ValueError("unknown case")
    if any(codes.get(k)!=v for k,v in codes_for(root).items()):raise ValueError("编号变动，保留原映射")
    local=catalog(root)
    if local["errors"]:raise ValueError("local")
    current={r["id"]:sha(encode(r)) for r in local["cases"]}
    for k,h in remote.items():
        safe(k);safe(h)
        if current.get(k)==h:continue
        if k in current:raise ValueError("conflict")
        b=call(contents(h+".json"),raw=True)
        if sha(b)!=h:raise ValueError("hash")
        row=json.loads(b)
        if key(check(row))!=k or row["id"]!=k or not isinstance(row["name"],str):raise ValueError("id")
        publish(root,row,row["name"])
    if writer:
        for r in local["cases"]:
            k=r["id"]
            if k in remote or not (root/"approved"/k).exists():continue
            h=current[k]
            try:
                if sha(call(contents(h+".json"),raw=True))!=h:raise ValueError("hash")
            except urllib.error.HTTPError as ex:
                if ex.code!=404:raise
                send(call,h+".json",encode(r))
        current={k:h for k,h in current.items() if (root/"approved"/k).exists()}
        combined={**remote,**current}
        last=max((int(v[2:]) for v in codes.values()),default=0)
        for k in sorted(combined.keys()-codes.keys()):
            last+=1
            codes[k]=f"XS{last:03d}"
        if current.keys()-remote.keys() or codes!=index.get("codes",{}):
            send(call,INDEX,encode(dict(format="real-2",cases=combined,codes=codes)),revision)
    put(root/"numbers.map",encode(codes))
    return len(remote.keys()|current.keys())

def run_sync(root):
    cred=root/"access.bin"

    try:
        cfg=json.loads(dp(cred.read_bytes(),False)) if cred.exists() else dict(role="reader",token="")
        exchange(root,github(cfg["token"]),cfg["role"]=="master")
        status="ok"
    except urllib.error.HTTPError as ex:status="HTTP "+str(ex.code)
    except Exception:status="error"
    put(root/"sync.state",encode(dict(status=status,at=int(time.time()))))
    return status

def register_real_library(app, data, origin):
    from fastapi import Request, HTTPException
    root=data/"library"/"real"
    lock=threading.Lock()
    def guard(request):
        if request.headers.get("X-GW-Library")!="real" or request.headers.get("origin",origin)!=origin:
            raise HTTPException(403)
    def periodic():
        while True:
            try:
                with lock:run_sync(root)
            except Exception:pass
            time.sleep(1800)
    threading.Thread(target=periodic,daemon=True).start()

    @app.get("/short-drama-api/library/real")
    def stories(request: Request):
        guard(request)
        state={"status":"local","role":"reader"}
        try:
            if (root/"access.bin").exists():
                state["role"]=json.loads(dp((root/"access.bin").read_bytes(),False))["role"]
            if (root/"sync.state").exists():state.update(json.loads((root/"sync.state").read_bytes()))
        except Exception:state["status"]="error"
        return dict(numbered(root),sync=state)

    @app.post("/short-drama-api/library/real/sync")
    def refresh(request: Request, body:dict):
        guard(request)
        with lock:
            return {"status":run_sync(root)}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["publish","search","review","master","sync","get"])
    parser.add_argument("value", nargs="?", default="")
    parser.add_argument("--name")
    parser.add_argument("--public",action="store_true")
    args = parser.parse_args()
    folder = Path(os.environ.get("LOCALAPPDATA",Path.home()/".local"/"share"))/"GuangWorkbench"/"library"/"real"
    if "#!sandbox" in str(folder).lower():
        parser.error("请在实际 Windows 用户环境中运行，避免误写隔离目录")
    if args.action=="master":
        import getpass
        token=getpass.getpass("GitHub Contents read/write (realistic-drama-studio only): ").strip()
        folder.mkdir(parents=True,exist_ok=True)
        call=github(token)
        put(folder/"access.bin",dp(encode(dict(role="master",token=token)),True))
        print(run_sync(folder))
    elif args.action=="sync":print(run_sync(folder))
    elif args.action=="get":
        try:row=by_code(folder,args.value)
        except ValueError as ex:parser.error(str(ex))
        print(json.dumps({k:v for k,v in row.items() if k!="photos"}|{"shots":[p["caption"] for p in row["photos"]]},ensure_ascii=False,indent=2))
    elif args.action == "search":
        for row in numbered(folder)["cases"]:
            if args.value in json.dumps({k:v for k,v in row.items() if k!="photos"},ensure_ascii=False):
                print(row["code"], row["name"], row["kind"], row["source"], row["plot"], *row["parts"], sep="\n")
    else:
        doc = check(json.loads(Path(args.value).read_bytes()))
        if args.action == "review":
            put(Path(args.value).resolve().parent/"pending"/(key(doc)+".json"),encode(doc))
            print(doc["plot"])
        else:
            if not args.name:
                parser.error("必须先取得用户指定的名称")
            if (folder/"access.bin").exists() and json.loads(dp((folder/"access.bin").read_bytes(),False))["role"]!="master":
                parser.error("只读设备")
            print(publish(folder,doc,args.name)["name"])
            if args.public:
                put(folder/"approved"/key(doc),b"public")
                print("sync",run_sync(folder) if (folder/"access.bin").exists() else "no publisher")
            else:print("local only")
            print(by_code(folder,codes_for(folder).get(key(doc),"LOCAL-"+key(doc)[:12].upper()))["code"])
