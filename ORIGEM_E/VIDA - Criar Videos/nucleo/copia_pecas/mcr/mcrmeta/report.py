"""Relatorio sintetico legivel por IA e humano; armazenamento atomico no workspace."""
from __future__ import annotations
import json,datetime,uuid,os
from pathlib import Path
from .database import manifest,canonical_hash

def atomic_json(path,value):
    path=Path(path);tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
    os.replace(tmp,path)

def atomic_lines(path,rows):
    path=Path(path);tmp=path.with_suffix(path.suffix+'.tmp')
    with tmp.open('w',encoding='utf-8') as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False,default=str)+'\n')
    os.replace(tmp,path)

def export_run(cfg,db,findings,stats,pending):
    run_id=datetime.datetime.now(datetime.timezone.utc).strftime('RUN_%Y%m%dT%H%M%SZ_')+uuid.uuid4().hex[:6]
    rd=Path(cfg.workspace)/'runs'/run_id;rd.mkdir(parents=True)
    sources=manifest(db)
    core={'schema':'mcrmeta.ai.v3','run_id':run_id,'generated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
          'source_manifest_hash':canonical_hash(sources),'stats':stats,
          'status_legend':{'observado':'padrao no conjunto examinado, sem prova de generalizacao',
                           'hipotese':'explicacao candidata nao comprovada',
                           'suportado':'passou teste especificado, nao prova causalidade'},
          'top_findings':[{'id':f['id'],'type':f['kind'],'status':f['status'],
                           'title':f['title'],'method':f['method'],
                           'details':f['details'],'sources':[e['source_path'] for e in f['evidence']]} for f in findings[:25]],
          'next_steps':pending[:30],
          'details_file':'padroes.jsonl'}
    atomic_json(rd/'manifesto_fontes.json',sources)
    atomic_lines(rd/'padroes.jsonl',findings)
    atomic_lines(rd/'fila_pendente.jsonl',pending)
    atomic_json(rd/'resumo_para_ia.json',core)
    with db:
        db.execute('INSERT INTO runs(id,created_at,configuration_json,summary_json) VALUES(?,?,?,?)',
                   (run_id,core['generated_utc'],json.dumps(cfg.__dict__),json.dumps(stats)))
    groups={}
    for f in findings:groups[f['kind']]=groups.get(f['kind'],0)+1
    lines=[f'# MCR-META V3 — Execucao {run_id}','',
           '## Resumo',f"- Fontes: {stats['files_total']}; series selecionadas: {stats['series_selected']}/{stats['series_total']}",
           f"- Segmentos examinados: {stats['segments_examined']}; pontos processados nas janelas: {stats['points_scanned']}",
           f"- Descobertas candidatas: {stats['patterns_found']}; tempo: {stats['seconds']} s",
           f"- Aceleracao: {stats['backend']}",f'- Categorias: {groups}', '',
           '## Descobertas principais (com fontes auditaveis)', '']
    for f in findings[:40]:
        lines.append(f"### {f['id']}: {f['title']}")
        lines.append(f"- Estado: **{f['status']}**; metodo: `{f['method']}`")
        lines.append(f"- Resultados: `{json.dumps(f['details'],ensure_ascii=False,default=str)[:900]}`")
        lines.append('- Fontes: '+', '.join(f"`{e['source_path']}`" for e in f['evidence'][:4]))
        lines.append('')
    lines+=['## Cobertura e pendencias','']
    lines.extend('- '+json.dumps(x,ensure_ascii=False) for x in pending[:60])
    if not pending:lines.append('- Nenhuma pendencia de orcamento informada; ainda pode haver padroes nao identificados.')
    lines+=['','## Limites de interpretacao','',
            '- Sem LLM: algoritmos deterministas e estatisticos, nao inferencia semantica universal.',
            '- Observado/suportado NAO significa causalidade nem regra universal.',
            '- Hipotese de variavel fantasma = explicacao matematica ficticia sujeita a falsificacao.',
            '- O motor nao examina todas as formulas possiveis. Os limites sao configuraveis e auditados.',
            '- Formulas XLSX nao sao executadas; caches podem estar ausentes ou desatualizados.',
            '- Relacoes entre arquivos por data, sem chave de identidade, sao apenas hipoteses.',
            '- Um verificador local confere hashes e formato; nao prova causalidade/verdade cientifica.',
            '']
    (rd/'relatorio_humano.md').write_text('\n'.join(lines),encoding='utf-8')
    return rd
