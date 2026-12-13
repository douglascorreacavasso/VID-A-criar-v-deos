"""Importacao explícita de sementes e estrategias mineradas; nunca importar como fato comprovado."""
from __future__ import annotations
import json,math
from pathlib import Path
from .database import sha_file,ensure_knowledge

OPERATORS={'diff','detrend','smooth3','zscore'}

def valid_recipe(ops):
    return isinstance(ops,list) and 1<=len(ops)<=4 and all(isinstance(x,str) and x in OPERATORS for x in ops)

def import_file(db,path):
    ensure_knowledge(db)
    p=Path(path).expanduser().resolve(strict=True)
    if p.stat().st_size>20*1024*1024:raise ValueError('biblioteca de conhecimento >20MB; divida em arquivos')
    src=json.loads(p.read_text(encoding='utf-8'))
    if not isinstance(src,dict):raise ValueError('biblioteca deve ser objeto JSON')
    digest=sha_file(p)
    counts={'pattern':0,'recipe':0,'rule':0,'invalid':0}
    with db:
        db.execute('DELETE FROM external_knowledge WHERE origin_path=?',(str(p),))
        for in_key,kind in [('patterns','pattern'),('recipes','recipe'),('rules','rule')]:
            items=src.get(in_key,[])
            if not isinstance(items,list) or len(items)>5000:raise ValueError(f'{in_key} deve ser lista de ate 5000')
            for i,x in enumerate(items):
                if not isinstance(x,dict):counts['invalid']+=1;continue
                kid=str(x.get('id','')).strip()
                if not kid or len(kid)>128:counts['invalid']+=1;continue
                if kind=='pattern':
                    val=x.get('values')
                    good=isinstance(val,list) and 4<=len(val)<=1024 and all(isinstance(n,(int,float)) and not isinstance(n,bool) and math.isfinite(n) for n in val)
                elif kind=='recipe':good=valid_recipe(x.get('ops'))
                else:good=isinstance(x.get('expression'),str) and len(x['expression'])<4096
                if not good:counts['invalid']+=1;continue
                db.execute('INSERT INTO external_knowledge(origin_path,origin_sha256,kind,knowledge_id,payload_json) VALUES(?,?,?,?,?)',
                           (str(p),digest,kind,kid,json.dumps(x,ensure_ascii=False)))
                counts[kind]+=1
    return {'origin':str(p),'sha256':digest,'imported':counts,
            'warning':'regras/receitas importadas sao candidatas, sem execucao automatica de codigo'}

def get_patterns(db):
    ensure_knowledge(db)
    out=[]
    for x in db.execute("SELECT knowledge_id,payload_json,origin_path,origin_sha256 FROM external_knowledge WHERE kind='pattern'"):
        try:
            if sha_file(x['origin_path']) != x['origin_sha256']:continue
        except OSError:continue
        payload=json.loads(x['payload_json'])
        out.append({'id':x['knowledge_id'],'values':payload['values'],
                    'description':payload.get('description',''), 'target':payload.get('target'),
                    'origin_path':x['origin_path'],'origin_sha256':x['origin_sha256']})
    return out

def get_recipes(db):
    ensure_knowledge(db)
    out={}
    for x in db.execute("SELECT knowledge_id,payload_json,origin_path,origin_sha256 FROM external_knowledge WHERE kind='recipe'"):
        try:
            if sha_file(x['origin_path']) != x['origin_sha256']:continue
        except OSError:continue
        out[x['knowledge_id']]=json.loads(x['payload_json'])['ops']
    return out

def validate_origins(db):
    ensure_knowledge(db)
    out=[];seen=set()
    for r in db.execute('SELECT origin_path,origin_sha256 FROM external_knowledge'):
        path=r['origin_path']
        if path in seen:continue
        seen.add(path)
        try:valid=sha_file(path)==r['origin_sha256']
        except OSError:valid=False
        if not valid:out.append(path)
    return out
