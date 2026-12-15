from __future__ import annotations
import base64, io, json, os, re, secrets, time, zipfile
from collections import Counter
from pathlib import PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from flask import Flask, jsonify, render_template, request
from flask_cors import CORS

app=Flask(__name__)
CORS(app, resources={r"/api/*":{"origins":["https://aronnachy-cyber.github.io","https://gitscope-frontend-10b5.onrender.com"]}})
app.config["MAX_CONTENT_LENGTH"]=30*1024*1024
MAX_FILES=3000
MAX_PREVIEW=700_000
MAX_EXPANDED=120*1024*1024
SKIP={".git",".venv","venv","node_modules","__pycache__","dist","build",".next",".idea",".gradle","vendor"}
EXT={".py":"Python",".js":"JavaScript",".jsx":"JavaScript",".mjs":"JavaScript",".ts":"TypeScript",".tsx":"TypeScript",".html":"HTML",".css":"CSS",".scss":"SCSS",".java":"Java",".kt":"Kotlin",".go":"Go",".rs":"Rust",".c":"C",".h":"C/C++",".cpp":"C++",".hpp":"C++",".cs":"C#",".php":"PHP",".rb":"Ruby",".swift":"Swift",".dart":"Dart",".json":"JSON",".md":"Markdown",".yml":"YAML",".yaml":"YAML",".toml":"TOML",".xml":"XML",".sh":"Shell",".sql":"SQL",".vue":"Vue",".svelte":"Svelte",".r":"R",".lua":"Lua",".tf":"Terraform"}
SESSIONS={}
def norm(p):
    return "/".join(x for x in PurePosixPath(str(p).replace("\\","/").lstrip("/")).parts if x not in ("",".",".."))
def ignored(p): return any(x in SKIP for x in PurePosixPath(p).parts)
def language(p):
    n=PurePosixPath(p).name
    return "Docker" if n=="Dockerfile" else "Make" if n in ("Makefile","GNUmakefile") else EXT.get(PurePosixPath(p).suffix.lower(),"Other")
def build_result(name,entries):
    files=[];seen=set()
    for x in entries[:MAX_FILES]:
        p=norm(x.get("path",""))
        if not p or p in seen or ignored(p) or x.get("type")=="tree": continue
        seen.add(p)
        try: size=max(0,int(x.get("size",0) or 0))
        except (ValueError,TypeError): size=0
        files.append({"path":p,"name":PurePosixPath(p).name,"size":size,"language":language(p),"sha":x.get("sha","")})
    files.sort(key=lambda x:x["path"].lower())
    langs=Counter(x["language"] for x in files if x["language"]!="Other")
    folders={"/".join(f["path"].split("/")[:i]) for f in files for i in range(1,len(f["path"].split("/")))}
    return {"repo":name,"files":files,"file_count":len(files),"folder_count":len(folders),"total_bytes":sum(f["size"] for f in files),"languages":[{"name":k,"files":v} for k,v in langs.most_common(12)],"largest":sorted(files,key=lambda x:x["size"],reverse=True)[:10]}
def parse_url(url):
    m=re.match(r"^(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)(?:/.*)?$",str(url).strip(),re.I)
    if not m: raise ValueError("Enter a valid GitHub repository URL.")
    return m.group(1),m.group(2).removesuffix(".git")
def gh(url):
    headers={"User-Agent":"GitScope/2.0","Accept":"application/vnd.github+json"}
    token=os.environ.get("GITHUB_TOKEN","").strip()
    if token:
        headers["Authorization"]="Bearer "+token
    req=Request(url,headers=headers)
    try:
        with urlopen(req,timeout=18) as r: return json.loads(r.read().decode())
    except HTTPError as e:
        # A fine-grained token may not include this public repository.
        # Retry anonymously so public repositories remain scannable.
        if token and e.code == 404:
            fallback=Request(url,headers={"User-Agent":"GitScope/2.0","Accept":"application/vnd.github+json"})
            with urlopen(fallback,timeout=18) as r: return json.loads(r.read().decode())
        raise
def api(o,r,path=""): return gh("https://api.github.com/repos/"+quote(o)+"/"+quote(r)+"/"+path)
def gh_file(o,r,b,p):
    x=gh("https://api.github.com/repos/"+quote(o)+"/"+quote(r)+"/contents/"+quote(p,safe="/")+"?ref="+quote(b))
    if x.get("type")!="file" or x.get("size",0)>MAX_PREVIEW: raise ValueError("File is too large or cannot be previewed.")
    return base64.b64decode(x.get("content",""))
def dependencies(files,reader):
    manifests={"package.json":"npm","requirements.txt":"pip","pyproject.toml":"Python project","Pipfile":"pipenv","Cargo.toml":"Cargo","go.mod":"Go modules","Gemfile":"Bundler","composer.json":"Composer","pom.xml":"Maven","build.gradle":"Gradle","build.gradle.kts":"Gradle","pubspec.yaml":"Pub"}
    out=[]
    for f in files:
        name=PurePosixPath(f["path"]).name
        if name not in manifests: continue
        try:
            raw=reader(f["path"])
            if raw is None: continue
            text=raw.decode("utf-8","replace") if isinstance(raw,bytes) else raw
            deps=[]
            if name=="package.json":
                d=json.loads(text)
                for section in ("dependencies","devDependencies","peerDependencies","optionalDependencies"):
                    for k,v in (d.get(section) or {}).items(): deps.append({"name":k,"version":str(v),"type":section})
            elif name=="requirements.txt":
                for line in text.splitlines():
                    m=re.match(r"\s*([A-Za-z0-9_.-]+)\s*(.*)",line)
                    if m and not line.lstrip().startswith(("#","-")): deps.append({"name":m.group(1),"version":m.group(2)[:50],"type":"dependency"})
            else:
                for line in text.splitlines():
                    m=re.match(r"""^\s*["']?([A-Za-z0-9_./@:-]+)["']?\s*(?:=|:|\s)\s*["']?([^"'\s,]+)?""",line.strip())
                    if m and not line.strip().startswith(("#","//","[","}","<")): deps.append({"name":m.group(1),"version":(m.group(2) or "")[:50],"type":"dependency"})
            out.append({"file":f["path"],"manager":manifests[name],"count":len(deps),"dependencies":deps[:150]})
        except (ValueError,TypeError,KeyError): out.append({"file":f["path"],"manager":manifests[name],"count":0,"dependencies":[],"warning":"Could not parse manifest."})
    return out
@app.get("/")
def index(): return render_template("index.html")
@app.get("/health")
def health(): return jsonify(status="ok",service="GitScope",version="2.0.0")
@app.post("/api/analyze/github")
def analyze_github():
    d=request.get_json(silent=True) or {}
    try:
        o,r=parse_url(d.get("url","")); meta=api(o,r); branch=meta.get("default_branch") or "main"
        tree=api(o,r,"git/trees/"+quote(branch,safe="")+"?recursive=1")
        if tree.get("truncated"): return jsonify(error="GitHub truncated this repository tree. Try a smaller repository."),413
        result=build_result(o+"/"+r,tree.get("tree",[]))
        result.update(description=meta.get("description") or "No description provided.",branch=branch,github_url=meta.get("html_url"),stars=meta.get("stargazers_count",0),source="github")
        result["dependencies"]=dependencies(result["files"],lambda p:gh_file(o,r,branch,p))
        try:
            cs=api(o,r,"commits?per_page=8")
            result["commits"]=[{"sha":c.get("sha","")[:7],"message":(c.get("commit",{}).get("message") or "").splitlines()[0][:120],"author":(c.get("commit",{}).get("author") or {}).get("name","Unknown"),"date":(c.get("commit",{}).get("author") or {}).get("date",""),"url":c.get("html_url","")} for c in cs]
        except Exception: result["commits"]=[]
        try: result["branches"]=[b.get("name","") for b in api(o,r,"branches?per_page=30")]
        except Exception: result["branches"]=[]
        try: result["contributors"]=[{"login":c.get("login","Unknown"),"contributions":c.get("contributions",0),"avatar":c.get("avatar_url",""),"url":c.get("html_url","")} for c in api(o,r,"contributors?per_page=8")]
        except Exception: result["contributors"]=[]
        return jsonify(result)
    except HTTPError as e:
        if e.code==404: return jsonify(error="Repository not found or private. GitScope supports public repositories."),404
        if e.code==403: return jsonify(error="GitHub API rate limit reached. Try again later."),429
        return jsonify(error="GitHub returned HTTP "+str(e.code)+"."),502
    except (ValueError,AttributeError,TypeError) as e: return jsonify(error=str(e)),400
    except (URLError,TimeoutError): return jsonify(error="Could not reach GitHub. Check your connection."),502

@app.post("/api/analyze/github/stream")
def analyze_github_stream():
    from flask import Response, stream_with_context
    d=request.get_json(silent=True) or {}
    def event(kind,payload):
        return "event: "+kind+"\ndata: "+json.dumps(payload,separators=(",",":"))+"\n\n"
    @stream_with_context
    def generate():
        try:
            yield event("stage",{"message":"Connecting to GitHub…"})
            o,r=parse_url(d.get("url","")); meta=api(o,r); branch=meta.get("default_branch") or "main"
            yield event("meta",{"repo":o+"/"+r,"description":meta.get("description") or "No description provided.","branch":branch,"github_url":meta.get("html_url"),"stars":meta.get("stargazers_count",0)})
            yield event("stage",{"message":"Fetching the repository's real Git tree…"})
            tree=api(o,r,"git/trees/"+quote(branch,safe="")+"?recursive=1")
            if tree.get("truncated"):
                yield event("failure",{"error":"GitHub truncated this repository tree. Try a smaller repository."}); return
            raw=[x for x in tree.get("tree",[]) if x.get("type")!="tree" and norm(x.get("path","")) and not ignored(norm(x.get("path","")))]
            raw=raw[:MAX_FILES]; files=[]
            total=len(raw)
            for start in range(0,total,20):
                batch=raw[start:start+20]
                partial=build_result(o+"/"+r,files+batch)["files"]
                files.extend(batch)
                yield event("progress",{"processed":len(files),"total":total,"files":partial})
            result=build_result(o+"/"+r,raw)
            result.update(description=meta.get("description") or "No description provided.",branch=branch,github_url=meta.get("html_url"),stars=meta.get("stargazers_count",0),source="github")
            yield event("stage",{"message":"Inspecting dependency manifests…","processed":total,"total":total})
            result["dependencies"]=dependencies(result["files"],lambda p:gh_file(o,r,branch,p))
            yield event("stage",{"message":"Loading Git activity…","processed":total,"total":total})
            try:
                cs=api(o,r,"commits?per_page=8")
                result["commits"]=[{"sha":c.get("sha","")[:7],"message":(c.get("commit",{}).get("message") or "").splitlines()[0][:120],"author":(c.get("commit",{}).get("author") or {}).get("name","Unknown"),"date":(c.get("commit",{}).get("author") or {}).get("date",""),"url":c.get("html_url","")} for c in cs]
            except Exception: result["commits"]=[]
            try: result["branches"]=[b.get("name","") for b in api(o,r,"branches?per_page=30")]
            except Exception: result["branches"]=[]
            try: result["contributors"]=[{"login":c.get("login","Unknown"),"contributions":c.get("contributions",0),"avatar":c.get("avatar_url",""),"url":c.get("html_url","")} for c in api(o,r,"contributors?per_page=8")]
            except Exception: result["contributors"]=[]
            yield event("complete",result)
        except HTTPError as e:
            msg="Repository not found or private." if e.code==404 else "GitHub API rate limit reached." if e.code==403 else "GitHub returned HTTP "+str(e.code)+"."
            yield event("failure",{"error":msg})
        except (ValueError,AttributeError,TypeError) as e: yield event("failure",{"error":str(e)})
        except (URLError,TimeoutError): yield event("failure",{"error":"Could not reach GitHub. Check your connection."})
        except Exception: yield event("failure",{"error":"Unexpected scan error. Please try again."})
    return Response(generate(),mimetype="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@app.post("/api/analyze/zip")
def analyze_zip():
    up=request.files.get("archive")
    if not up or not up.filename.lower().endswith(".zip"): return jsonify(error="Choose a .zip archive."),400
    try:
        raw=up.read(); entries=[]; contents={}; total=0
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for info in z.infolist():
                p=norm(info.filename)
                if not p or info.is_dir() or ignored(p): continue
                if info.flag_bits&1: return jsonify(error="Encrypted ZIP files are not supported."),400
                total+=info.file_size
                if total>MAX_EXPANDED: return jsonify(error="Archive expands beyond the 120 MB safety limit."),413
                if len(entries)>=MAX_FILES: break
                entries.append({"path":p,"size":info.file_size,"type":"blob"})
                if info.file_size<=MAX_PREVIEW: contents[p]=z.read(info)
        result=build_result(up.filename.rsplit(".",1)[0],entries); token=secrets.token_urlsafe(24); now=time.time()
        for k,v in list(SESSIONS.items()):
            if now-v["created"]>1800: SESSIONS.pop(k,None)
        while len(SESSIONS)>=24: SESSIONS.pop(min(SESSIONS,key=lambda k:SESSIONS[k]["created"]),None)
        SESSIONS[token]={"created":now,"files":contents}
        result.update(description="Uploaded local repository archive",branch="Local ZIP",source="local",preview_token=token,commits=[],branches=[],contributors=[])
        result["dependencies"]=dependencies(result["files"],lambda p:contents.get(p))
        return jsonify(result)
    except zipfile.BadZipFile: return jsonify(error="That file is not a valid ZIP archive."),400
    except (OSError,RuntimeError,EOFError): return jsonify(error="Could not safely read this ZIP archive."),400
@app.post("/api/file")
def file_preview():
    d=request.get_json(silent=True) or {}; raw_path=str(d.get("path","")); p=norm(raw_path)
    if ".." in raw_path.replace("\\","/").split("/"): return jsonify(error="Invalid file path."),400
    if not p or ignored(p): return jsonify(error="Invalid file path."),400
    if d.get("source")=="local":
        s=SESSIONS.get(d.get("token",""))
        if not s or time.time()-s["created"]>1800: return jsonify(error="Local preview expired. Upload the ZIP again."),410
        raw=s["files"].get(p)
        if raw is None: return jsonify(error="File unavailable or larger than the preview limit."),404
        return jsonify(path=p,content=raw.decode("utf-8","replace"))
    if d.get("source")=="github":
        try:
            o,r=parse_url(d.get("url","")); raw=gh_file(o,r,d.get("branch","main"),p)
            return jsonify(path=p,content=raw.decode("utf-8","replace"))
        except HTTPError as e: return jsonify(error="Could not load this GitHub file."),404 if e.code==404 else 502
        except (ValueError,URLError,TimeoutError) as e: return jsonify(error=str(e) or "Could not load file."),400
    return jsonify(error="Unknown repository source."),400
@app.errorhandler(413)
def too_large(_): return jsonify(error="Upload too large. Maximum ZIP size is 30 MB."),413
if __name__=="__main__": app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)),debug=False)
