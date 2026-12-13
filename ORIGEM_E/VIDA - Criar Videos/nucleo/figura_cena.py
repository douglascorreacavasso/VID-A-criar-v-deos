# -*- coding: utf-8 -*-
"""FIGURA POR CENA medida no vídeo alvo (Claude, 25/11/2026, infraestrutura; sem modelo).

Problema (validação 19/11 e teste --fiel de 20/11): a réplica encolhia a pessoa e ela sumia atrás da pá; o manequim
tirado pela mediana do fundo pegava a PÁ girando, não a pessoa.
Ideia: quando o pedido tem a foto do CENÁRIO (o quarto vazio), a pessoa é o que existe no quadro do alvo e não existe
no cenário. Então: alinha o cenário em cada quadro (pontos ORB + homografia; o quarto não muda), tira a diferença, e
junta vários quadros da mesma cena pela MEDIANA: a pá gira e some da mediana, a pessoa fica parada e fica.
Resultado por cena: caixa da pessoa (0..1 no quadro do alvo), máscara e quanto o alinhamento confiou.
"""
import json
import os

import cv2
import numpy as np

LADO = 384


def _ler_quadros(caminho, tempos):
    cap = cv2.VideoCapture(caminho)
    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    out = []
    for t in tempos:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * fps)))
        ok, q = cap.read()
        if ok:
            out.append(q)
    cap.release()
    return out


def _peq(img):
    h, w = img.shape[:2]
    e = LADO / max(h, w)
    return cv2.resize(img, (max(8, int(w * e)), max(8, int(h * e))), interpolation=cv2.INTER_AREA)


def alinhar(cenario, quadro, orb=None):
    """homografia cenário -> quadro. Devolve (cenário alinhado, máscara válida, confiança 0..1)."""
    orb = orb or cv2.ORB_create(3000)
    g1 = cv2.cvtColor(cenario, cv2.COLOR_BGR2GRAY)
    g2 = cv2.cvtColor(quadro, cv2.COLOR_BGR2GRAY)
    k1, d1 = orb.detectAndCompute(g1, None)
    k2, d2 = orb.detectAndCompute(g2, None)
    if d1 is None or d2 is None or len(k1) < 12 or len(k2) < 12:
        return None, None, 0.0
    bf = cv2.BFMatcher(cv2.NORM_HAMMING)
    pares = [m for m, n in (p for p in bf.knnMatch(d1, d2, k=2) if len(p) == 2) if m.distance < 0.78 * n.distance]
    if len(pares) < 12:
        return None, None, 0.0
    a = np.float32([k1[m.queryIdx].pt for m in pares])
    b = np.float32([k2[m.trainIdx].pt for m in pares])
    H, inl = cv2.findHomography(a, b, cv2.RANSAC, 4.0)
    if H is None:
        return None, None, 0.0
    conf = float(inl.sum()) / max(1, len(pares))
    h, w = quadro.shape[:2]
    al = cv2.warpPerspective(cenario, H, (w, h), flags=cv2.INTER_LINEAR)
    val = cv2.warpPerspective(np.full(cenario.shape[:2], 255, np.uint8), H, (w, h), flags=cv2.INTER_NEAREST)
    return al, cv2.erode(val, np.ones((5, 5), np.uint8)) > 0, conf * min(1.0, inl.sum() / 60)


def _diferenca(al, quadro, val):
    a = cv2.cvtColor(cv2.GaussianBlur(al, (5, 5), 0), cv2.COLOR_BGR2LAB).astype(np.float32)
    b = cv2.cvtColor(cv2.GaussianBlur(quadro, (5, 5), 0), cv2.COLOR_BGR2LAB).astype(np.float32)
    # a luz do vídeo não é a da foto: iguala média e desvio de cada canal dentro da área válida
    for c in range(3):
        ma, sa = a[..., c][val].mean(), a[..., c][val].std() + 1e-3
        mb, sb = b[..., c][val].mean(), b[..., c][val].std() + 1e-3
        a[..., c] = (a[..., c] - ma) / sa * sb + mb
    d = np.abs(a - b)
    d = d[..., 0] * 0.6 + d[..., 1] + d[..., 2]
    d[~val] = 0
    return d


def medir(alvo, cenario_img, limites, por_cena=9):
    """limites = [0, t1, t2, ..., fim]. Devolve lista de cenas {t0, t1, caixa [x0,y0,x1,y1] 0..1, area, confianca, mascara}."""
    cen = _peq(cenario_img if not isinstance(cenario_img, str) else cv2.imdecode(np.fromfile(cenario_img, np.uint8), cv2.IMREAD_COLOR))
    orb = cv2.ORB_create(3000)
    cenas = []
    for t0, t1 in zip(limites, limites[1:]):
        dur = t1 - t0
        if dur < 0.3:
            continue
        tempos = [t0 + dur * (0.15 + 0.7 * i / max(1, por_cena - 1)) for i in range(por_cena)]
        difs, confs, ultimo = [], [], None
        for q in _ler_quadros(alvo, tempos):
            q = _peq(q)
            al, val, conf = alinhar(cen, q, orb)
            if al is None or conf < 0.15:
                continue
            difs.append(_diferenca(al, q, val))
            confs.append(conf)
            ultimo = q
        if len(difs) < 3:
            cenas.append({'t0': round(t0, 2), 't1': round(t1, 2), 'caixa': None, 'confianca': 0.0})
            continue
        med = np.median(np.stack(difs), axis=0)                 # a pá gira e some; a pessoa fica
        lim = max(18.0, float(np.percentile(med, 75)) * 1.8)
        m = (med > lim).astype(np.uint8) * 255
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
        n, lab, st, cent = cv2.connectedComponentsWithStats(m)
        h, w = m.shape
        melhor, nota = 0, -1
        for i in range(1, n):
            area = st[i, cv2.CC_STAT_AREA]
            if area < h * w * 0.01:
                continue
            dc = np.hypot(cent[i][0] / w - 0.5, cent[i][1] / h - 0.5)
            s = area * (1.2 - dc)
            if s > nota:
                melhor, nota = i, s
        if not melhor:
            cenas.append({'t0': round(t0, 2), 't1': round(t1, 2), 'caixa': None, 'confianca': round(float(np.mean(confs)), 3)})
            continue
        mm = (lab == melhor).astype(np.uint8) * 255
        cont, _ = cv2.findContours(mm, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        mm = cv2.drawContours(np.zeros_like(mm), cont, -1, 255, -1)       # sem buracos
        x, y, bw, bh = cv2.boundingRect(mm)
        cenas.append({'t0': round(t0, 2), 't1': round(t1, 2), 'caixa': [round(x / w, 4), round(y / h, 4), round((x + bw) / w, 4), round((y + bh) / h, 4)],
                      'area': round(float((mm > 0).mean()), 4), 'confianca': round(float(np.mean(confs)), 3), 'quadros': len(difs),
                      'mascara': mm, 'quadro': ultimo})
    return cenas


def medir_por_contraste(alvo, limites, por_cena=9):
    """quando o quarto do vídeo NÃO é a foto do cenário (o PixVerse redesenha o quarto: teste 25/11 no vídeo do ventilador,
    alinhamento 6 a 9 %), usa o próprio vídeo: câmera parada e várias cenas com roupas diferentes no mesmo quarto.
    O que é igual entre as cenas é o quarto; o que só esta cena tem é a pessoa. A mediana dentro da cena tira a pá.
    Sementes desse contraste vão para o GrabCut (sem modelo), que acha o contorno pela cor."""
    medianas, usados = [], []
    for t0, t1 in zip(limites, limites[1:]):
        dur = t1 - t0
        if dur < 0.3:
            continue
        qs = [_peq(q) for q in _ler_quadros(alvo, [t0 + dur * (0.15 + 0.7 * i / max(1, por_cena - 1)) for i in range(por_cena)])]
        if len(qs) >= 3:
            medianas.append(np.median(np.stack(qs), axis=0).astype(np.uint8))
            usados.append((t0, t1))
    if len(medianas) < 3:
        return []
    lab = [cv2.cvtColor(cv2.GaussianBlur(m, (5, 5), 0), cv2.COLOR_BGR2LAB).astype(np.float32) for m in medianas]
    cenas = []
    for i, (t0, t1) in enumerate(usados):
        difs = [np.abs(lab[i] - lab[j]).sum(axis=2) for j in range(len(lab)) if j != i]
        iguais = sum((d < 14).astype(np.int32) for d in difs)
        diferente_de_todas = np.all(np.stack([d > 30 for d in difs]), axis=0)
        # chão de verdade = igual em TODAS as cenas; onde só algumas concordam (roupa preta sobre roupa preta) o GrabCut decide pela cor
        gc = np.full(iguais.shape, cv2.GC_PR_BGD, np.uint8)
        gc[iguais < len(difs) / 2] = cv2.GC_PR_FGD
        gc[iguais == len(difs)] = cv2.GC_BGD
        gc[cv2.erode(diferente_de_todas.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0] = cv2.GC_FGD
        h, w = gc.shape
        if (gc == cv2.GC_FGD).sum() < h * w * 0.003:
            cenas.append({'t0': round(t0, 2), 't1': round(t1, 2), 'caixa': None, 'confianca': 0.0})
            continue
        try:
            bg, fg = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
            cv2.grabCut(medianas[i], gc, None, bg, fg, 5, cv2.GC_INIT_WITH_MASK)
        except cv2.error:
            pass
        m = np.where((gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, rot, st, cent = cv2.connectedComponentsWithStats(m)
        melhor, nota = 0, -1
        for k in range(1, n):
            area = st[k, cv2.CC_STAT_AREA]
            if area < h * w * 0.01:
                continue
            s = area * (1.2 - np.hypot(cent[k][0] / w - 0.5, cent[k][1] / h - 0.5))
            if s > nota:
                melhor, nota = k, s
        if not melhor:
            cenas.append({'t0': round(t0, 2), 't1': round(t1, 2), 'caixa': None, 'confianca': 0.0})
            continue
        mm = (rot == melhor).astype(np.uint8) * 255
        cont, _ = cv2.findContours(mm, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        mm = cv2.drawContours(np.zeros_like(mm), cont, -1, 255, -1)
        x, y, bw, bh = cv2.boundingRect(mm)
        semente = float((diferente_de_todas & (mm > 0)).sum()) / max(1, (mm > 0).sum())
        cenas.append({'t0': round(t0, 2), 't1': round(t1, 2), 'caixa': [round(x / w, 4), round(y / h, 4), round((x + bw) / w, 4), round((y + bh) / h, 4)],
                      'area': round(float((mm > 0).mean()), 4), 'confianca': round(semente, 3), 'metodo': 'contraste entre cenas',
                      'mascara': mm, 'quadro': medianas[i]})
    return cenas


def estudar(pasta_video, cenario, limites):
    """mede e grava estudo/figuras_por_cena.json (+ PNG das máscaras para conferir de olho)."""
    alvo = os.path.join(pasta_video, 'resultado.mp4')
    cenas = medir(alvo, cenario, limites) if cenario else []
    if not any(c.get('caixa') for c in cenas):
        cenas = medir_por_contraste(alvo, limites)
    est = os.path.join(pasta_video, 'estudo')
    os.makedirs(est, exist_ok=True)
    folha = []
    for i, c in enumerate(cenas):
        if c.get('mascara') is not None:
            q = c['quadro'].copy()
            cont, _ = cv2.findContours(c['mascara'], cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(q, cont, -1, (0, 255, 255), 2)
            folha.append(q)
    if folha:
        hmin = min(f.shape[0] for f in folha)
        cv2.imencode('.jpg', np.hstack([cv2.resize(f, (int(f.shape[1] * hmin / f.shape[0]), hmin)) for f in folha]))[1].tofile(
            os.path.join(est, 'figuras_por_cena.jpg'))
    limpo = [{k: v for k, v in c.items() if k not in ('mascara', 'quadro')} for c in cenas]
    with open(os.path.join(est, 'figuras_por_cena.json'), 'w', encoding='utf-8') as f:
        json.dump({'feito_por': 'nucleo/figura_cena.py (Claude, 25/11, sem modelo)', 'cenas': limpo}, f, ensure_ascii=False, indent=1)
    return limpo
