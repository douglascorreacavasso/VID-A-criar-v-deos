"""Meta-aprendizado de receitas numericas *restritas*, via benchmarks ineditos.
   Nao cria nem executa codigo arbitrario; apenas DSL de operadores pre-registrados.
"""
from __future__ import annotations
import time
import numpy as np
from .signals import detrend,period_candidates
from .knowledge import get_recipes

RECIPES={
    'identidade':[],
    'detrend':['detrend'],
    'diferenca':['diff'],
    'suaviza3':['smooth3'],
    'diferenca_detrend':['diff','detrend'],
    'suaviza3_detrend':['smooth3','detrend'],
    'detrend_diferenca':['detrend','diff'],
}

def apply_recipe(x,recipe):
    if isinstance(recipe,str):recipe=RECIPES[recipe]
    v=np.asarray(x,dtype=float)
    for op in recipe:
        if op=='detrend':v=detrend(v)
        elif op=='diff':v=np.diff(v)
        elif op=='smooth3':
            if len(v)>=3:v=np.convolve(v,np.ones(3)/3,mode='valid')
        elif op=='zscore':v=(v-v.mean())/max(1e-10,float(np.std(v)))
        else:raise ValueError('Operador DSL nao permitido: '+str(op))
    return v

def challenge(case:int, seed:int, n:int=180):
    rng=np.random.default_rng(seed)
    noise=rng.normal(0,.45,n);t=np.arange(n)
    if case==0: return 2*np.sin(2*np.pi*t/7)+noise, True
    if case==1: return .14*t+1.2*np.sin(2*np.pi*t/9)+noise,True
    if case==2: return np.cumsum(noise)+1.4*np.sin(2*np.pi*t/12),True
    if case==3: return noise,False
    if case==4: return np.cumsum(noise),False
    if case==5: return .15*t+noise,False
    raise ValueError('case')

def evaluate_recipe(recipe, block_seeds):
    tp=fp=tn=fn=0
    start=time.perf_counter()
    for s in block_seeds:
        for case in range(6):
            v,expected=challenge(case,s*19+case*101)
            vv=apply_recipe(v,recipe)
            detected=bool(period_candidates(vv,20))
            if expected and detected:tp+=1
            elif not expected and detected:fp+=1
            elif not expected:tn+=1
            else:fn+=1
    duration=time.perf_counter()-start
    precision=tp/max(1,tp+fp);recall=tp/max(1,tp+fn)
    f1=2*precision*recall/max(1e-9,precision+recall)
    # Penalizar falso positivo: nenhum metodo que detecta tudo deve vencer
    score=float(f1-.25*fp/max(1,fp+tn))
    return {'tp':tp,'fp':fp,'tn':tn,'fn':fn,'precision':round(precision,4),
            'recall':round(recall,4),'f1':round(f1,4),'score':round(score,4),'seconds':round(duration,4)}

def learn(db,seed=104729):
    """Treino/validacao/holdout sem reutilizacao de sementes.
    As estrategias sao selecionadas SOMENTE na validacao; holdout e usado uma vez depois.
    """
    rng=np.random.default_rng(seed)
    sampled=rng.choice(np.arange(100,1000000),size=33,replace=False)
    train=[int(x) for x in sampled[:11]];validation=[int(x) for x in sampled[11:22]];holdout=[int(x) for x in sampled[22:]]
    candidates=dict(RECIPES)
    candidates.update(dict(list(get_recipes(db).items())[:30]))
    evaluations={}
    for name,ops in candidates.items():
        evaluations[name]={'train':evaluate_recipe(ops,train),'validation':evaluate_recipe(ops,validation)}
    best=max(evaluations,key=lambda x:(evaluations[x]['validation']['score'],evaluations[x]['train']['score']))
    # holdout apenas para estrategia vencedora. Nao otimiza apos examina-lo.
    independent=evaluate_recipe(candidates[best],holdout)
    with db:
        for name,rec in evaluations.items():
            sc=rec['validation']['score']
            db.execute('INSERT INTO strategies(name,trials,reward_sum,last_score,definition_json) VALUES(?,?,?,?,?) '
                'ON CONFLICT(name) DO UPDATE SET trials=strategies.trials+excluded.trials, '
                'reward_sum=strategies.reward_sum+excluded.reward_sum,last_score=excluded.last_score, '
                'definition_json=excluded.definition_json',
                (name,1,sc,sc,__import__('json').dumps(candidates[name])))
    return {'selected':best,'recipes':evaluations,'holdout_selected_once':independent,
            'protocol':'seeds distintas entre treino/validacao/holdout; sem tuning no holdout',
            'not_claimed':'nao prova generalizacao para dados reais desconhecidos'}

def ranked_recipes(db):
    rows=list(db.execute('SELECT name,trials,reward_sum FROM strategies ORDER BY '
                         '(1.0*reward_sum/MAX(trials,1)) DESC LIMIT 5'))
    # mantem identidade, independentemente do ranking aprendido
    valid_external=set(get_recipes(db))
    return ['identidade']+[r['name'] for r in rows if r['name']!='identidade' and (r['name'] in RECIPES or r['name'] in valid_external)][:2]

def lookup_recipe(db,name):
    if name in RECIPES:return RECIPES[name]
    row=db.execute('SELECT definition_json FROM strategies WHERE name=?',(name,)).fetchone()
    if row:
        ops=__import__('json').loads(row['definition_json'])
        from .knowledge import valid_recipe
        if valid_recipe(ops):return ops
    raise ValueError('Receita desconhecida ou nao testada: '+name)
