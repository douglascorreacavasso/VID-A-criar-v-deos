# -*- coding: utf-8 -*-
"""Minerador de REGRAS, FÓRMULAS e RECEITAS do VID&A (Claude, 18/11/2026, infraestrutura; regra do doug: todo programa
tira das próprias atividades, ajustes e testes as regras, fórmulas e receitas, e guarda no próprio grafo GEP para entrar
de uma vez no Nerael depois).

Fontes (todas do próprio programa):
- laço de crítica (laco_vida\\<id>\\v2\\historico.jsonl): que valor de parâmetro sobe ou derruba a nota da banca -> REGRAS;
  relação entre parâmetro numérico e nota (reta e ponto ótimo) -> FÓRMULAS; melhores parâmetros por vídeo -> RECEITAS;
- estudo do corpus (pedido x medido): atraso médio entre a troca pedida e a medida, ritmo de cortes -> FÓRMULAS;
- Animar 3D (fichas): tempo de fazer por objeto -> FÓRMULA; roteiro escolhido por tipo de imagem -> RECEITA;
- notas do doug (VIDA_animar3d_avaliacoes_*.json em Downloads, saídas avaliadas) -> REGRAS com origem douglas_feedback.
Nada é apagado: regra que já existe ganha estatística nova no histórico dos fatos.
"""
import glob
import json
import math
import os
import time

import numpy as np

DADOS = r'E:\PROJETOS NERAEL\10 - VID&A (videos)'
DOWNLOADS = os.path.join(os.path.expanduser('~'), 'Downloads')


def _ler_jsonl(p):
    out = []
    try:
        with open(p, encoding='utf-8') as f:
            for l in f:
                try:
                    out.append(json.loads(l))
                except Exception:
                    pass
    except OSError:
        pass
    return out


def _historicos(excluir=None):
    """historico.jsonl do laço (v2/v3; o v4_fiel e as pastas de teste ficam de fora). excluir = id de vídeo que não entra
    (teste deixando um de fora: o vídeo testado não pode usar o que aprendeu dele mesmo)."""
    out = []
    for hist in glob.glob(os.path.join(DADOS, 'laco_vida', '*', 'v*', 'historico.jsonl')):
        partes = hist.split(os.sep)
        if partes[-2] not in ('v2', 'v3') or (excluir and partes[-3] == str(excluir)):
            continue
        out.append(hist)
    return out


def regras_do_laco(min_n=8, min_lift=0.01, excluir=None):
    """para cada parâmetro: nota média com cada valor contra sem ele, em cada vídeo; junta os vídeos (efeito médio)."""
    efeitos = {}                      # (param, valor) -> lista de lifts por vídeo
    numericos = {}                    # param -> lista de (x, nota) normalizados por vídeo
    for hist in _historicos(excluir):
        linhas = [l for l in _ler_jsonl(hist) if l.get('nota', 0) > 0 and isinstance(l.get('params'), dict)]
        if len(linhas) < 2 * min_n:
            continue
        notas = np.array([l['nota'] for l in linhas])
        base = notas.mean()
        for k in linhas[0]['params']:
            vals = [l['params'].get(k) for l in linhas]
            if all(isinstance(v, (bool, str)) for v in vals):
                for v in set(vals):
                    com = notas[[x == v for x in vals]]
                    sem = notas[[x != v for x in vals]]
                    if len(com) >= min_n and len(sem) >= min_n:
                        efeitos.setdefault((k, str(v)), []).append(float(com.mean() - sem.mean()))
            elif all(isinstance(v, (int, float)) for v in vals) and len(set(vals)) > 4:
                x = np.array(vals, float)
                numericos.setdefault(k, []).append((x, notas - base))
    regras = []
    for (k, v), lifts in efeitos.items():
        m = float(np.mean(lifts))
        if abs(m) >= min_lift and len(lifts) >= 1:
            sinal = 'sobe' if m > 0 else 'derruba'
            regras.append({'chave': f'regra_param_{k}_{v}', 'tipo': 'regra',
                           'texto': f'No VID&A, usar {k} = {v} {sinal} a nota da banca em {abs(m):.3f} (média de {len(lifts)} vídeo(s)).',
                           'fatos': {'parametro': k, 'valor': v, 'efeito_medio': round(m, 4), 'videos': len(lifts), 'fonte': 'laço de crítica'},
                           'liga': [f'param_{k}']})
    formulas = []
    for k, pares in numericos.items():
        x = np.concatenate([p[0] for p in pares])
        y = np.concatenate([p[1] for p in pares])
        if len(x) < 20 or np.std(x) < 1e-9:
            continue
        a2, a1, a0 = np.polyfit(x, y, 2)
        r = float(np.corrcoef(x, y)[0, 1]) if np.std(y) > 1e-9 else 0.0
        otimo = None
        if a2 < 0:
            xo = -a1 / (2 * a2)
            if x.min() <= xo <= x.max():
                otimo = round(float(xo), 3)
        if abs(r) >= 0.12 or otimo is not None:
            formulas.append({'chave': f'formula_param_{k}', 'tipo': 'padrao',
                             'texto': (f'Fórmula do VID&A: variação da nota ≈ {a2:.4f}·{k}² + {a1:.4f}·{k} + {a0:.4f}'
                                       + (f'; melhor {k} ≈ {otimo}' if otimo is not None else '') + f' (correlação {r:.2f}, {len(x)} ciclos).'),
                             'fatos': {'parametro': k, 'a2': round(float(a2), 6), 'a1': round(float(a1), 6), 'a0': round(float(a0), 6),
                                       'otimo': otimo, 'correlacao': round(r, 3), 'n': int(len(x)), 'fonte': 'laço de crítica'},
                             'liga': [f'param_{k}']})
    return regras, formulas


def receitas_do_laco(excluir=None):
    out = []
    estados = []
    for d in glob.glob(os.path.join(DADOS, 'laco_vida', '*')):          # por vídeo: a versão mais nova do laço
        if excluir and os.path.basename(d) == str(excluir):
            continue
        for v in ('v3', 'v2'):
            if os.path.exists(os.path.join(d, v, 'estado.json')):
                estados.append(os.path.join(d, v, 'estado.json'))
                break
    for est in estados:
        try:
            e = json.load(open(est, encoding='utf-8'))
        except Exception:
            continue
        if not e.get('melhor'):
            continue
        vid = est.split(os.sep)[-3]
        p = e['melhor_params']
        resumo = ', '.join(f'{k}={v if not isinstance(v, float) else round(v, 2)}' for k, v in sorted(p.items()))
        out.append({'chave': f'receita_replica_{vid}', 'tipo': 'receita',
                    'texto': f'Receita que mais agradou a banca na réplica do vídeo {vid} (nota {e["melhor"]["nota"]:.3f}): {resumo}'[:590],
                    'fatos': {'video': vid, 'nota': e['melhor']['nota'], 'parametros': p, 'ciclos': e.get('ciclos'),
                              'pior_critico': (e['melhor'].get('pior') or {}).get('critico'), 'fonte': 'laço de crítica'},
                    'liga': [f'receita_pv_{vid}']})
    return out


def formulas_do_corpus():
    erros, cenas = [], []
    for al in glob.glob(os.path.join(DADOS, 'CORPUS_PIXVERSE', '*', 'estudo', 'alinhamento.json')):
        try:
            a = json.load(open(al, encoding='utf-8'))
        except Exception:
            continue
        erros += [p['erro_s'] for p in a.get('pares', []) if abs(p['erro_s']) < 2]
    for md in glob.glob(os.path.join(DADOS, 'CORPUS_PIXVERSE', '*', 'estudo', 'medidas.json')):
        try:
            m = json.load(open(md, encoding='utf-8'))
            cenas.append((m['duracao_s'], m['ritmo']['cortes']))
        except Exception:
            pass
    out = []
    if len(erros) >= 5:
        e = np.array(erros)
        out.append({'chave': 'formula_atraso_troca', 'tipo': 'padrao',
                    'texto': f'Nos vídeos do PixVerse estudados, a troca aparece em média {e.mean():+.2f} s em relação ao tempo pedido (desvio {e.std():.2f} s, {len(e)} trocas): t_medido ≈ t_pedido {e.mean():+.2f} s.',
                    'fatos': {'media_s': round(float(e.mean()), 3), 'desvio_s': round(float(e.std()), 3), 'n': len(e), 'fonte': 'estudo do corpus'},
                    'liga': ['transicao_cortina']})
    if len(cenas) >= 5:
        d = np.array([c[0] for c in cenas])
        n = np.array([c[1] for c in cenas])
        b, a = np.polyfit(d, n, 1)
        out.append({'chave': 'formula_cortes_por_duracao', 'tipo': 'padrao',
                    'texto': f'Ritmo do corpus: nº de cortes ≈ {b:.2f}·duração(s) {a:+.2f} ({len(cenas)} vídeos; um corte a cada {d.sum() / max(1, n.sum()):.1f} s em média).',
                    'fatos': {'inclinacao': round(float(b), 4), 'intercepto': round(float(a), 3), 'segundos_por_corte': round(float(d.sum() / max(1, n.sum())), 2),
                              'n': len(cenas), 'fonte': 'estudo do corpus'}, 'liga': ['transicao_corte']})
    return out


def do_animar3d():
    fichas = []
    for js in glob.glob(os.path.join(DADOS, 'animar3d', '*', '*.json')):
        try:
            f = json.load(open(js, encoding='utf-8'))
            if not f.get('erro'):
                fichas.append(f)
        except Exception:
            pass
    out = []
    if len(fichas) >= 10:
        o = np.array([f.get('objetos', 0) for f in fichas], float)
        s = np.array([f.get('segundos_para_fazer', 0) for f in fichas], float)
        b, a = np.polyfit(o, s, 1)
        out.append({'chave': 'formula_tempo_animar3d', 'tipo': 'padrao',
                    'texto': f'Animar 3D: tempo para fazer 6 s de vídeo ≈ {a:.1f} s + {b:.2f} s por objeto ({len(fichas)} vídeos).',
                    'fatos': {'base_s': round(float(a), 2), 'por_objeto_s': round(float(b), 3), 'n': len(fichas), 'fonte': 'Animar 3D'}, 'liga': []})
        cont = {}
        for f in fichas:
            cont.setdefault(f['modo'], {}).setdefault(f['roteiro'], 0)
            cont[f['modo']][f['roteiro']] += 1
        for modo, rs in cont.items():
            out.append({'chave': f'receita_animar3d_{modo}', 'tipo': 'receita',
                        'texto': f'Animar 3D, imagem do tipo {modo}: roteiros usados {", ".join(f"{r} ({n})" for r, n in sorted(rs.items(), key=lambda kv: -kv[1]))}.',
                        'fatos': {'modo': modo, 'roteiros': rs, 'fonte': 'Animar 3D'}, 'liga': []})
    # notas do doug na galeria (arquivo salvo pelo botão 💾 em Downloads)
    notas = {}
    por_chave = {f"{f['grupo']}-{f['numero']:03d}": f for f in fichas}
    for arq in glob.glob(os.path.join(DOWNLOADS, 'VIDA_animar3d_avaliacoes_*.json')):
        try:
            for it in json.load(open(arq, encoding='utf-8')).get('itens', []):
                f = por_chave.get(it.get('item'))
                if f and isinstance(it.get('nota'), (int, float)) and 'teste do claude' not in str(it.get('anotacao', '')).lower():
                    notas.setdefault((f['modo'], f['roteiro']), []).append(it['nota'])
        except Exception:
            pass
    for (modo, rot), ns in notas.items():
        out.append({'chave': f'regra_doug_animar3d_{modo}_{rot}', 'tipo': 'regra', 'origem': 'douglas_feedback',
                    'texto': f'Nota do doug: no Animar 3D, roteiro "{rot}" em imagem {modo} recebeu média {np.mean(ns):.1f}/10 ({len(ns)} notas).',
                    'fatos': {'modo': modo, 'roteiro': rot, 'media': round(float(np.mean(ns)), 2), 'n': len(ns), 'fonte': 'galeria Animar 3D'}, 'liga': []})
    return out


def consertos_do_laco(excluir=None, min_tent=4):
    """REGRAS DE CONSERTO (25/11, pedido da validação de 19/11: o laço não usava o que aprendeu).
    Lendo o histórico em ordem: quando o pior crítico da melhor réplica era X e o laço mexeu no parâmetro P,
    quantas vezes a nota subiu, quanto subiu e para que lado P andou nas vezes que deu certo.
    Vira: "quando o pior é X, mexer primeiro em P (sobe em N% das tentativas, para cima/baixo)"."""
    cont = {}                                     # (critico, param) -> [tentativas, subidas, ganho, direcao_soma]
    for hist in _historicos(excluir):
        linhas = [l for l in _ler_jsonl(hist) if isinstance(l.get('params'), dict)]
        melhor_p, melhor_n, pior = None, None, None
        for l in linhas:
            p = l['params']
            if melhor_p is not None and pior:
                mud = [k for k in p if p.get(k) != melhor_p.get(k)]
                if 0 < len(mud) <= 3:
                    ganho = (l.get('nota') or 0) - melhor_n
                    for k in mud:
                        c = cont.setdefault((pior, k), [0, 0, 0.0, 0.0])
                        c[0] += 1
                        if l.get('subiu'):
                            c[1] += 1
                            c[2] += ganho / len(mud)
                            a, b = melhor_p.get(k), p.get(k)
                            if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
                                c[3] += 1 if b > a else -1
            if l.get('subiu') or melhor_p is None:
                melhor_p, melhor_n = p, l.get('nota') or 0
                pior = (l.get('pior') or {}).get('critico')
    out = []
    for (crit, k), (n, s, g, d) in cont.items():
        if n < min_tent:
            continue
        taxa = (s + 0.5) / (n + 2)                 # suavizada: poucas tentativas não viram certeza
        out.append({'chave': f'conserto_{crit}_{k}'.replace(' ', '_'), 'tipo': 'regra',
                    'texto': (f'Conserto no VID&A: quando o pior crítico é "{crit}", mexer em {k} fez a nota subir em {s} de {n} tentativas'
                              + (f' (ganho médio {g / s:.3f}' + (', melhor para cima' if d > 0 else ', melhor para baixo' if d < 0 else '') + ')' if s else '') + '.'),
                    'fatos': {'critico': crit, 'parametro': k, 'tentativas': n, 'subidas': s, 'taxa': round(taxa, 4),
                              'ganho_medio': round(g / s, 4) if s else 0.0, 'direcao': (1 if d > 0 else -1 if d < 0 else 0), 'fonte': 'laço de crítica'},
                    'liga': [f'param_{k}']})
    return out


def minerar(excluir=None):
    regras, formulas = regras_do_laco(excluir=excluir)
    itens = regras + formulas + consertos_do_laco(excluir) + receitas_do_laco(excluir) + formulas_do_corpus() + do_animar3d()
    return itens


def gravar(itens, caminho_gep=None):
    """grava no grafo do VID&A (um fio só, pelo Grafo) e num resumo legível."""
    from . import grafo
    g = grafo.Grafo(caminho_gep) if caminho_gep else grafo.Grafo()
    if not g.ok:
        raise RuntimeError(g.erro)

    def fn():
        gg = g.g
        novos = atualizados = 0
        with gg.lote():
            for it in itens:
                nid = f'vida:{it["chave"]}'.lower()
                existia = gg.con.execute('SELECT fatos FROM gep_nos WHERE id=?', (nid,)).fetchone()
                fatos = dict(it['fatos'], minerado_em=time.strftime('%Y-%m-%d %H:%M'))
                origem = it.get('origem', 'uso_programa')
                if existia:
                    velho = json.loads(existia[0] or '{}')
                    hist = (velho.get('historico') or [])[-30:] + [{k: v for k, v in velho.items() if k != 'historico'}]
                    fatos['historico'] = hist
                    gg.con.execute('UPDATE gep_nos SET texto=?, fatos=? WHERE id=?', (it['texto'][:600], json.dumps(fatos, ensure_ascii=False), nid))
                    atualizados += 1
                else:
                    gg.no(it['chave'], it['texto'][:600], tipo=it['tipo'], camada='conhecimento_minerado', fatos=fatos, origem=origem)
                    novos += 1
                for alvo in it.get('liga', []):
                    aid = f'vida:{alvo}'.lower()
                    if not gg.con.execute('SELECT 1 FROM gep_nos WHERE id=?', (aid,)).fetchone():
                        gg.no(alvo, alvo.replace('_', ' '), tipo='conceito', camada='parametros' if alvo.startswith('param_') else 'pecas', origem='claude_infraestrutura')
                    gg.aresta(nid, aid, 'regra' if False else ('causa' if it['tipo'] == 'regra' else 'exemplo_de' if it['tipo'] == 'receita' else 'variavel_de'), 1.0,
                              fatos={'fonte': it['fatos'].get('fonte')}, origem=origem)
        return novos, atualizados
    novos, atualizados = g._chamar(fn, espera=300)
    g.fechar()
    return novos, atualizados


def relatorio(itens, destino):
    linhas = ['# Conhecimento minerado pelo VID&A', '', f'*Gerado em {time.strftime("%d/%m/%Y %H:%M")} pelo minerador do programa (fora do Nerael). '
              'Tudo está no grafo E:\\NERAEL_GEP\\vida.gep.sqlite, camada conhecimento_minerado, para entrar no Nerael depois.*', '']
    for titulo, tipo in (('Regras', 'regra'), ('Fórmulas', 'padrao'), ('Receitas', 'receita')):
        sel = [i for i in itens if i['tipo'] == tipo]
        linhas += [f'## {titulo} ({len(sel)})', ''] + [f'- {i["texto"]}' for i in sel] + ['']
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    open(destino, 'w', encoding='utf-8').write('\n'.join(linhas))
