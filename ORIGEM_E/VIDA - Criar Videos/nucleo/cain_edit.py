"""Bounded CAIN R24 camera/transition synthesis. No new audio, media, models or commands."""
from pathlib import Path
from contextlib import closing
import os,json,hashlib,subprocess,sqlite3,copy,uuid
from . import motor
P=Path(__file__).parent/"cain_r24"
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
def run(path,data):
    n=Path(os.environ.get("ProgramFiles",r"C:\\Program Files"))/"nodejs/node.exe"
    if not n.is_file():raise ValueError("Node local não encontrado")
    for k,h in json.loads((P/"MANIFEST.json").read_text(encoding="utf8")).items():
        f=(P/k).resolve()
        if not f.is_relative_to(P.resolve()) or hashlib.sha256(f.read_bytes()).hexdigest()!=h:raise ValueError("CAIN integridade inválida")
    x=subprocess.run([str(n),str(path)],input=json.dumps(data),text=True,encoding="utf8",capture_output=True,timeout=8,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if x.returncode:raise ValueError("CAIN não produziu proposta válida")
    return json.loads(x.stdout)
def ident(plan,folders):
    p=motor.validar(plan,folders);p.pop("qualidade",None);return digest(p)
def choices(plan):return [(c["camera"],c["transicao"]) for c in plan["cenas"]]
def db_at(base):
    p=Path(base)/"cain-r24";p.mkdir(exist_ok=True,parents=True)
    db=sqlite3.connect(p/"vida-edit.sqlite",timeout=10)
    db.execute("CREATE TABLE IF NOT EXISTS proposals (receipt TEXT PRIMARY KEY, candidate TEXT, actions TEXT, rendered_hash TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS feedback (receipt TEXT PRIMARY KEY, rating REAL)")
    return db
def graph(db):
    rows=[{"receipt":rec,"roles":json.loads(actions),"positive":rating>=7} for rec,actions,rating in db.execute("SELECT p.receipt,p.actions,f.rating FROM proposals p JOIN feedback f ON f.receipt=p.receipt WHERE p.rendered_hash IS NOT NULL ORDER BY f.rowid DESC LIMIT 500")]
    return run(Path(__file__).with_name("cain_edit_graph.cjs"),{"rows":rows})
def alternatives(base,plan,folders,known,n):
    if not folders:raise ValueError("Escopo de imagens obrigatório")
    p=motor.validar(plan,folders);m=len(p["cenas"]);n=max(0,min(8,int(n)))
    if not n or not 1<=m<=8:return []
    old=choices(p);seen={ident(plan,folders)}
    for v in known:
        try:seen.add(ident(v["plano"],folders))
        except ValueError:pass
    with closing(db_at(base)) as db,db:
        g=graph(db);scores=g["scores"];actions=[];mapping={}
        for i,(cam,tr) in enumerate(old):
            cams=[c for c in ("fixa","zoom_in","pan","zoom_out","tilt") if c in motor.CAMERAS and c!=cam]
            ts=["corte"] if i==0 else ["dissolver","deslizar","corte"]
            candidates=[(cam,"corte" if i==0 else tr),(cams[i%len(cams)],ts[0]),(cams[(i+1)%len(cams)],ts[-1])]
            for j,(c,t) in sorted(enumerate(candidates),key=lambda jt:(-scores.get(jt[1][0]+"_"+jt[1][1],0),jt[0])):
                aid=f"s{i}_o{j}";role=c+"_"+t;change=int((c,t)!=(cam,tr));mapping[aid]=(i,c,t,change)
                actions.append({"id":aid,"role":role,"requires":[[0,i,i]],"delta":[[0,1]]+([[1,1]] if change else []),"assign":[[i+2,j+1]]})
        req={"version":3,"goal":"plan","id":"vida-"+digest(old)[:16],"context":{"domain":"vida_edit","initial":[0]*(m+2),"limits":[m,m]+[3]*m,"target":[[0,m,m],[1,1,m]],"actions":actions,"horizon":m},"constraints":{"budget":400,"alternatives":min(8,max(n+2,3))}}
        response=run(P/"bridge-r24.cjs",{"action":"request","request":req,"memory":{}})
        if response.get("ok") is not True:raise ValueError("CAIN recusou")
        rr=response["result"]
        if rr.get("version")!=3 or not 0<=rr.get("used",-1)<=400:raise ValueError("Recibo inválido")
        out=[]
        for a in rr.get("alternatives",[]):
            if len(a.get("path",[]))!=m:continue
            state=[0]*(m+2);candidate=copy.deepcopy(plan);roles=[]
            for aid in a["path"]:
                if aid not in mapping:break
                i,c,t,change=mapping[aid]
                if i!=state[0]:break
                candidate["cenas"][i]["camera"]=c;candidate["cenas"][i]["transicao"]=t
                j=int(aid.rsplit("o",1)[1]);state[i+2]=j+1;state[0]+=1;state[1]+=change;roles.append(c+"_"+t)
            if state[0]!=m or state[1]<1 or a.get("state")!=state or a.get("roles")!=roles:continue
            actual=motor.validar(candidate,folders);comp=copy.deepcopy(actual)
            for i,(cam,tr) in enumerate(old):comp["cenas"][i]["camera"]=cam;comp["cenas"][i]["transicao"]=tr
            if comp!=p:continue
            signature=ident(candidate,folders)
            if signature in seen:continue
            seen.add(signature);receipt=uuid.uuid4().hex;candidate["cain_receipt"]=receipt
            db.execute("INSERT INTO proposals VALUES (?,?,?,NULL)",(receipt,signature,json.dumps(roles)))
            out.append({"plano":candidate,"novidade":round(state[1]/m,3),"pecas":[{"camera":c,"transicao":t} for c,t in choices(actual)],"tipo":"CAIN R24 · hipótese validada","cain_receipt":receipt,"used":rr["used"]})
            if len(out)>=n:break
        return out
def file_sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()
def rendered(base,plan,folders,output,report):
    receipt=plan.get("cain_receipt")
    if not isinstance(receipt,str):return None
    p=Path(output)
    if not p.is_file() or p.stat().st_size<=0 or report.get("quadros",0)<=0:return None
    signature=ident(plan,folders)
    with closing(db_at(base)) as db,db:
        row=db.execute("SELECT candidate FROM proposals WHERE receipt=?",(receipt,)).fetchone()
        if not row or row[0]!=signature:return None
        db.execute("UPDATE proposals SET rendered_hash=? WHERE receipt=?",(file_sha(p),receipt))
    return receipt
def feedback(base,receipt,nota):
    if not isinstance(receipt,str) or not 0<=nota<=10:return False
    with closing(db_at(base)) as db,db:
        row=db.execute("SELECT rendered_hash FROM proposals WHERE receipt=?",(receipt,)).fetchone()
        if not row or not row[0]:return False
        db.execute("INSERT OR IGNORE INTO feedback VALUES (?,?)",(receipt,nota))
    return True
