# -*- coding: utf-8 -*-
"""USO DO APRENDIDO no laço de réplica do VID&A (Claude, 25/11/2026, infraestrutura).

Por quê: a validação de 19/11 (RELATORIOS...\\19NOV_validacao_imagine_vida\\RELATORIO_19NOV_validacao.md, item 5) achou que
"nenhum código do VID&A lê essa camada": o minerador gravava regras e receitas no grafo e o laço sempre começava das
variáveis de fábrica e mudava parâmetros ao acaso. O doug segurou o laço e o corpus até provar que melhora (20/11).

O que este módulo faz (tudo vem do próprio programa: grafo vida.gep.sqlite, camada conhecimento_minerado):
1. PONTO DE PARTIDA: as receitas que mais agradaram a banca em vídeos PARECIDOS (orientação, duração, cortes, som,
   lâmina/pá, cenário) viram as primeiras tentativas, em vez de só a receita de fábrica;
2. CONSERTO GUIADO: quando o pior crítico da melhor réplica é X, o laço mexe primeiro nos parâmetros que mais vezes
   consertaram X (regras "conserto_*" do minerador), e para o lado que deu certo; 30 % das vezes ainda sorteia livre
   (para não ficar preso no que já sabe);
3. REGRAS FORTES: valor de parâmetro que sobe a nota em 3+ vídeos entra numa semente "fábrica + regras".

conhecimento(): lê do grafo (uso normal). conhecimento_de_minerador(excluir=id): calcula direto dos históricos deixando
um vídeo de fora (teste honesto: o vídeo testado não usa o que aprendeu dele mesmo).
"""
import json
import math
import os
import sqlite3

CAMINHO_GEP = os.environ.get('VIDA_GEP', r'E:\NERAEL_GEP\vida.gep.sqlite')
PISO = 0.12          # peso de um parâmetro sem nenhuma regra de conserto para aquele crítico
LIVRE = 0.3          # parte das mutações que continua livre


def conhecimento(caminho=None, excluir=None):
    """lê a camada conhecimento_minerado do grafo (só leitura)."""
    k = {'receitas': [], 'consertos': [], 'regras': [], 'fonte': 'grafo'}
    try:
        con = sqlite3.connect(f'file:{caminho or CAMINHO_GEP}?mode=ro', uri=True, timeout=10)
        linhas = con.execute("SELECT id, fatos FROM gep_nos WHERE camada='conhecimento_minerado'").fetchall()
        con.close()
    except Exception as ex:
        k['erro'] = repr(ex)[:200]
        return k
    for nid, fatos in linhas:
        try:
            f = json.loads(fatos or '{}')
        except Exception:
            continue
        nid = nid.lower()
        if nid.startswith('vida:receita_replica_') and isinstance(f.get('parametros'), dict):
            if not (excluir and str(f.get('video')) == str(excluir)):
                k['receitas'].append({'video': str(f.get('video')), 'nota': f.get('nota') or 0, 'parametros': f['parametros']})
        elif nid.startswith('vida:conserto_') and f.get('critico'):
            k['consertos'].append(f)
        elif nid.startswith('vida:regra_param_') and f.get('parametro'):
            k['regras'].append(f)
    return k


def conhecimento_de_minerador(excluir=None):
    from . import minerador
    regras, _ = minerador.regras_do_laco(excluir=excluir)
    return {'receitas': [{'video': r['fatos']['video'], 'nota': r['fatos']['nota'], 'parametros': r['fatos']['parametros']}
                         for r in minerador.receitas_do_laco(excluir)],
            'consertos': [c['fatos'] for c in minerador.consertos_do_laco(excluir)],
            'regras': [r['fatos'] for r in regras], 'fonte': f'minerador (sem o vídeo {excluir})' if excluir else 'minerador'}


# ------------------------------------------------------------------ vídeos parecidos
def assinatura(id_):
    """o que o estudo mediu do vídeo, em números comparáveis."""
    from . import corpus
    d = corpus.pasta(id_)
    try:
        m = json.load(open(os.path.join(d, 'estudo', 'medidas.json'), encoding='utf-8'))
    except Exception:
        return None
    ped = ''
    try:
        ped = open(os.path.join(d, 'pedido.txt'), encoding='utf-8').read().lower()
    except OSError:
        pass
    cams = [c.get('camera') for c in m.get('cenas', [])]
    return {'retrato': 1.0 if m['altura'] >= m['largura'] else 0.0,
            'dur': math.log1p(m.get('duracao_s') or 0),
            'cortes': math.log1p((m.get('ritmo') or {}).get('cortes') or 0),
            'trocas': math.log1p(len(m.get('trocas_escondidas_s') or [])),
            'som': 1.0 if m.get('som') else 0.0,
            'cam_fixa': (sum(c == 'fixa' for c in cams) / len(cams)) if cams else 0.0,
            'lamina': 1.0 if any(w in ped for w in ('never blend', 'blade', 'nunca mistur', 'sem mistur')) else 0.0,
            'fotos': math.log1p(len(corpus.fotos_de(id_)))}


def vizinhos(id_, receitas, n=2):
    a = assinatura(id_)
    if not a:
        return sorted(receitas, key=lambda r: -r['nota'])[:n]
    out = []
    for r in receitas:
        b = assinatura(r['video'])
        if not b:
            continue
        dist = math.sqrt(sum((a[k] - b[k]) ** 2 for k in a))
        out.append((dist - 0.5 * r['nota'], r))       # parecido e bem avaliado
    return [r for _, r in sorted(out, key=lambda x: x[0])[:n]]


def sementes(id_, espaco, base, k, travas=None, n_vizinhos=2):
    """primeiras tentativas do laço: receitas dos vídeos parecidos + fábrica com as regras fortes. Só chaves do espaço."""
    travas = travas or {}

    def caber(p):
        q = dict(base)
        for kk, v in p.items():
            if kk not in espaco or kk in travas:
                continue
            t = espaco[kk]
            if t[0] in ('real', 'inteiro') and isinstance(v, (int, float)) and not isinstance(v, bool):
                v = min(t[2], max(t[1], v))
                v = int(round(v)) if t[0] == 'inteiro' else float(v)
            elif t[0] == 'escolha' and v not in t[1]:
                continue
            elif t[0] == 'bool' and not isinstance(v, bool):
                continue
            q[kk] = v
        return q

    out = [caber(r['parametros']) for r in vizinhos(id_, k.get('receitas', []), n_vizinhos)]
    fortes = {}
    for r in k.get('regras', []):
        if (r.get('videos') or 0) >= 3 and (r.get('efeito_medio') or 0) >= 0.02:
            v = r['valor']
            v = True if v == 'True' else False if v == 'False' else v
            if r['parametro'] not in fortes or r['efeito_medio'] > fortes[r['parametro']][1]:
                fortes[r['parametro']] = (v, r['efeito_medio'])
    if fortes:
        out.append(caber({kk: v for kk, (v, _) in fortes.items()}))
    vistos, unicas = set(), []
    for p in out:
        chave = json.dumps(p, sort_keys=True, default=str)
        if chave not in vistos and p != base:
            vistos.add(chave)
            unicas.append(p)
    return unicas


def guia(k):
    """devolve fn(pior_critico) -> {parametro: (peso, direção)} a partir das regras de conserto."""
    tab = {}
    for c in k.get('consertos', []):
        peso = float(c.get('taxa') or 0) * (0.5 + min(1.0, 30 * float(c.get('ganho_medio') or 0)))
        tab.setdefault(c['critico'], {})[c['parametro']] = (peso, int(c.get('direcao') or 0))

    def fn(pior):
        return tab.get(pior) or {}
    fn.tabela = tab
    return fn
