# -*- coding: utf-8 -*-
"""Planejador do VID&A (Claude, 16/11/2026, infraestrutura): pedido em palavras + fotos -> plano que o motor sabe fazer.

Modo DO ZERO do CIS: a pessoa aponta (pedido curto), o programa pergunta o que falta e monta por baixo.
Usa a composição (leitor de pedido), os pesos do grafo (o que já teve nota boa) e a criatividade separada (sequências novas).
Tudo o que o planejador assumiu sozinho volta em 'assumido', para a tela mostrar antes de rodar.
"""
import datetime
import os
import re

try:
    from . import composicao, receita
except ImportError:
    import composicao
    import receita

CORES = {
    'quente': {'temperatura': 0.45}, 'dourad': {'temperatura': 0.5, 'saturacao': 0.1}, 'frio': {'temperatura': -0.45},
    'azulad': {'temperatura': -0.5}, 'vintage': {'temperatura': 0.3, 'saturacao': -0.35, 'grao': 0.4, 'vinheta': 0.5},
    'retrô': {'temperatura': 0.3, 'saturacao': -0.3, 'grao': 0.35}, 'retro': {'temperatura': 0.3, 'saturacao': -0.3, 'grao': 0.35},
    'contraste': {'contraste': 0.35}, 'vinheta': {'vinheta': 0.6}, 'granul': {'grao': 0.5}, 'grão': {'grao': 0.5},
    'preto e branco': {'saturacao': -1.0, 'contraste': 0.2}, 'p&b': {'saturacao': -1.0}, 'vibrante': {'saturacao': 0.4, 'contraste': 0.15},
    'escuro': {'brilho': -0.25, 'vinheta': 0.4}, 'claro': {'brilho': 0.15}, 'terror': {'saturacao': -0.4, 'brilho': -0.2, 'vinheta': 0.7, 'temperatura': -0.2},
    'sonho': {'brilho': 0.1, 'contraste': -0.2, 'saturacao': -0.1}, 'cinema': {'contraste': 0.2, 'vinheta': 0.35},
}
PT_CAMERA = {'aproxim': 'zoom_in', 'zoom lento': 'zoom_in', 'zoom': 'zoom_in', 'afast': 'zoom_out', 'panor': 'pan', 'lado': 'pan',
             'inclin': 'tilt', 'sobe': 'tilt', 'gir': 'orbita', 'em volta': 'orbita', 'acompanh': 'travelling', 'na mão': 'na_mao',
             'tremid': 'na_mao', 'de cima': 'aerea', 'drone': 'aerea', 'parad': 'fixa', 'fixa': 'fixa'}
PT_TRANS = {'dissolv': 'dissolver', 'suave': 'dissolver', 'preto': 'fade_preto', 'clarão': 'flash', 'flash': 'flash', 'cortina': 'cortina',
            'lâmina': 'cortina', 'ventilador': 'cortina', 'chicote': 'giro', 'giro': 'giro', 'desliz': 'deslizar', 'transforma': 'match_cut',
            'corte seco': 'corte', 'cortes rápidos': 'corte'}
PT_SOM = {'clique': 'clique', 'whoosh': 'whoosh', 'vento': 'ambiente', 'ambiente': 'ambiente', 'batida': 'batida', 'bumbo': 'batida',
          'zumbido': 'zumbido', 'sino': 'sino', 'transição com som': 'whoosh', 'música': 'batida'}


def _achar(texto, dic):
    t = texto.lower()
    return [v for k, v in dic.items() if k in t]


def textos_entre_aspas(pedido):
    return [x.strip() for x in re.findall(r'["“”\']([^"“”\']{2,80})["“”\']', pedido)][:20]


def planejar(pedido, fotos=(), grafo_pesos=None, criativo=None, formato=None):
    fotos = [f for f in (fotos or []) if isinstance(f, str)]
    comp = composicao.ler(pedido or '')
    f = comp['formato']
    assumido, perguntas = [], []
    prop = (formato or {}).get('proporcao') or f.get('proporcao')
    if not prop:
        prop = '9:16'
        assumido.append('formato vertical 9:16 (não foi dito)')
    tam = receita.proporcao_para_tamanho(prop, 720)
    trechos = comp['trechos'][:120]          # estresse 16/11: 600 marcas de tempo viravam 600 cenas; o motor aceita até 120
    if trechos and sum(max(0.4, t['t1'] - t['t0']) for t in trechos) > 180:
        acc, cort = 0.0, []
        for t in trechos:
            acc += max(0.4, t['t1'] - t['t0'])
            if acc > 180:
                break
            cort.append(t)
        trechos = cort or trechos[:1]
        assumido.append('o pedido passava de 180 s: cortei no limite do VID&A')
    dur_total = min(180, f.get('duracao_s') or 0) or None
    if trechos:
        n = len(trechos)
        duracoes = [max(0.4, t['t1'] - t['t0']) for t in trechos]
    else:
        n = len(fotos) or max(1, min(12, round((dur_total or 12) / 3)))
        if not dur_total:
            dur_total = round(3.0 * n, 1)
            assumido.append(f'{dur_total:g} s no total ({n} cenas de 3 s)')
        duracoes = [round(dur_total / n, 2)] * n
    # (21/11, doug: "criança correndo" saiu só pulsos de cor) sem foto: o IMAGINE faz o cenário e o ator do pedido, e a ação mexe o ator
    do_imagine, acao = None, None
    if not fotos and (pedido or '').strip():
        try:
            from . import acao as AC, imagine_ponte as IP
        except ImportError:
            import acao as AC
            import imagine_ponte as IP
        acao = AC.ler(pedido)
        dados = os.environ.get('VIDA_DADOS', r'E:\PROJETOS NERAEL\10 - VID&A (videos)')
        pasta = os.path.join(dados, 'projetos', 'do_zero_' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        do_imagine = IP.preparar(pedido, pasta, tam.get('largura', 720), tam.get('altura', 1280))
        if do_imagine.get('erro'):
            assumido.append('o IMAGINE não respondeu (' + do_imagine['erro'][:120] + '): fiz com fundos de cor')
            do_imagine = None
        else:
            if do_imagine.get('ator'):
                assumido.append(f"o ator \"{do_imagine['ator']['conceito']}\" e o cenário vieram do banco do IMAGINE")
            for f_ in do_imagine.get('falta') or []:
                perguntas.append(f'Não tenho "{f_}" no banco do IMAGINE: ensine uma foto dele lá (Banco) e peça de novo.')
            if not do_imagine.get('conceitos'):
                perguntas.append('Não reconheci quem aparece no vídeo (pessoa, bicho, objeto). Fiz só o cenário.')
            if acao:
                assumido.append(f'ação "{acao}": o recorte se desloca no ritmo da ação (as pernas não se mexem; para isso use o manequim)')
    if not fotos and not do_imagine:
        perguntas.append('Quais fotos entram? Sem foto, faço com fundos de cor e texto.')
    elif len(fotos) < n:
        assumido.append(f'{n} cenas e {len(fotos)} fotos: as fotos se repetem em ordem')
    cam_pt = _achar(pedido or '', PT_CAMERA)
    if do_imagine and acao in ('correndo', 'andando', 'voando', 'nadando') and not cam_pt:
        cam_pt = ['fixa']          # a figura é que atravessa a tela; câmera parada deixa o movimento legível
    tr_pt = _achar(pedido or '', PT_TRANS)
    som = list(dict.fromkeys(_achar(pedido or '', PT_SOM) + [s for s in ('sfx',) if s in comp['som']]))
    som = [s for s in som if s != 'sfx']
    if do_imagine and acao and AC.cadencia(acao) and 'passos' not in som:
        som.append('passos')
    if do_imagine and 'ambiente' not in som:
        som.append('ambiente')
    if 'sfx' in comp['som'] and 'whoosh' not in som:
        som.append('whoosh')
    cor = {}
    for k, v in CORES.items():
        if k in (pedido or '').lower():
            cor.update(v)
    paralaxe = any(w in (pedido or '').lower() for w in ('profundidade', 'paralaxe', '3d', 'camadas', 'parallax'))
    legendas = textos_entre_aspas(pedido or '')
    # sequência criativa (WFC) como base quando o pedido não diz a câmera de cada cena
    seq = None
    if criativo is not None and not trechos:
        cands = criativo.sequencias(n, quantas=4)
        if cands:
            seq = cands[0]['pecas']
            assumido.append('ordem das câmeras e transições sugerida pela criatividade (aprendida das receitas medidas)')
    pesos = grafo_pesos or {}

    def melhor(pref, tipo, padrao):
        cands = [k.split('_', 1)[1] for k in pesos if k.startswith(tipo + '_')]
        cands = [c for c in cands if c in pref] or cands
        if not cands:
            return padrao
        return max(cands, key=lambda c: pesos.get(f'{tipo}_{c}', {}).get('nota', 0.5) + 0.001 * pesos.get(f'{tipo}_{c}', {}).get('usos', 0))

    cenas = []
    for i in range(n):
        t = trechos[i] if trechos else None
        if t and t['camera'] and t['camera'][0] in ('zoom_in', 'zoom_out', 'pan', 'tilt', 'orbita', 'travelling', 'na_mao', 'aerea', 'fixa'):
            cam = t['camera'][0]
        elif cam_pt:
            cam = cam_pt[i % len(cam_pt)]
        elif seq:
            cam = seq[i]['camera']
        else:
            cam = ['zoom_in', 'pan', 'zoom_out', 'travelling'][i % 4]
        if t and t['transicao']:
            tr = {'continua': 'corte'}.get(t['transicao'][0], t['transicao'][0])
        elif tr_pt:
            tr = tr_pt[i % len(tr_pt)]
        elif seq:
            tr = seq[i]['transicao']
        else:
            tr = 'dissolver'
        if tr not in ('corte', 'dissolver', 'fade_preto', 'flash', 'cortina', 'giro', 'deslizar', 'match_cut'):
            tr = 'dissolver'
        ator = None
        if do_imagine and do_imagine.get('ator'):
            ator = {'arquivo': do_imagine['ator']['arquivo'], 'acao': acao, 'altura': 0.42, 'da_esquerda': i % 2 == 0,
                    'conceito': do_imagine['ator']['conceito']}
        cenas.append({'imagem': fotos[i % len(fotos)] if fotos else (do_imagine['cenario'] if do_imagine else None), 'ator': ator,
                      'duracao': duracoes[i], 'camera': cam,
                      'transicao': tr if i else 'corte', 'trans_dur': 0.6 if tr == 'cortina' else 0.45, 'intensidade': 0.5,
                      'texto': legendas[i] if i < len(legendas) else '', 'cor': dict(cor), 'paralaxe': paralaxe,
                      'fundo': ['#3b0716', '#1e1b4b', '#052e2b', '#3f2a06'][i % 4]})
    if not cam_pt and not trechos and not seq:
        assumido.append('câmeras alternadas (aproximar, panorâmica, afastar, acompanhar)')
    plano = {'formato': {**tam, 'fps': f.get('fps', 24)}, 'cenas': cenas, 'som': {'sfx': som[:6]}, 'qualidade': 'previa'}
    return {'plano': plano, 'composicao': comp, 'assumido': assumido, 'perguntas': perguntas,
            'resumo': f"{n} cenas, {sum(duracoes):.1f} s, {prop}; câmeras: {', '.join(c['camera'] for c in cenas)}; transições: {', '.join(c['transicao'] for c in cenas[1:]) or '—'}"}
