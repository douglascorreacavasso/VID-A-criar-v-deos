"""L2-13 synthetic video metrics from supplied grayscale arrays; optional geometric boxes."""
import numpy as np
from .criticos_puros import _eventos
def executar(e,p=None):
    if not isinstance(e,dict) or e.get('origem')!='sintetica':return {'erro':'origem sintetica exigida'}
    a=np.asarray(e.get('frames'))
    fps=e.get('fps')
    if a.ndim!=3 or not 2<=len(a)<=30 or max(a.shape[1:])>128 or min(a.shape[1:])<8 or not np.issubdtype(a.dtype,np.number) or not np.isfinite(a).all() or (a<0).any() or (a>255).any() or type(fps) not in (int,float) or not 1<=fps<=60:return {'erro':'frames/fps invalidos'}
    s=a.astype(float);dif=np.r_[0,np.abs(np.diff(s,axis=0)).mean(axis=(1,2))]
    cuts=_eventos({'dif':dif,'fps':fps})
    out={'duration_s':len(a)/fps,'mean_difference':float(dif.mean()),'cut_times':cuts,'frame_difference':dif.tolist(),'scope':'synthetic_video_metrics','tracks':None}
    if 'boxes' in e:
        boxes=e['boxes']
        if not isinstance(boxes,list) or len(boxes)!=len(a):return {'erro':'caixas incompatíveis'}
        try:
            from rastreio3d import SpatialTracker
            tr=SpatialTracker(fixed_camera=False,max_gap=1,gate_px=15);seg=0;rows=[]
            for i,b in enumerate(boxes):
                t=i/fps
                if any(abs(t-k)<1e-8 for k in cuts):tr=SpatialTracker(fixed_camera=False,max_gap=1,gate_px=15);seg+=1
                r=tr.update({'source':'photo','mode':'relative','regions':[{'bbox_px':q} for q in b]},t)
                rows.append({'segment':seg,'observations':r})
            out['tracks']=rows
        except ImportError:out['tracking_status']='abster_scipy_unavailable'
        except (ValueError,TypeError,KeyError):return {'erro':'caixas inválidas'}
    return out

