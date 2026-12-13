# -*- coding: utf-8 -*-
"""Figura QUADRO A QUADRO (Claude, 20/11/2026; infraestrutura), pedido do doug de 20/11: "cópia fiel (tamanho e movimento da
figura iguais ao original), medida quadro a quadro".

trilha(video): em TODOS os quadros (não 24 amostras), acha a figura que se mexe (fundo pela mediana do tempo, diferença,
limpeza e a maior mancha) e guarda a caixa, o centro, a altura e a máscara pequena.
comparar(alvo, saida): casa os quadros pelo tempo e mede, quadro a quadro:
  - silhueta igual (IoU das máscaras);
  - centro da figura no mesmo lugar (distância em % da tela);
  - altura da figura igual (cópia ÷ original);
e devolve as médias, a % de quadros "iguais" em cada medida e a série inteira (para o gráfico do relatório).
Sem modelo: mediana, diferença, morfologia e componentes conectados (mesma ideia do manequim e do ler_video da banca).
"""
import math

import cv2
import numpy as np

LADO = 192
MASC = 96
_CACHE = {}


def _ler(caminho, lado=LADO, max_q=1800):
    cap = cv2.VideoCapture(caminho)
    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    qs = []
    while len(qs) < max_q:
        ok, q = cap.read()
        if not ok:
            break
        h, w = q.shape[:2]
        e = lado / max(h, w)
        qs.append(cv2.resize(q, (max(8, int(w * e)), max(8, int(h * e))), interpolation=cv2.INTER_AREA))
    cap.release()
    return qs, fps


def trilha(caminho, limiar=30):
    import os
    k_ = (caminho, limiar, os.path.getmtime(caminho))
    if k_ in _CACHE:
        return _CACHE[k_]
    qs, fps = _ler(caminho)
    if len(qs) < 3:
        raise ValueError(f'vídeo curto demais: {caminho}')
    fundo = np.median(np.stack(qs[::max(1, len(qs) // 40)]), axis=0).astype(np.int16)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    out = []
    H, W = qs[0].shape[:2]
    for q in qs:
        d = np.abs(q.astype(np.int16) - fundo).max(axis=2).astype(np.uint8)
        _, m = cv2.threshold(cv2.GaussianBlur(d, (5, 5), 0), limiar, 255, cv2.THRESH_BINARY)
        m = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_OPEN, k), cv2.MORPH_CLOSE, k, iterations=2)
        n, rot, st, _ = cv2.connectedComponentsWithStats(m)
        if n > 1 and st[1:, cv2.CC_STAT_AREA].max() > 0.002 * H * W:
            i = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
            x, y, bw, bh, a = st[i]
            m = np.where(rot == i, 255, 0).astype(np.uint8)
            out.append({'caixa': (x / W, y / H, (x + bw) / W, (y + bh) / H), 'cx': (x + bw / 2) / W, 'cy': (y + bh / 2) / H,
                        'altura': bh / H, 'area': a / (H * W), 'masc': cv2.resize(m, (MASC, MASC), interpolation=cv2.INTER_NEAREST) > 127})
        else:
            out.append(None)
    r = {'fps': fps, 'n': len(qs), 'quadros': out, 'tam': (W, H)}
    if len(_CACHE) >= 4:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[k_] = r
    return r


def comparar(alvo, saida):
    ta, ts = trilha(alvo), trilha(saida)
    n = min(ta['n'], ts['n'])
    serie = []
    for i in range(n):
        # casa pelo tempo (os dois podem ter fps diferente)
        t = i / ta['fps']
        j = min(ts['n'] - 1, int(round(t * ts['fps'])))
        a, s = ta['quadros'][i], ts['quadros'][j]
        if a is None and s is None:
            continue
        if a is None or s is None:
            serie.append({'q': i, 'iou': 0.0, 'centro': 1.0, 'altura': 0.0, 'falta': 'alvo' if a is None else 'copia'})
            continue
        u = np.logical_or(a['masc'], s['masc']).sum()
        iou = float(np.logical_and(a['masc'], s['masc']).sum() / max(1, u))
        serie.append({'q': i, 'iou': round(iou, 3), 'centro': round(math.hypot(a['cx'] - s['cx'], a['cy'] - s['cy']), 4),
                      'altura': round(s['altura'] / max(1e-4, a['altura']), 3)})
    if not serie:
        return {'quadros': 0, 'nota': 0.0, 'serie': [], 'resumo': 'nenhum quadro com figura'}
    iou = float(np.mean([x['iou'] for x in serie]))
    cen = float(np.mean([min(1.0, x['centro']) for x in serie]))
    alt = [x['altura'] for x in serie if x['altura'] > 0]
    alt_err = float(np.mean([abs(math.log(max(1e-3, x))) for x in alt])) if alt else 3.0
    ok_iou = float(np.mean([x['iou'] >= 0.7 for x in serie]))
    ok_cen = float(np.mean([x['centro'] <= 0.05 for x in serie]))
    ok_alt = float(np.mean([0.9 <= x['altura'] <= 1.1 for x in serie]))
    nota = 0.5 * min(1.0, iou / 0.8) + 0.25 * max(0.0, 1 - cen / 0.15) + 0.25 * max(0.0, 1 - alt_err / 0.4)
    return {'quadros': len(serie), 'iou_medio': round(iou, 3), 'erro_centro_medio': round(cen, 4), 'erro_altura_medio': round(math.exp(alt_err) - 1, 3),
            'quadros_silhueta_igual': round(ok_iou, 3), 'quadros_centro_igual': round(ok_cen, 3), 'quadros_altura_igual': round(ok_alt, 3),
            'nota': round(nota, 4), 'serie': serie,
            'resumo': (f'{len(serie)} quadros: silhueta {100 * iou:.0f}% igual (IoU), centro a {100 * cen:.1f}% da tela, '
                       f'altura {100 * (math.exp(alt_err) - 1):.0f}% diferente; quadros iguais: silhueta {100 * ok_iou:.0f}%, '
                       f'centro {100 * ok_cen:.0f}%, altura {100 * ok_alt:.0f}%')}


def critico(s, a, ctx):
    """crítico para a banca do VID&A: s e a são os dicionários do ler_video (têm 'caminho')."""
    r = comparar(a['caminho'], s['caminho'])
    return r['nota'], 'figura quadro a quadro: ' + r['resumo']
