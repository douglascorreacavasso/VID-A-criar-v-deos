# -*- coding: utf-8 -*-
"""Receita = o que foi pedido x o que saiu (Claude, 16/11/2026, infraestrutura).

alinhar(composição, medidas): cada marca de tempo do pedido é casada com o evento medido mais perto (corte, troca escondida,
dissolver). Dá a nota de fidelidade (o vídeo obedeceu ao tempo pedido?) e a câmera pedida x a medida.
receita(composição, medidas): a sequência de peças (duração, câmera, transição, papel da referência, paleta) que o VID&A
consegue refazer com o motor próprio. É isso que vai para o grafo e para a criatividade.
"""
import os

DIC_TRANS = {'cortina': 'cortina', 'match_cut': 'match_cut', 'dissolver': 'dissolver', 'fade_preto': 'fade_preto', 'flash': 'flash',
             'giro': 'giro', 'corte': 'corte', 'continua': 'corte'}


def eventos(m):
    ev = [(c['inicio_s'], 'corte') for c in m.get('cenas', [])[1:]]
    ev += [(t, 'troca') for t in m.get('trocas_escondidas_s', [])]
    ev += [((d['inicio_s'] + d['fim_s']) / 2, 'dissolver') for d in m.get('dissolver', [])]
    return sorted(ev)


def alinhar(comp, m):
    tr = comp.get('trechos') or []
    ev = eventos(m)
    marcas = [t['t0'] for t in tr[1:]]
    pares, erros = [], []
    for t in marcas:
        if not ev:
            break
        perto = min(ev, key=lambda e: abs(e[0] - t))
        err = round(perto[0] - t, 2)
        pares.append({'pedido_s': t, 'medido_s': perto[0], 'tipo': perto[1], 'erro_s': err})
        erros.append(abs(err))
    dur_ped = comp.get('formato', {}).get('duracao_s')
    nota_tempo = None
    if erros:
        nota_tempo = round(sum(max(0.0, 1 - e / 1.5) for e in erros) / len(erros), 3)
    cam_ped = set(comp.get('camera', {}))
    cam_med = set(x for c in m.get('cenas', []) for x in c.get('cameras', [c.get('camera')]) if x)
    comum = cam_ped & cam_med
    return {'pares': pares, 'nota_tempo': nota_tempo, 'erro_medio_s': round(sum(erros) / len(erros), 2) if erros else None,
            'duracao_pedida_s': dur_ped, 'duracao_medida_s': m.get('duracao_s'),
            'camera_pedida': sorted(cam_ped), 'camera_medida': sorted(cam_med), 'camera_em_comum': sorted(comum),
            'eventos_medidos': len(ev), 'marcas_pedidas': len(marcas)}


def receita(comp, m):
    """peças em ordem. Usa os trechos do pedido quando existem; senão, as cenas medidas."""
    pecas = []
    refs = comp.get('referencias', {})
    cenas = m.get('cenas', [])

    def cena_em(t):
        for c in cenas:
            if c['inicio_s'] - 0.05 <= t < c['fim_s']:
                return c
        return cenas[-1] if cenas else {}

    ev = eventos(m)
    if comp.get('trechos'):
        for i, t in enumerate(comp['trechos']):
            meio = (t['t0'] + t['t1']) / 2
            c = cena_em(meio)
            ent = 'corte'
            if i > 0:
                perto = min(ev, key=lambda e: abs(e[0] - t['t0'])) if ev else None
                if perto and abs(perto[0] - t['t0']) < 1.2:
                    ent = {'corte': 'corte', 'troca': 'cortina', 'dissolver': 'dissolver'}[perto[1]]
                pedidas = [DIC_TRANS[x] for x in t.get('transicao', []) if x in DIC_TRANS]
                if pedidas:
                    ent = pedidas[0]
            papel = [refs[r]['papel'] for r in t.get('refs', []) if r in refs]
            # a peça vai até a próxima marca (o pedido deixa buracos: 0–5 s, 6–7 s...); a última vai até o fim medido
            fim = comp['trechos'][i + 1]['t0'] if i + 1 < len(comp['trechos']) else max(t['t1'], float(m.get('duracao_s') or 0))
            pecas.append({'duracao': round(max(0.2, fim - t['t0']), 2), 'camera': (t['camera'] or [c.get('camera', 'fixa')])[0]
                          if t.get('camera') and t['camera'][0] in ('zoom_in', 'zoom_out', 'pan', 'tilt', 'orbita', 'travelling', 'na_mao', 'aerea', 'fixa')
                          else c.get('camera', 'fixa'),
                          'camera_medida': c.get('camera'), 'transicao': ent, 'refs': t.get('refs', []), 'papeis': papel,
                          'paleta': [p['cor'] for p in c.get('paleta', [])[:3]], 'texto': t.get('titulo', '')})
    else:
        for i, c in enumerate(cenas):
            ent = 'corte' if i else 'corte'
            pecas.append({'duracao': c['duracao_s'], 'camera': c.get('camera', 'fixa'), 'camera_medida': c.get('camera'),
                          'transicao': ent, 'refs': [], 'papeis': [], 'paleta': [p['cor'] for p in c.get('paleta', [])[:3]], 'texto': ''})
        for t in m.get('trocas_escondidas_s', []):      # troca escondida dentro de uma cena: vira duas peças com cortina
            for j, p in enumerate(pecas):
                ini = sum(x['duracao'] for x in pecas[:j])
                if ini + 0.5 < t < ini + p['duracao'] - 0.5:
                    a, b = round(t - ini, 2), round(p['duracao'] - (t - ini), 2)
                    novo = dict(p, duracao=b, transicao='cortina')
                    p['duracao'] = a
                    pecas.insert(j + 1, novo)
                    break
    return pecas


def plano_da_receita(pecas, fotos, formato=None, som=None):
    """transforma a receita em plano do motor, com as SUAS fotos (uma por peça, repetindo se faltar)."""
    f = dict(formato or {})
    cenas = []
    for i, p in enumerate(pecas):
        cenas.append({'imagem': fotos[i % len(fotos)] if fotos else None, 'duracao': max(0.4, min(60.0, p['duracao'])),
                      'camera': p['camera'], 'transicao': p['transicao'] if i else 'corte', 'trans_dur': 0.6 if p['transicao'] == 'cortina' else 0.45,
                      'texto': p.get('texto', '')[:60], 'fundo': (p.get('paleta') or ['#101018'])[0]})
    return {'formato': f, 'cenas': cenas, 'som': som or {'sfx': ['whoosh']}}


def proporcao_para_tamanho(prop, base=720):
    try:
        a, b = (int(x) for x in str(prop).split(':'))
    except Exception:
        a, b = 9, 16
    if a >= b:
        return {'largura': int(base * a / b) // 2 * 2, 'altura': base}
    return {'largura': base, 'altura': int(base * b / a) // 2 * 2}
