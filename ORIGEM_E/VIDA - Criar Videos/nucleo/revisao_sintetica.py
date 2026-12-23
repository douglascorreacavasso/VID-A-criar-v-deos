"""Review explicit synthetic temporal clips with the existing VID&A Banca, optional MOTRIZ CPU."""
import json
from pathlib import Path
import numpy as np
from .criticos import Banca,Critico,_eventos,c_tempo_trocas,c_cortes,c_duracao,c_movimento_total

THRESHOLD=.8

def _clip(raw):
    if not isinstance(raw,dict) or set(raw)!={"frames","fps"}:raise ValueError("campos de clipe")
    a=np.asarray(raw["frames"]);fps=raw["fps"]
    if a.ndim!=3 or not 2<=len(a)<=30 or min(a.shape[1:])<8 or max(a.shape[1:])>128 or not np.issubdtype(a.dtype,np.number) or not np.isfinite(a).all() or (a<0).any() or (a>255).any():
        raise ValueError("quadros cinza sintéticos 2..30, 8..128 pixels")
    if type(fps) not in (int,float) or not np.isfinite(fps) or not 1<=fps<=60:raise ValueError("fps")
    a=a.astype(float);dif=np.r_[0,np.abs(np.diff(a,axis=0)).mean(axis=(1,2))]
    clip={"dif":dif,"fps":fps,"dur":len(a)/fps}
    return a,clip,_eventos(clip)

def temporal_banca():
    """Same Banca/Critico classes and original four temporal functions, no external media."""
    return Banca([Critico("tempo das trocas",c_tempo_trocas,2),Critico("cortes",c_cortes,1),
                  Critico("duracao",c_duracao,1),Critico("movimento total",c_movimento_total,1)])

def revisar(payload,*,motriz=False):
    if not isinstance(payload,dict) or set(payload)!={"schema","origem","alvo","saida"} or payload["schema"]!="vida.temporal-review/1" or payload["origem"]!="sintetica":
        raise ValueError("somente clipes virtuais declarados")
    af,a,ae=_clip(payload["alvo"]);sf,s,se=_clip(payload["saida"])
    if af.shape[1:]!=sf.shape[1:]:raise ValueError("mesmo viewport exigido")
    ctx={"trocas_alvo_s":ae,"trocas_saida_s":se,"cortes_alvo":len(ae),"cortes_saida":len(se)}
    b=temporal_banca().julgar(s,a,ctx)
    tempo=next(v["nota"] for v in b["criticas"] if v["critico"]=="tempo das trocas")
    report={"schema":"vida.temporal-result/1","baseline":b,"tempo_baseline":tempo,
            "eventos":{"alvo":ae,"saida":se},"scope":"recorte temporal de 4 críticos; não avalia criatividade, áudio ou aparência",
            "homologado":False,"action_executed":False}
    if not motriz:return report
    from .motriz_video.medidor.motor import executar as medir
    from .motriz_video.criticos.motor import executar as criticar
    ma=medir({"origem":"sintetica","frames":af,"fps":a["fps"]})
    ms=medir({"origem":"sintetica","frames":sf,"fps":s["fps"]})
    if "erro" in ma or "erro" in ms:
        report["motriz"]={"estado":"abster","reason":"medidor rejeitou entrada"};return report
    # Preserve same cut evidence and signal. If engines disagree, don't choose one silently.
    if ma["cut_times"]!=ae or ms["cut_times"]!=se or not np.allclose(ma["frame_difference"],a["dif"],atol=1e-10) or not np.allclose(ms["frame_difference"],s["dif"],atol=1e-10):
        report["motriz"]={"estado":"abster","reason":"divergência da métrica temporal"};return report
    def data(m,clip):return {"dif":m["frame_difference"],"fps":clip["fps"],"events":m["cut_times"]}
    out=criticar({"origem":"sintetica","target":data(ma,a),"candidate":data(ms,s)})
    if "erro" in out:
        report["motriz"]={"estado":"abster","reason":"crítico rejeitou métrica"};return report
    if not ae and not se:
        estado="abster";reason="sem eventos em ambos; timing não demonstrado"
    elif out["scores"]["c_tempo_trocas"]<THRESHOLD:
        estado="review_required";reason="tempos de cortes sem pareamento um-para-um suficiente"
    else:
        estado="timing_measured";reason="pareamento temporal acima do limiar proposto; não significa aprovação de vídeo"
    report["motriz"]={"estado":estado,"reason":reason,"tempo_f1":out["scores"]["c_tempo_trocas"],
                       "scores":out["scores"],"advisory_refazer":out["refazer"],"threshold_status":out["threshold_status"],
                       "homologado":False,"action_executed":False,"metric_parity":True}
    return report

def main():
    import argparse
    p=argparse.ArgumentParser(description="Revisão de clipes virtuais declarados (sem renderização ou ações)")
    p.add_argument("input");p.add_argument("--motriz",action="store_true");a=p.parse_args()
    q=Path(a.input)
    if not q.is_file() or q.stat().st_size>2000000:raise ValueError("JSON inválido/grande")
    print(json.dumps(revisar(json.loads(q.read_text(encoding="utf-8")),motriz=a.motriz),ensure_ascii=True,allow_nan=False))
    return 0
if __name__=="__main__":raise SystemExit(main())

