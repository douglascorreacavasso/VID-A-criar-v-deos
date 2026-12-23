"""Frozen staged-raster A/B: actual VID&A Banca, Medidor CPU and Criticos CPU."""
import json,random,sys,os,subprocess,hashlib
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from nucleo.revisao_sintetica import revisar,temporal_banca,THRESHOLD
from nucleo import criticos
ROOT=Path(__file__).resolve().parent
# Do not load CIS source or any external media: trap accidental route.
criticos.regua_cis=lambda: (_ for _ in ()).throw(AssertionError("external visual path not authorized"))

def clip(cuts,fps,seed,n=28):
    rng=random.Random(seed);levels=[27,184,46,209,61,172,35,218];frames=[]
    for i in range(n):
        scene=sum(k<=i for k in cuts);v=levels[scene]
        a=np.full((24,24),v,dtype=np.uint8)
        # Distinct procedural graphic in each scene, not imported media.
        x=2+(scene*5+seed)%16;y=3+(scene*3+seed)%14
        a[y:y+5,x:x+5]=min(255,v+18)
        frames.append(a.tolist())
    return {"frames":frames,"fps":fps}

def best_match(a,b,tol=.35):
    # Independent max-cardinality DP, not the production greedy algorithm.
    table=np.zeros((len(a)+1,len(b)+1),dtype=int)
    for i,x in enumerate(a,1):
        for j,y in enumerate(b,1):
            table[i,j]=max(table[i-1,j],table[i,j-1],table[i-1,j-1]+int(abs(x-y)<=tol))
    return 2*int(table[-1,-1])/(len(a)+len(b)) if a or b else None

def main(out):
    kinds={
      "cluster_forward":([4,7,20],[6,19,22],28),
      "cluster_reverse":([4,17,21],[5,7,19],28),
      "valid":([4,13,21],[5,14,22],28),
      "missing":([4,13,21],[13],28),
      "extra":([5,21],[4,6,19,22],28),
      "unplanned":([], [7,18],28),
      "empty":([],[],28),
      "disjoint":([3,5],[17,20],28),
      "duration":([4,13,21],[5,14,22],25)}
    seeds=((211,"train"),(442,"holdout"),(773,"holdout"))
    cases=[]
    for seed,split in seeds:
        fps=10 if seed%2 else 12;shift=seed%2
        for family,(ca,cs,n) in kinds.items():
            ca=[x+shift for x in ca];cs=[x+shift for x in cs]
            a=clip(ca,fps,seed);s=clip(cs,fps,seed+1,n)
            # Use same procedural scene identity per candidate for static controls, no visual semantic assessment.
            if family=="empty":s=clip(cs,fps,seed,n)
            p={"schema":"vida.temporal-review/1","origem":"sintetica","alvo":a,"saida":s}
            old=revisar(p);new=revisar(p,motriz=True);m=new.pop("motriz")
            assert old==new
            assert old["eventos"]=={"alvo":[k/fps for k in ca],"saida":[k/fps for k in cs]},(family,old["eventos"])
            truth=best_match([k/fps for k in ca],[k/fps for k in cs])
            assert m["metric_parity"] and not m["homologado"] and not m["action_executed"]
            cases.append({"seed":seed,"split":split,"family":family,"target_events":[k/fps for k in ca],"candidate_events":[k/fps for k in cs],
                          "truth_f1":truth,"baseline_f1":old["tempo_baseline"],"candidate_f1":m["tempo_f1"],"state":m["estado"],"advisory_refazer":m["advisory_refazer"]})
            if truth is None:assert m["estado"]=="abster"
            if truth is not None:assert abs(m["tempo_f1"]-truth)<1e-12
            if seed==442 and family=="cluster_forward":
                (out/"example-request.json").write_text(json.dumps(p,separators=(",",":")),encoding="utf8")
                (out/"example-review.json").write_text(json.dumps(revisar(p,motriz=True),indent=2),encoding="utf8")
                # Actual generated frames corresponding to declared temporal events.
                sheet=Image.new("RGB",(28*24,76),(20,29,40));d=ImageDraw.Draw(sheet)
                d.text((2,1),"ALVO",fill="white");d.text((2,39),"CANDIDATO",fill="white")
                for y,cl,events in [(12,a,ca),(50,s,cs)]:
                    for i,fr in enumerate(cl["frames"]):
                        sheet.paste(Image.fromarray(np.asarray(fr,dtype=np.uint8)).convert("RGB"),(i*24,y))
                        if i in events:d.rectangle((i*24,y,i*24+23,y+23),outline=(255,70,35),width=2)
                sheet.save(out/"prova-sequencia.png")
    # Baseline Banca remains natively callable; calibration and full registry preserved without executing visual/audio.
    b=temporal_banca();assert len(b.criticos)==4
    signal={"dif":np.r_[0,120,np.zeros(8)],"fps":10,"dur":1}
    baseline=b.julgar(signal,signal,{"trocas_alvo_s":[.1],"trocas_saida_s":[.1],"cortes_alvo":1,"cortes_saida":1})
    assert baseline["nota"]==1 and len(criticos.banca_video(com_audio=False).criticos)==21
    # Invalid source/dimension/fps explicitly denied.
    for invalid in [
      {"schema":"vida.temporal-review/1","origem":"real","alvo":a,"saida":s},
      {"schema":"vida.temporal-review/1","origem":"sintetica","alvo":a,"saida":{"fps":0,"frames":s["frames"]}},
      {"schema":"vida.temporal-review/1","origem":"sintetica","alvo":a,"saida":{"fps":10,"frames":[[[1]*8]*8]*2}}]:
       try:revisar(invalid,motriz=True);raise AssertionError("invalid accepted")
       except ValueError:pass
    # CLI module consumer, no external files beyond generated request.
    env=os.environ.copy();env["PYTHONPATH"]=os.pathsep.join(sys.path[:2]);env["PYTHONDONTWRITEBYTECODE"]="1"
    cmd=[sys.executable,"-B","-m","nucleo.revisao_sintetica",str(out/"example-request.json"),"--motriz"]
    cli=json.loads(subprocess.check_output(cmd,cwd=ROOT,env=env,text=True))
    assert cli==json.loads((out/"example-review.json").read_text(encoding="utf8"))
    summary={}
    for split in ("train","holdout"):
        subset=[x for x in cases if x["split"]==split and x["truth_f1"] is not None]
        ab=sum(x["split"]==split and x["state"]=="abster" for x in cases)
        summary[split]={"cases":len(subset),"abstained":ab}
        for k in ("baseline","candidate"):
            summary[split][k]={"f1_mae":sum(abs(x[k+"_f1"]-x["truth_f1"]) for x in subset)/len(subset),
                "false_accept":sum(x["truth_f1"]<THRESHOLD and x[k+"_f1"]>=THRESHOLD for x in subset),
                "false_review":sum(x["truth_f1"]>=THRESHOLD and x[k+"_f1"]<THRESHOLD for x in subset)}
    h=summary["holdout"];gate=h["candidate"]["f1_mae"]<1e-12 and h["candidate"]["false_accept"]<=h["baseline"]["false_accept"]-2 and h["candidate"]["false_review"]<=h["baseline"]["false_review"]
    receipt={"schema":"vida.motriz.temporal.ab.v1","predeclared":{"match_tolerance_s":.35,"review_threshold":.8,"max_candidate_mae":1e-12,"minimum_false_accept_reduction":2,"holdout_seeds":[442,773]},"summary":summary,"cases":cases,"default_unchanged":True,"native_banca_regression":True,"native_registry_21":True,"cli_parity":True,"invalid_guards":3,"gate":gate,"limits":["virtual staged grayscale clips, 2..30 frames","timing only; no creative quality","cut detector may fail on fades/noise","no actions executed","empty video timing abstained"]}
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2),encoding="utf8");print(json.dumps({"summary":summary,"gate":gate}));return 0 if gate else 2
if __name__=="__main__":raise SystemExit(main(Path(sys.argv[1])))

