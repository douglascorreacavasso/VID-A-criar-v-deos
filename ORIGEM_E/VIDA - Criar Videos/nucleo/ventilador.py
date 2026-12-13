# -*- coding: utf-8 -*-
"""Ventilador de teto que gira e cuja pá ESCONDE a troca de roupa (Claude, 17/11/2026, infraestrutura;
item 6 da síntese dos 12 agentes críticos). Só geometria e cor, sem modelo.

preparar(cenario_bgr) acha no quarto o cubo (círculo) e as pás de madeira, tira as pás do quarto (inpaint) e recorta
UMA pá como sprite (com alfa). desenhar(q, t, M_saida) põe as N pás giradas por cima de tudo, com borrão de movimento.
angulo(t) fica parado até o clique e depois gira de modo que uma pá passe exatamente sobre a figura em cada troca.
"""
import math

import cv2
import numpy as np


def _madeira(hsv):
    return cv2.inRange(hsv, (0, 70, 25), (28, 255, 210))


def preparar(cenario, n_pas=4):
    H, W = cenario.shape[:2]
    e = 480 / max(H, W)
    p = cv2.resize(cenario, (int(W * e), int(H * e)), interpolation=cv2.INTER_AREA)
    h, w = p.shape[:2]
    g = cv2.medianBlur(cv2.cvtColor(p, cv2.COLOR_BGR2GRAY), 5)
    # cubo: o maior círculo perto do centro, na faixa de cima (visto de cima, o ventilador fica no meio do teto)
    # centro: o brilho dourado do eixo (latão) na faixa de cima perto do meio; o disco de madeira em volta tem ~1/4 da largura
    hsv0 = cv2.cvtColor(p, cv2.COLOR_BGR2HSV)
    ouro = cv2.inRange(hsv0, (12, 90, 120), (35, 255, 255))
    ouro[int(h * 0.2):] = 0
    ouro[:, :int(w * 0.25)] = 0
    ouro[:, int(w * 0.75):] = 0
    n, rot, st, cen = cv2.connectedComponentsWithStats(ouro)
    if n > 1:
        k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        cx, cy = float(cen[k][0]), float(cen[k][1])
    else:
        circ = cv2.HoughCircles(g[:int(h * 0.3)], cv2.HOUGH_GRADIENT, dp=1.2, minDist=8, param1=100, param2=20, minRadius=int(w * 0.1), maxRadius=int(w * 0.36))
        cx, cy = (float(circ[0][0][0]), float(circ[0][0][1])) if circ is not None else (w / 2, h * 0.03)
    r = w * 0.25
    hsv = cv2.cvtColor(p, cv2.COLOR_BGR2HSV)
    mad = _madeira(hsv)
    yy, xx = np.mgrid[0:h, 0:w]
    dist = np.hypot(xx - cx, yy - cy)
    R = min(w, h) * 0.62
    mad[(dist > R) | (dist < r * 0.9)] = 0
    ang = (np.degrees(np.arctan2(yy - cy, xx - cx)) + 360) % 360
    hist = np.bincount((ang[mad > 0] % (360 / n_pas)).astype(int), minlength=int(360 / n_pas) + 1)[:int(360 / n_pas)]
    hist = np.convolve(np.r_[hist, hist[:6]], np.ones(7) / 7, mode='same')[:int(360 / n_pas)]
    theta0 = float(np.argmax(hist)) if hist.sum() else 90.0
    # máscara das pás pela GEOMETRIA: cada pá é uma faixa reta que sai do cubo (a madeira entalhada nem sempre é marrom);
    # a meia largura vem da madeira medida em volta do eixo
    def faixa(a_graus, meia):
        ux, uy = math.cos(math.radians(a_graus)), math.sin(math.radians(a_graus))
        ao_longo = (xx - cx) * ux + (yy - cy) * uy
        perp = np.abs(-(xx - cx) * uy + (yy - cy) * ux)
        return (ao_longo > r * 0.55) & (ao_longo < R) & (perp < meia), ao_longo, perp

    _, al0, pp0 = faixa(theta0, w)
    perto0 = (al0 > r) & (al0 < R * 0.8) & (pp0 < w * 0.25) & (mad > 0)
    meia = float(np.percentile(pp0[perto0], 90)) * 1.08 if perto0.sum() > 50 else w * 0.15
    meia = min(max(meia, w * 0.08), w * 0.2)
    # (25/11) comprimento da pá MEDIDO: a faixa reta ia até 0,62 da imagem e pegava chão além da ponta da madeira;
    # na réplica isso virava um pedaço de chão passando por cima da roupa ("some atrás da pá")
    f0, al0, _ = faixa(theta0, meia)
    passos = np.linspace(r * 0.55, R, 24)
    fr = [float((mad[f0 & (al0 >= a0) & (al0 < a1)] > 0).mean()) if (f0 & (al0 >= a0) & (al0 < a1)).any() else 0.0
          for a0, a1 in zip(passos, passos[1:])]
    boas = [i for i, v in enumerate(fr) if v > 0.3]
    if boas:
        R = float(min(R, passos[boas[-1] + 1] * 1.04))
    pas = np.zeros_like(mad)
    # (25/11) dentro da faixa, só a PÁ: GrabCut com a madeira marrom como certeza e o chão de fora da roda como fundo;
    # a faixa reta sozinha pegava chão (a pá real nem sempre está centrada na faixa) e o chão passava por cima da roupa
    faixas = np.zeros_like(mad)
    for k in range(n_pas):
        f, _, _ = faixa((theta0 + k * 360 / n_pas) % 360, meia * 1.4)
        faixas |= f.astype(np.uint8) * 255
    gc = np.full(mad.shape, cv2.GC_BGD, np.uint8)
    gc[faixas > 0] = cv2.GC_PR_BGD
    gc[(faixas > 0) & (mad > 0)] = cv2.GC_PR_FGD
    gc[cv2.erode(((faixas > 0) & (mad > 0)).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0] = cv2.GC_FGD
    gc[dist < r * 0.9] = cv2.GC_FGD                    # o disco do cubo
    try:
        bgm, fgm = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
        cv2.grabCut(p, gc, None, bgm, fgm, 5, cv2.GC_INIT_WITH_MASK)
        sel = np.where((gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
        sel = cv2.morphologyEx(sel, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    except cv2.error:
        sel = None
    for k in range(n_pas):
        f, _, _ = faixa((theta0 + k * 360 / n_pas) % 360, meia * 1.4)
        m = (f.astype(np.uint8) * 255) & sel if sel is not None else None
        if m is None or m.sum() < f.sum() * 255 * 0.15:
            f, _, _ = faixa((theta0 + k * 360 / n_pas) % 360, meia)
            m = f.astype(np.uint8) * 255
        pas |= m
    # largura da pá: perfil angular em volta de theta0
    d0 = np.abs(((ang - theta0) + 180) % 360 - 180)
    meio = (dist > R * 0.35) & (dist < R * 0.7)
    larg_graus = max(8.0, min(30.0, float(np.percentile(d0[(pas > 0) & meio & (d0 < 30)], 95)) * 2 if ((pas > 0) & meio & (d0 < 30)).any() else 18.0))
    # fundo sem as pás (inpaint na resolução de trabalho, depois volta ao tamanho cheio só onde havia pá)
    m_big = cv2.resize(cv2.dilate(pas, np.ones((7, 7), np.uint8)), (W, H), interpolation=cv2.INTER_NEAREST)
    limpo_p = cv2.inpaint(p, cv2.dilate(pas, np.ones((7, 7), np.uint8)), 7, cv2.INPAINT_TELEA)
    limpo = cenario.copy()
    lb = cv2.resize(limpo_p, (W, H), interpolation=cv2.INTER_CUBIC)
    limpo[m_big > 0] = lb[m_big > 0]
    # sprite de UMA pá, apontando para baixo (ângulo 90°), em resolução cheia
    CX, CY, RR = cx / e, cy / e, R / e
    M = cv2.getRotationMatrix2D((CX, CY), theta0 - 90, 1.0)       # leva a pá do ângulo theta0 para 90° (para baixo)
    rot = cv2.warpAffine(cenario, M, (W, H), flags=cv2.INTER_LINEAR)
    mrot = cv2.warpAffine(cv2.resize(pas, (W, H), interpolation=cv2.INTER_NEAREST), M, (W, H), flags=cv2.INTER_NEAREST)
    meia = int(meia * 1.4 / e) + 6          # a faixa da pá ficou 1,4x mais larga (a pá real nem sempre é centrada)
    x0, x1 = int(max(0, CX - meia)), int(min(W, CX + meia))
    y0, y1 = int(max(0, CY)), int(min(H, CY + RR))
    spr = np.dstack([rot[y0:y1, x0:x1], cv2.GaussianBlur(mrot[y0:y1, x0:x1], (0, 0), 1.2)])
    return {'cubo': (CX, CY), 'raio_cubo': r / e, 'R': RR, 'theta0': theta0, 'n': n_pas, 'largura_graus': larg_graus,
            'sprite': spr, 'ancora': (CX - x0, CY - y0), 'limpo': limpo, 'tem_pas': bool(pas.sum() > 0)}


def agenda(v, trocas, t_clique, fim, angulo_figura=90.0):
    """nós (tempo, ângulo da 1ª pá): parada até o clique; em cada troca uma pá passa sobre a figura."""
    passo = 360.0 / v['n']
    nos = [(0.0, v['theta0']), (max(0.05, t_clique), v['theta0'])]
    ang = v['theta0']
    for t in sorted(x for x in trocas if x > t_clique + 0.2):
        alvo = angulo_figura + round((ang - angulo_figura) / passo + 0.5) * passo
        while alvo <= ang + passo * 0.25:
            alvo += passo
        nos.append((t, alvo))
        ang = alvo
    if len(nos) >= 3:
        (ta, aa), (tb, ab) = nos[-2], nos[-1]
        vel = (ab - aa) / max(0.1, tb - ta)
        nos.append((fim + 1, ab + vel * (fim + 1 - tb)))
    else:
        nos.append((fim + 1, v['theta0'] + 360 * (fim - t_clique) / 2.5))
    return nos


def angulo(nos, t):
    for (ta, aa), (tb, ab) in zip(nos, nos[1:]):
        if ta <= t <= tb:
            return aa + (ab - aa) * (t - ta) / max(1e-6, tb - ta)
    return nos[-1][1]


def desenhar(q, v, ang, M_saida, borrao_graus=0.0):
    """q: quadro de saída (BGR). M_saida: matriz 3x3 que leva coordenadas do quarto (cenário cheio) para a saída."""
    A, L = q.shape[:2]
    spr = v['sprite']
    ax, ay = v['ancora']
    out = q.astype(np.float32)
    passos = [0.0] if borrao_graus < 0.5 else list(np.linspace(-borrao_graus / 2, borrao_graus / 2, 5))
    acum_c = np.zeros_like(out)
    acum_a = np.zeros((A, L, 1), np.float32)
    for k in range(v['n']):
        for d in passos:
            phi = ang + d + k * 360.0 / v['n']
            Ms = np.vstack([cv2.getRotationMatrix2D((ax, ay), 90 - phi, 1.0), [0, 0, 1]])   # gira a pá (desenhada para baixo)
            T = np.array([[1, 0, v['cubo'][0] - ax], [0, 1, v['cubo'][1] - ay], [0, 0, 1]], np.float64)
            tot = (M_saida @ T @ Ms)[:2]
            w = cv2.warpAffine(spr, tot, (L, A), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
            a = w[..., 3:4].astype(np.float32) / 255 / len(passos)
            acum_c += w[..., :3].astype(np.float32) * a
            acum_a += a
    acum_a = np.clip(acum_a, 0, 1)
    out = acum_c + out * (1 - acum_a)
    return np.clip(out, 0, 255).astype(np.uint8)
