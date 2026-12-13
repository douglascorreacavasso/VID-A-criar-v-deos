"""Orquestrador independente de LLM: descobre, cruza, audita, informa lacunas.
   Descobertas podem ser 'observado', 'suportado' ou 'hipotese'; nunca 'comprovado' automaticamente.
"""
from __future__ import annotations
import json,hashlib,datetime,time,math,os
from pathlib import Path
from itertools import combinations
import numpy as np
from .signals import Signal,period_candidates,trend_candidate,changepoint_candidate,motif_candidates,detect_seed,relation_candidate,algebraic_candidates,ghost_candidates
from .meta import ranked_recipes,apply_recipe,lookup_recipe
from .knowledge import get_patterns,validate_origins
from .accelerator import Accelerator
from .database import manifest,canonical_hash


def read_seeds(p):
    if not p:return []
    obj=json.loads(Path(p).read_text(encoding='utf-8'))
    seeds=obj.get('seeds',[]) if isinstance(obj,dict) else obj
    if not isinstance(seeds,list):raise ValueError('seeds deve ser lista')
    result=[]
    for v in seeds:
        if not isinstance(v,dict):continue
        values=v.get('values',[])
        if isinstance(values,list) and len(values)>=4 and all(isinstance(x,(float,int)) and not isinstance(x,bool) and math.isfinite(x) for x in values):
            result.append({'id':str(v.get('id','seed_'+str(len(result)))),'values':values,
                           'description':str(v.get('description','')),'target':v.get('target')})
    return result


def stream_segments(db,row,chunk=20000,overlap=128):
    sid=int(row['id']);next_index=-1;tail=[];segment=0
    while True:
        new=list(db.execute('SELECT row_index,value,time_key,entity_key,locator FROM points '
                            'WHERE series_id=? AND row_index>? ORDER BY row_index LIMIT ?',
                            (sid,next_index,chunk)))
        if not new:break
        next_index=int(new[-1]['row_index'])
        pts=tail+new
        values=np.array([v['value'] for v in pts],dtype=float)
        yield Signal(sid,int(row['dataset_id']),f"{row['file_name']}#{row['group_name']}",row['field'],
                     values,np.array([v['row_index'] for v in pts],dtype=int),
                     [v['time_key'] for v in pts],[v['entity_key'] for v in pts],
                     [v['locator'] for v in pts],segment,max(0,int(row['n'])-len(pts)))
        segment+=1
        if len(new)<chunk:break
        tail=pts[-min(overlap,len(pts)//2):]


def select_series(db,max_series):
    sql='''SELECT s.*, d.group_name, d.row_count, src.path AS file_name, src.sha256
       FROM series s JOIN datasets d ON s.dataset_id=d.id
       JOIN sources src ON d.source_id=src.id
       WHERE src.status='ok' ORDER BY s.n DESC, s.id LIMIT ?'''
    return list(db.execute(sql,(max_series,)))

def make_finding(kind,title,method,evidence,details,status='observado',tests=None):
    payload={'kind':kind,'title':title,'method':method,'evidence':evidence,'details':details,
             'status':status,'tests':tests or []}
    stable=hashlib.sha256(json.dumps(payload,sort_keys=True,default=str,ensure_ascii=False).encode()).hexdigest()[:16]
    payload['id']='F-'+stable
    payload['causal_claim']=False
    payload['validation']='temporal_holdout' if tests else 'nenhuma_confirmacao_externa'
    return payload


def evidence_for(s:Signal,lookup):
    src=lookup.get(s.id)
    return {'source_path':src['file_name'],'sha256':src['sha256'],'dataset':s.title,
            'field':s.field,'sample_locators':s.locators[:3], 'segment':s.segment,
            'rows_examined':len(s.values),'rows_omitted_in_segment':s.omitted}


def mark_time(s):
    regular,days=s.regularity()
    return {'time_regular':regular,'step_days':days,'period_unit':'dias' if regular else 'observacoes_consecutivas'}


def analyze(cfg,db):
    started=time.monotonic()
    rows=select_series(db,cfg.max_series)
    lookup={int(r['id']):r for r in rows}
    acc=Accelerator(cfg.device)
    seeds=read_seeds(cfg.seed_file)+get_patterns(db)
    stale_knowledge=validate_origins(db)
    findings=[];pending=[];stats={'series_selected':len(rows),'series_total':db.execute("SELECT count(*) FROM series s JOIN datasets d ON s.dataset_id=d.id JOIN sources src ON d.source_id=src.id WHERE src.status='ok'").fetchone()[0],
       'files_total':db.execute("SELECT count(*) FROM sources WHERE status='ok'").fetchone()[0],
       'segments_examined':0,'points_scanned':0,'motif_anchors_budget':cfg.max_motif_anchors,
       'cross_pairs_tested':0,'triple_groups_tested':0,'ghost_pairs_tested':0,
       'seed_patterns':len(seeds),'formulas':db.execute("SELECT count(*) FROM formulas f JOIN sources s ON f.source_id=s.id WHERE s.status='ok'").fetchone()[0]}
    selected=ranked_recipes(db)
    primary=[]
    limit_reached=False
    # Checkpoint atomico por serie. Os dados de fonte / configuracao integram a chave.
    # Uma interrupcao durante uma serie refaz apenas aquela serie, nunca promove dados parciais.
    checkpoint_path=Path(cfg.workspace)/'checkpoint_analysis.json'
    sig=canonical_hash({'manifest':manifest(db),
        'config':{k:v for k,v in cfg.__dict__.items() if k!='limit_seconds'},
        'seeds':seeds,'recipes':selected})
    first_idx=0
    if checkpoint_path.exists():
        try:
            saved=json.loads(checkpoint_path.read_text(encoding='utf-8'))
            if saved.get('signature')==sig and 0<=int(saved['next_index'])<=len(rows):
                first_idx=int(saved['next_index'])
                findings=saved['findings'];pending=saved['pending'];stats=saved['stats']
        except (ValueError,KeyError,TypeError,UnicodeError):pass
    def checkpoint(next_index):
        tmp=checkpoint_path.with_suffix('.tmp')
        tmp.write_text(json.dumps({'signature':sig,'next_index':next_index,
                    'findings':findings,'pending':pending,'stats':stats},ensure_ascii=False,default=str),encoding='utf-8')
        os.replace(tmp,checkpoint_path)
    if first_idx:
        for previous in rows[:first_idx]:
            head=next(stream_segments(db,previous,cfg.max_points_per_series,
                                      overlap=max(128,cfg.max_period*4)),None)
            if head is not None:primary.append(head)
    def append(kind,title,method,ss,details,status='observado',tests=None):
        if len(findings)>=cfg.max_findings:return
        ev=[evidence_for(s,lookup) for s in ss]
        findings.append(make_finding(kind,title,method,ev,details,status,tests))

    for idx,row in enumerate(rows[first_idx:],start=first_idx):
        if cfg.limit_seconds and time.monotonic()-started>cfg.limit_seconds:
            limit_reached=True;break
        is_first=True
        for s in stream_segments(db,row,cfg.max_points_per_series,overlap=max(128,cfg.max_period*4)):
            stats['segments_examined']+=1;stats['points_scanned']+=len(s.values)
            if is_first:primary.append(s);is_first=False
            if len(s.values)<cfg.min_series_points:continue
            consecutive=bool(np.all(np.diff(s.rows)==1))
            regular,days=s.regularity()
            # pattern on sample row indices -> period assumes equal steps
            if consecutive:
                for recipe in selected:
                    try:v=apply_recipe(s.values,lookup_recipe(db,recipe))
                    except Exception:continue
                    ps=period_candidates(v,cfg.max_period)
                    if ps:
                        p=ps[0]
                        append('periodicidade',f'{s.label()}: recorrencia de {p["period"]} observacoes',
                               'autocorrelacao_detrendida_train_holdout', [s],
                               {'period':p,'recipe':recipe,'temporal':mark_time(s),'note':'Nao implica causa; janela teste nao escolheu periodo'},
                               'suportado',tests=[{'type':'temporal_holdout','passed':True,'metrics':p}])
                        break
                tr=trend_candidate(s.values)
                if tr:append('tendencia',f'{s.label()}: tendencia persistente','spearman_train_holdout',[s],tr,
                             'suportado',[{'type':'temporal_holdout','passed':True,'metrics':tr}])
                change=changepoint_candidate(s.values)
                if change:
                    change['original_row']=int(s.rows[change['index']])
                    append('mudanca_regime',f'{s.label()}: mudanca de nivel','split_variancia',[s],change)
                motifs=motif_candidates(s.values,cfg.motif_windows,acc,cfg.max_motif_anchors,.95)
                for m in motifs[:2]:
                    m['original_rows']=[int(s.rows[z['start']]) for z in m['occurrences']]
                    append('motivo',f'{s.label()}: subsequencia reaparece','correlacao_de_janelas',[s],m)
                    if len(m['occurrences'])>=3:
                        starts=m['original_rows'];delta=np.diff(starts)
                        if len(delta)>=2 and np.std(delta)/max(1,np.mean(delta))<.15:
                            append('meta_padrao',f'{s.label()}: repeticao periodica de um motivo',
                                   'padrao_das_ocorrencias',[s],{'window':m['window'],
                                        'gaps':delta.tolist(),'source_pattern_rows':starts})
                for seed in seeds:
                    # nao altera o objetivo da busca livre: executa busca guiada em paralelo
                    if seed['target'] and seed['target'].lower() not in s.label().lower():continue
                    hits=detect_seed(s.values,seed['values'],acc,cfg.seed_similarity_threshold)
                    if hits:
                        append('padrao_semente',f'{seed["id"]}: similaridades em {s.label()}',
                               'correlacao_de_janelas_normalizada',[s],
                               {'seed_id':seed['id'],'seed_description':seed['description'],
                                'occurrences':[{'original_row':int(s.rows[h['start']]),'score':h['score']} for h in hits],
                                'similarity_threshold':cfg.seed_similarity_threshold,'seed_is_hint_not_proof':True},'hipotese')
            elif len(s.values)>5:
                pending.append({'series':s.label(),'reason':'posicoes com lacunas: periodicidade em linhas ignorada para evitar periodicidade falsa'})
            if len(findings)>=cfg.max_findings:break
        checkpoint(idx+1)
        if len(findings)>=cfg.max_findings:break

    if limit_reached:
        stats['patterns_found']=len(findings)
        stats['seconds']=round(stats.get('seconds',0)+time.monotonic()-started,3)
        stats['completed']=False
        stats['backend']=acc.note;stats['meta_recipes_tried']=selected
        stats['source_manifest_hash']=canonical_hash(manifest(db))
        return findings,stats,pending+[{'reason':'limit_seconds','note':'parcial: proxima execucao retoma a partir do checkpoint'}]

    # relacoes entre campos (primeiro segmento, limitado: transparente)
    for a,b in combinations(primary,2):
        if stats['cross_pairs_tested']>=cfg.max_pairs or len(findings)>=cfg.max_findings:break
        stats['cross_pairs_tested']+=1
        rel=relation_candidate(a,b)
        if rel:
            basis=rel['basis']
            status='suportado' if basis=='mesma_tabela_mesma_linha' else 'hipotese'
            append('relacao',f'{b.label()} ~= a*({a.label()}) + b',
                   'regressao_cronologica_fora_amostra',[a,b],rel,status,
                   [{'type':'holdout','passed':True,'metrics':{'r2':rel['holdout_r2']}}])
        if a.dataset_id==b.dataset_id:
            stats['ghost_pairs_tested']+=1
            ghost=ghost_candidates(a,b)
            if ghost:
                append('variavel_fantasma',f'Variavel ausente hipotetica entre {a.field} e {b.field}',
                       'regressao_residual_latente_fora_amostra',[a,b],ghost,'hipotese',
                       [{'type':'holdout','passed':True,'metrics':{'gain':ghost['holdout_gain']}}])
    if len(findings)<cfg.max_findings:
        algebraic,number=algebraic_candidates(primary,cfg.max_triples)
        stats['triple_groups_tested']=number
        for r in algebraic:
            ss=[next(s for s in primary if s.id==r[key]) for key in ('target','a','b')]
            append('identidade_algebrica',f'{ss[0].field} ~= {ss[1].field} {r["operation"]} {ss[2].field}',
                   'operacao_algebrica_train_holdout',[ss[0],ss[1],ss[2]],r,'suportado',
                   [{'type':'holdout','passed':True,'metrics':{'rel_mae':r['holdout_rel_mae']}}])

    # similaridade de formulas: estrutura de expressao, nao equivalencia semantica
    groups=list(db.execute('''SELECT f.normalized,COUNT(*) AS n FROM formulas f JOIN sources s ON f.source_id=s.id WHERE s.status='ok' AND f.normalized!=''
               GROUP BY f.normalized HAVING n>1 ORDER BY n DESC LIMIT 30'''))
    for g in groups:
        examples=list(db.execute('''SELECT f.sheet,f.cell,f.expression,s.path,s.sha256
                     FROM formulas f JOIN sources s ON f.source_id=s.id WHERE f.normalized=? AND s.status='ok' LIMIT 5''',(g['normalized'],)))
        finding=make_finding('formula_estrutura','Estrutura de formula repetida',
                            'assinatura_sintatica_nao_equivalencia',
                            [{'source_path':r['path'],'sha256':r['sha256'],'dataset':r['sheet'],
                              'field':r['cell'],'sample_locators':[f"{r['sheet']}!{r['cell']}"],
                              'rows_examined':1} for r in examples],
                            {'normalized':g['normalized'],'count':g['n'],
                             'examples':[{'cell':r['cell'],'formula':r['expression']} for r in examples]},
                            'observado')
        if len(findings)<cfg.max_findings:findings.append(finding)

    if stale_knowledge:pending.append({'reason':'external_knowledge_changed','paths':stale_knowledge})
    if len(rows)<stats['series_total']:pending.append({'reason':'max_series_limit','excluded':stats['series_total']-len(rows)})
    if stats['cross_pairs_tested']>=cfg.max_pairs:pending.append({'reason':'max_pairs_limit'})
    if len(findings)>=cfg.max_findings:pending.append({'reason':'max_findings_limit'})
    stats['patterns_found']=len(findings)
    stats['seconds']=round(stats.get('seconds',0)+time.monotonic()-started,3)
    stats['completed']=True
    stats['backend']=acc.note
    stats['meta_recipes_tried']=selected
    stats['source_manifest_hash']=canonical_hash(manifest(db))
    if checkpoint_path.exists():checkpoint_path.unlink()
    return findings,stats,pending
