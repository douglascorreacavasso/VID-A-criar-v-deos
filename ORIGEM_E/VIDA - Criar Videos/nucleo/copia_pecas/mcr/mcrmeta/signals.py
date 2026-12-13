"""Detectores deterministas, candidatos, testes fora da amostra. Sem LLM."""
from __future__ import annotations
import math, numpy as np
from dataclasses import dataclass
from typing import Any
from scipy.stats import spearmanr
from .accelerator import Accelerator

@dataclass
class Signal:
    id:int
    dataset_id:int
    title:str
    field:str
    values:np.ndarray
    rows:np.ndarray
    times:list
    entities:list
    locators:list
    segment:int=0
    omitted:int=0

    def label(self):return f'{self.title} / {self.field}'
    def regularity(self):
        if self.times and all(self.times):
            try:
                dt=np.array([np.datetime64(t) for t in self.times],dtype='datetime64[D]')
                delta=np.diff(dt).astype('timedelta64[D]').astype(int)
                return bool(len(delta)>0 and np.all(delta==delta[0]) and delta[0]>0),int(delta[0]) if len(delta) else None
            except Exception:pass
        return False,None

def finite_valid(x,n=12):return len(x)>=n and np.all(np.isfinite(x)) and float(np.std(x))>1e-10

def detrend(x):
    x=np.asarray(x,dtype=float)
    if len(x)<3:return x
    t=np.arange(len(x),dtype=float)
    p=np.polyfit(t,x,1)
    return x-(p[0]*t+p[1])

def valid_corr(x,y):
    if not finite_valid(x,4) or not finite_valid(y,4):return 0.0
    return float(np.corrcoef(x,y)[0,1])

def period_candidates(x,max_period=32):
    x=detrend(x)
    n=len(x)
    out=[]
    for k in range(2,min(max_period,n//6)+1):
        # period test on temporally separated train/test data, without selecting on test
        cut=int(n*.6)
        train=x[:cut];test=x[cut:]
        if len(train)<=3*k or len(test)<=3*k:continue
        rt=valid_corr(train[:-k],train[k:]);rv=valid_corr(test[:-k],test[k:])
        # autocorrelacao alta que decai monotonicamente e tipica de passeio aleatorio
        # e NAO prova periodicidade: exigir maximo local no lag candidato.
        def local_peak(v,p,r):
            left=valid_corr(v[:-(p-1)],v[p-1:]) if p>=2 else -1.0
            right=valid_corr(v[:-(p+1)],v[p+1:]) if len(v)>p+6 else -1.0
            return r>left+.012 and r>right+.012
        if rt>=.56 and rv>=.45 and local_peak(train,k,rt) and local_peak(test,k,rv):
            out.append({'period':k,'train_corr':round(rt,4),'holdout_corr':round(rv,4),
                        'score':round(min(rt,rv),4),'n_train':len(train),'n_holdout':len(test)})
    return sorted(out,key=lambda y:-y['score'])

def trend_candidate(x):
    n=len(x)
    if not finite_valid(x,25):return None
    cut=int(n*.65)
    rho1=float(spearmanr(np.arange(cut),x[:cut]).statistic)
    rho2=float(spearmanr(np.arange(n-cut),x[cut:]).statistic)
    if abs(rho1)>.85 and abs(rho2)>.7 and rho1*rho2>0:
        return {'direction':'crescente' if rho1>0 else 'decrescente', 'train_rho':round(rho1,4),'holdout_rho':round(rho2,4)}
    return None

def changepoint_candidate(x):
    n=len(x)
    if not finite_valid(x,30):return None
    best=None
    for s in range(max(6,n//10),n-max(6,n//10),max(1,n//100)):
        a=x[:s];b=x[s:]
        effect=abs(np.mean(a)-np.mean(b))/(np.std(x)+1e-10)
        # melhora da perda quadratica vs media global
        base=np.sum((x-np.mean(x))**2)
        split=np.sum((a-np.mean(a))**2)+np.sum((b-np.mean(b))**2)
        gain=(base-split)/max(1e-9,base)
        # Um gradiente linear pode parecer 'mudanca de regime' se comparado
        # apenas a duas medias. Exigir ganho tambem versus tendencia linear.
        t=np.arange(n,dtype=float);slope,bias=np.polyfit(t,x,1)
        linerr=np.sum((x-(slope*t+bias))**2)
        improvement=(linerr-split)/max(1e-9,linerr)
        if gain>.42 and improvement>.25 and effect>.9 and (best is None or gain>best['gain']):
            best={'index':int(s),'effect_std':round(float(effect),3),'gain':round(float(gain),4)}
    return best

def select_peaks(corr, threshold, k, max_n=20, blocked=[]):
    order=np.argsort(corr)[::-1]
    picked=list(blocked)
    out=[]
    for j in order:
        if len(out)>=max_n:break
        j=int(j);score=float(corr[j])
        if score<threshold:break
        if all(abs(j-old)>=k for old in picked):
            out.append({'start':j,'score':round(score,5)});picked.append(j)
    return sorted(out,key=lambda a:a['start'])

def motif_candidates(x,windows,acc:Accelerator,anchors=40,similarity=.94):
    n=len(x);res=[]
    for k in windows:
        if n<k*3:continue
        max_starts=n-k+1
        samples=np.unique(np.linspace(0,max_starts-1,min(anchors,max_starts),dtype=int))
        best=None
        for a in samples:
            p=x[a:a+k]
            if not finite_valid(p,4):continue
            corr=acc.window_correlation(x,p)
            picks=select_peaks(corr,similarity,k,max_n=12)
            if len(picks)<2:continue
            score=float(np.mean([e['score'] for e in picks]))
            # evitar motivos triviais de tendencia linear nos quais qualquer janela combina
            shape=np.diff(p)
            if np.std(shape)<1e-7:continue
            if best is None or (len(picks),score)>(len(best['occurrences']),best['score']):
                best={'window':k,'anchor':int(a),'score':round(score,4),'occurrences':picks}
        if best is not None:res.append(best)
    return sorted(res,key=lambda a:(-len(a['occurrences']),-a['score']))

def detect_seed(x,seed,acc:Accelerator,threshold=.82,max_results=50):
    p=np.asarray(seed,dtype=float);x=np.asarray(x,dtype=float)
    if not finite_valid(p,4) or len(x)<len(p):return []
    corr=acc.window_correlation(x,p)
    return select_peaks(corr,threshold,len(p),max_n=max_results)

def relation_candidate(a:Signal,b:Signal,max_lag=0):
    """Relaciona por data OU pelo indice dentro do MESMO dataset, nunca por ordinal entre datasets."""
    if a.dataset_id==b.dataset_id:
        da={int(pos):v for pos,v in zip(a.rows,a.values)}
        db={int(pos):v for pos,v in zip(b.rows,b.values)}
        keys=sorted(set(da)&set(db));basis='mesma_tabela_mesma_linha'
        x=np.array([da[k] for k in keys]);y=np.array([db[k] for k in keys])
    elif all(a.times) and all(b.times):
        if len(set(a.times))!=len(a.times) or len(set(b.times))!=len(b.times):return None
        da={t:v for t,v in zip(a.times,a.values)}
        db={t:v for t,v in zip(b.times,b.values)}
        keys=sorted(set(da)&set(db));basis='datas_coincidentes_sem_identidade_confirmada'
        x=np.array([da[k] for k in keys]);y=np.array([db[k] for k in keys])
    else:return None
    if len(x)<25 or not finite_valid(x,25) or not finite_valid(y,25):return None
    n=len(x);cut=int(n*.65)
    # regression fitted ONLY on train, evaluated on chronologically later values
    xt=x[:cut];yt=y[:cut]
    m,c=np.polyfit(xt,yt,1)
    pred=m*x[cut:]+c
    baseline=np.mean(yt)
    sse=np.sum((y[cut:]-pred)**2);base=np.sum((y[cut:]-baseline)**2)
    r2=1-sse/max(base,1e-12)
    train_corr=valid_corr(xt,yt)
    if abs(train_corr)<.87 or r2<.65:return None
    return {'x':a.id,'y':b.id,'n':n,'basis':basis,'slope':round(float(m),8),'intercept':round(float(c),8),
            'train_corr':round(train_corr,5),'holdout_r2':round(float(r2),5),'train_rows':cut,'holdout_rows':n-cut}

def algebraic_candidates(signals:list[Signal],max_triples=80):
    """Procura identidade y ~= a OP b em campos da mesma tabela. Amostra HOLDOUT contiguo."""
    from itertools import combinations
    found=[]; tested=0
    by_ds={}
    for s in signals:by_ds.setdefault(s.dataset_id,[]).append(s)
    for ds,ss in by_ds.items():
        if len(ss)<3:continue
        for trio in combinations(ss,3):
            if tested>=max_triples:return found,tested
            tested+=1
            shared=set(trio[0].rows)&set(trio[1].rows)&set(trio[2].rows)
            if len(shared)<16:continue
            keys=sorted(shared)
            arr=[]
            for s in trio:
                d=dict(zip(s.rows,s.values));arr.append(np.array([d[k] for k in keys],dtype=float))
            for target in range(3):
                a,b=[k for k in range(3) if k!=target]
                z=arr[target];x=arr[a];y=arr[b]
                recipes={'soma':x+y,'diferenca':x-y,'diferenca_invertida':y-x,
                         'produto':x*y,'razao':np.divide(x,y,out=np.full_like(x,np.nan),where=abs(y)>1e-12)}
                for name,pred in recipes.items():
                    if not np.all(np.isfinite(pred)):continue
                    cut=int(len(z)*.65)
                    scale=max(1,float(np.median(np.abs(z[:cut]))))
                    tr=float(np.mean(np.abs(z[:cut]-pred[:cut]))/scale)
                    te=float(np.mean(np.abs(z[cut:]-pred[cut:]))/scale)
                    if tr<.01 and te<.01:
                        found.append({'target':trio[target].id,'a':trio[a].id,'b':trio[b].id,
                                      'operation':name,'train_rel_mae':round(tr,7),'holdout_rel_mae':round(te,7),
                                      'n':len(keys),'example_rows':keys[:3]})
    return found,tested

def ghost_candidates(a:Signal,b:Signal,max_period=14):
    """Avalia Y = slope*X+intercept + latent(periodo,fase). Latente e hipotetico, nao observado."""
    if a.dataset_id!=b.dataset_id:return None
    xmap=dict(zip(a.rows,a.values));ymap=dict(zip(b.rows,b.values))
    shared=sorted(set(xmap)&set(ymap));n=len(shared)
    if n<50:return None
    x=np.array([xmap[j] for j in shared]);y=np.array([ymap[j] for j in shared]);idx=np.array(shared)
    if not finite_valid(x,20) or not finite_valid(y,20):return None
    cut=int(n*.63)
    mat=np.column_stack((x,np.ones(n)))
    base=np.linalg.lstsq(mat[:cut],y[:cut],rcond=None)[0]
    pred=mat@base;baseline_rmse=float(np.sqrt(np.mean((y[cut:]-pred[cut:])**2)))
    if baseline_rmse<1e-8:return None
    best=None
    for p in range(2,min(max_period,n//8)+1):
        for phase in range(p):
            mask=(idx%p==phase).astype(float)
            if np.sum(mask[:cut])<3 or np.sum(mask[cut:])<2:continue
            features=np.column_stack((mat,mask))
            fit=np.linalg.lstsq(features[:cut],y[:cut],rcond=None)[0]
            train_error=float(np.sqrt(np.mean((y[:cut]-features[:cut]@fit)**2)))
            test_error=float(np.sqrt(np.mean((y[cut:]-features[cut:]@fit)**2)))
            gain=(baseline_rmse-test_error)/baseline_rmse
            if gain>.32 and (best is None or gain>best['holdout_gain']):
                best={'period':p,'phase':phase,'estimated_effect':round(float(fit[2]),7),
                      'holdout_gain':round(float(gain),5),'holdout_base_rmse':round(baseline_rmse,5),
                      'holdout_augmented_rmse':round(test_error,5),'train_augmented_rmse':round(train_error,5),
                      'n_train':cut,'n_holdout':n-cut,'latent_is_synthetic':True,'basis':'same_dataset_rows'}
    return best


# ---------------------------------------------------------------------------------------------
# Fase 1 do item 15 (Claude, 15/11/2026): dicionario de colunas, limite pelo acaso, formula completa.
# ---------------------------------------------------------------------------------------------
import re as _re
_NOME_INDICE=_re.compile(r'^(indice|índice|index|idx|i|n|n[ºo°]|num|numero|número|linha|row|seq|sequencia|sequência|'
                         r'contador|count|counter|periodo|período|period|ordem|order|id|codigo|código|code|key|chave)$',_re.I)

def classify_column(field,values):
    """Dicionario de colunas: diz se a coluna e CONTADOR/INDICE/ID (nao e dado) ou DADO.
    contador = inteiros com passo constante (0,1,2... ou 10,15,20...); id = nome de indice + inteiros sem repeticao.
    Devolve (tipo, motivo)."""
    v=np.asarray(values,dtype=float)
    if len(v)<4 or not np.all(np.isfinite(v)):return 'dado',''
    inteiro=bool(np.all(np.abs(v-np.round(v))<1e-9))
    if inteiro:
        d=np.diff(v)
        if d[0]!=0 and np.mean(d==d[0])>=.99:
            return 'contador',f'inteiros com passo constante {d[0]:g}'
        nome=str(field).strip()
        if _NOME_INDICE.match(nome) and len(np.unique(v))==len(v):
            return 'id',f'nome "{nome}" de indice/codigo e valores sem repeticao'
    return 'dado',''

def _family_quantile(n_tests,alpha,perms):
    q=1-min(alpha,alpha/max(1,n_tests))
    return min(q,1-1.0/max(2,perms))

def chance_threshold(x,seed,acc:Accelerator,perms=1000,n_tests=1,alpha=.05,rng=None):
    """Nota que o ACASO alcanca para esta pista nesta serie (maior nota entre todas as janelas):
       (a) serie embaralhada, (b) pista com os numeros embaralhados (mantem a forma da serie).
       Corrigido pelo numero de testes (series x pistas). Devolve (limite, detalhes)."""
    rng=rng or np.random.default_rng(0)
    x=np.asarray(x,dtype=float);p=np.asarray(seed,dtype=float)
    if len(x)<len(p) or not finite_valid(p,4):return 1.0,{}
    q=_family_quantile(n_tests,alpha,perms)
    a=np.empty(perms);b=np.empty(perms)
    for i in range(perms):
        a[i]=float(np.max(acc.window_correlation(rng.permutation(x),p)))
        ps=rng.permutation(p)
        b[i]=float(np.max(acc.window_correlation(x,ps))) if np.std(ps)>1e-12 else -1.0
    qa=float(np.quantile(a,q));qb=float(np.quantile(b,q))
    lim=max(qa,qb)
    return lim,{'limite_do_acaso':round(lim,5),'acaso_serie_embaralhada':round(qa,5),
                'acaso_pista_embaralhada':round(qb,5),'quantil':round(q,6),'embaralhamentos':perms,
                'testes_corrigidos':int(n_tests)}

_ORDEM_OP={'soma':0,'produto':1,'diferenca':2,'diferenca_invertida':3}

def _ghost_scan(r,idx,cut,max_period):
    """Melhor fantasma periodico (periodo,fase) para a sobra r, escolhido SO no treino (mediana, robusta a excecoes)."""
    rt=r[:cut];it=idx[:cut];best=None
    for p in range(2,max_period+1):
        for ph in range(p):
            m=(it%p==ph)
            if m.sum()<3 or (~m).sum()<3:continue
            c=float(np.median(rt[~m]));e=float(np.median(rt[m]))-c
            err=float(np.mean(np.abs(rt-c-e*m)))
            if best is None or err<best[0]-1e-12:best=(err,p,ph,c,e)
    return best

def formula_completa_candidates(signals:list[Signal],max_triples=80,max_period=14,perms=200,alpha=.05,seed=0):
    """Fantasma na SOBRA da identidade: quando Y ~= A op B quase fecha, a sobra R = Y-(A op B) e investigada como serie
       propria. Modelos: R = c (constante) ou R = c + X, X = efeito nas linhas com (linha % p == fase).
       Periodo/fase/efeito escolhidos so no treino (65%); aceite pela prova (35%) e contra o acaso (sobra embaralhada)."""
    from itertools import combinations
    rng=np.random.default_rng(seed)
    found=[];tested=0
    by_ds={}
    for s in signals:by_ds.setdefault(s.dataset_id,[]).append(s)
    for ds,ss in by_ds.items():
        if len(ss)<3:continue
        for trio in combinations(ss,3):
            if tested>=max_triples:return found,tested
            tested+=1
            shared=set(trio[0].rows)&set(trio[1].rows)&set(trio[2].rows)
            if len(shared)<24:continue
            keys=np.array(sorted(shared))
            arr=[]
            for s in trio:
                d=dict(zip(s.rows,s.values));arr.append(np.array([d[k] for k in keys],dtype=float))
            n=len(keys);cut=int(n*.65)
            cands=[]
            for target in range(3):
                a,b=[k for k in range(3) if k!=target]
                z=arr[target];x=arr[a];y=arr[b]
                for name,pred in {'soma':x+y,'diferenca':x-y,'diferenca_invertida':y-x,'produto':x*y}.items():
                    if not np.all(np.isfinite(pred)):continue
                    r=z-pred
                    scale=max(1.0,float(np.median(np.abs(z[:cut]))))
                    c0=float(np.median(r[:cut]))
                    tr0=float(np.mean(np.abs(r[:cut]-c0)))/scale;te0=float(np.mean(np.abs(r[cut:]-c0)))/scale
                    if tr0<.01 and te0<.01:
                        if abs(c0)/scale<.01:continue  # identidade exata: ja coberta por algebraic_candidates
                        cands.append((0,_ORDEM_OP[name],{'target':trio[target].id,'a':trio[a].id,'b':trio[b].id,
                            'operation':name,'constante':round(c0,6),'fantasma':None,'train_rel_mae':round(tr0,7),
                            'holdout_rel_mae':round(te0,7),'n':n}))
                        continue
                    if tr0>.5:continue  # sobra grande demais: nao e "quase fecha"
                    best=_ghost_scan(r,keys,cut,min(max_period,n//8))
                    if best is None:continue
                    err,p,ph,c,e=best
                    m=(keys%p==ph)
                    tr1=err/scale;te1=float(np.mean(np.abs(r[cut:]-c-e*m[cut:])))/scale
                    gain=(te0-te1)/max(te0,1e-12)
                    if not(te1<=.02 and gain>=.5 and abs(e)/scale>=.005):continue
                    # acaso: a mesma busca na sobra embaralhada (treino) nao pode chegar perto do ganho real no treino
                    gtr=(tr0-tr1)/max(tr0,1e-12);null=[]
                    for _ in range(perms):
                        rp=r.copy();rp[:cut]=rng.permutation(r[:cut])
                        bb=_ghost_scan(rp,keys,cut,min(max_period,n//8))
                        null.append((tr0-bb[0]/scale)/max(tr0,1e-12) if bb else 0.0)
                    lim=float(np.quantile(null,_family_quantile(max_triples,alpha,perms)))
                    if gtr<=lim:continue
                    exc=[int(keys[j]) for j in range(cut) if abs(r[j]-c-e*m[j])>max(.25*abs(e),1e-9)][:10]
                    cands.append((1,_ORDEM_OP[name],{'target':trio[target].id,'a':trio[a].id,'b':trio[b].id,
                        'operation':name,'constante':round(c,6),
                        'fantasma':{'tipo':'periodico','periodo':int(p),'fase':int(ph),'efeito':round(e,6),
                                    'regra':f'linha % {p} == {ph}','sintetico':True},
                        'train_rel_mae':round(tr1,7),'holdout_rel_mae':round(te1,7),'holdout_rel_mae_sem_fantasma':round(te0,7),
                        'holdout_gain':round(gain,5),'ganho_treino':round(gtr,5),'limite_do_acaso_ganho':round(lim,5),
                        'excecoes_no_treino':exc,'n':n,'n_train':cut,'n_holdout':n-cut}))
            if cands:
                cands.sort(key=lambda c:(c[0],c[1]))
                found.append(cands[0][2])  # uma formula por trio (as outras sao a mesma conta rearrumada)
    return found,tested
