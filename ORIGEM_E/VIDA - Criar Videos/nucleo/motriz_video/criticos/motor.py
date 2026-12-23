"""VID&A advisory corrections on declared synthetic numeric metrics."""
import math,numpy as np
from . import criticos_puros as q
def time_f1(target,actual,tol=.35):
    if not target:return 1. if not actual else 0.
    if not actual:return 0.
    i=j=matched=0
    while i<len(target) and j<len(actual):
        if actual[j]<target[i]-tol:j+=1
        elif actual[j]>target[i]+tol:i+=1
        else:matched+=1;i+=1;j+=1
    return 2*matched/(len(target)+len(actual))
def validate(x):
    if not isinstance(x,dict) or set(x)!={'dif','fps','events'}:raise ValueError('metric fields')
    d=np.asarray(x['dif']);fps=x['fps'];events=x['events']
    if d.ndim!=1 or not 2<=len(d)<=600 or not np.issubdtype(d.dtype,np.number) or not np.isfinite(d).all() or (d<0).any() or (d>255).any():raise ValueError('difference signal')
    if type(fps) not in (int,float) or not math.isfinite(fps) or not 1<=fps<=60:raise ValueError('fps')
    dur=len(d)/fps
    if not isinstance(events,list) or len(events)>600 or any(type(z) not in (int,float) or not math.isfinite(z) or not 0<=z<dur for z in events) or sorted(set(events))!=events:raise ValueError('sorted distinct events')
    return {'dif':d.astype(float),'fps':fps,'dur':dur},events
def executar(e,p=None):
    if not isinstance(e,dict) or e.get('origem')!='sintetica':return {'erro':'somente metricas sinteticas'}
    try:a,target=validate(e['target']);s,actual=validate(e['candidate'])
    except (ValueError,TypeError,KeyError):return {'erro':'metricas invalidas'}
    scores={n:float(getattr(q,n)(s,a,{})[0]) for n in ('c_cortes','c_duracao','c_movimento_total')}
    if np.max(abs(s['dif']))<.1 and np.max(abs(a['dif']))<.1:scores['c_movimento_total']=1.
    scores['c_tempo_trocas']=time_f1(target,actual)
    return {'scores':scores,'refazer':any(x<.8 for x in scores.values()),'threshold_status':'unvalidated_proposal','homologado':False,'action_executed':False}

