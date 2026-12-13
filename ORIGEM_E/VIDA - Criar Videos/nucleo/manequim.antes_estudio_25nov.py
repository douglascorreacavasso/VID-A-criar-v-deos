# -*- coding: utf-8 -*-
"""Manequim do VID&A (Claude, 17/11/2026, infraestrutura) — a técnica que o doug descreveu:
"faço um manequim e uso o manequim com a superfície dele (a imagem)".

1) extrair(video): tira do vídeo de movimento a SILHUETA de quem se mexe em cada quadro (fundo pela mediana do tempo,
   ou tela verde quando existe) e o MAPA DE CALOR do movimento (onde mais mexeu). Isso é o manequim.
2) vestir(figura, manequim): estica a superfície da foto (a pessoa recortada) para dentro da silhueta, linha por linha
   (cada faixa horizontal da figura vai para a faixa correspondente da silhueta). O manequim mexe; a foto vai junto.
Sem modelo: mediana, diferença de quadros, GrabCut, contornos e remapeamento. Qualidade honesta: serve para corpo
inteiro e movimentos amplos; não inventa rosto nem mão nova.
"""
import cv2
import numpy as np

LADO = 256


def _ler_quadros(caminho, max_q=900, lado=LADO):
    cap = cv2.VideoCapture(caminho)
    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    qs = []
    while len(qs) < max_q:
        ok, q = cap.read()
        if not ok:
            break
        h, w = q.shape[:2]
        e = lado / max(h, w)
        qs.append(cv2.resize(q, (max(8, int(w * e)) // 2 * 2, max(8, int(h * e)) // 2 * 2), interpolation=cv2.INTER_AREA))
    cap.release()
    return qs, fps


def _verde(q):
    hsv = cv2.cvtColor(q, cv2.COLOR_BGR2HSV)
    return cv2.inRange(hsv, (35, 60, 40), (85, 255, 255))


def extrair(caminho, max_q=900, limiar=28, nucleo=5, suav=1):
    """devolve {'mascaras': lista uint8 (0/255), 'fps', 'tamanho', 'calor' (imagem 0-255), 'caixas', 'areas', 'tela_verde'}"""
    qs, fps = _ler_quadros(caminho, max_q)
    if len(qs) < 3:
        raise ValueError('vídeo de movimento curto demais')
    h, w = qs[0].shape[:2]
    verde = np.mean([(_verde(q) > 0).mean() for q in qs[::max(1, len(qs) // 10)]])
    mascaras = []
    if verde > 0.08:            # tela verde: o manequim é o que NÃO é verde (como no "green figure" do corpus)
        tela_verde = True
        for q in qs:
            m = 255 - _verde(q)
            mascaras.append(m)
    else:
        tela_verde = False
        amostra = np.stack(qs[::max(1, len(qs) // 40)])
        fundo = np.median(amostra, axis=0).astype(np.int16)
        for q in qs:
            d = np.abs(q.astype(np.int16) - fundo).max(axis=2).astype(np.uint8)
            _, m = cv2.threshold(cv2.GaussianBlur(d, (5, 5), 0), int(limiar), 255, cv2.THRESH_BINARY)
            mascaras.append(m)
    limpas, caixas, areas = [], [], []
    nucleo = max(1, int(nucleo)) | 1
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (nucleo, nucleo))
    for m in mascaras:
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, k)
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, k, iterations=2)
        n, rot, st, _ = cv2.connectedComponentsWithStats(m)
        if n > 1:
            maior = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
            m = np.where(rot == maior, 255, 0).astype(np.uint8)
            x, y, bw, bh, a = st[maior]
            caixas.append((int(x), int(y), int(bw), int(bh)))
            areas.append(int(a))
        else:
            caixas.append(None)
            areas.append(0)
        limpas.append(m)
    # suaviza a silhueta no tempo (tira o tremido do manequim)
    janela = int(suav)
    suaves = []
    for i in range(len(limpas)):
        jan = limpas[max(0, i - janela):i + janela + 1]
        suaves.append(((np.mean(jan, axis=0) > 127) * 255).astype(np.uint8))
    calor = np.zeros((h, w), np.float32)
    for a, b in zip(qs, qs[1:]):
        calor += np.abs(a.astype(np.int16) - b.astype(np.int16)).mean(axis=2)
    calor = cv2.normalize(calor, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    return {'mascaras': suaves, 'fps': fps, 'tamanho': (w, h), 'calor': calor, 'caixas': caixas, 'areas': areas,
            'tela_verde': tela_verde, 'quadros': len(qs)}


def calor_colorido(calor):
    return cv2.applyColorMap(calor, cv2.COLORMAP_INFERNO)


def recortar_figura(figura_bgr):
    """figura BGRA bem justa (GrabCut sem modelo, igual ao motor)."""
    from .motor import separar_camadas
    fr, _ = separar_camadas(figura_bgr)
    if fr is None:
        fr = np.dstack([figura_bgr, np.full(figura_bgr.shape[:2], 255, np.uint8)])
    ys, xs = np.where(fr[..., 3] > 40)
    if len(ys):
        fr = fr[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return fr


def vestir_rigido(figura_rgba, mascara, tamanho_saida):
    """(agentes críticos 17/11) sem esticar: a figura inteira, em escala única pela altura da silhueta, no centro dela."""
    W, H = tamanho_saida
    m = cv2.resize(mascara, (W, H), interpolation=cv2.INTER_LINEAR) > 127
    out = np.zeros((H, W, 4), np.uint8)
    ys, xs = np.where(m)
    if len(ys) < 20:
        return out
    alt = ys.max() - ys.min() + 1
    fh, fw = figura_rgba.shape[:2]
    e = alt / fh
    nw, nh = max(2, int(fw * e)), max(2, int(fh * e))
    fig = cv2.resize(figura_rgba, (nw, nh), interpolation=cv2.INTER_AREA)
    cx, y0 = int(xs.mean()), int(ys.min())
    x0 = cx - nw // 2
    a0, b0 = max(0, x0), max(0, y0)
    a1, b1 = min(W, x0 + nw), min(H, y0 + nh)
    if a1 > a0 and b1 > b0:
        out[b0:b1, a0:a1] = fig[b0 - y0:b1 - y0, a0 - x0:a1 - x0]
    return out


def vestir(figura_rgba, mascara, tamanho_saida, modo='linhas'):
    """estica a figura para dentro da silhueta, faixa por faixa (modo 'linhas'), ou sem esticar (modo 'rigido')."""
    if modo == 'rigido':
        return vestir_rigido(figura_rgba, mascara, tamanho_saida)
    W, H = tamanho_saida
    m = cv2.resize(mascara, (W, H), interpolation=cv2.INTER_NEAREST)
    ys = np.where(m.max(axis=1) > 0)[0]
    out = np.zeros((H, W, 4), np.uint8)
    if len(ys) < 4:
        return out
    y0, y1 = int(ys.min()), int(ys.max())
    fh, fw = figura_rgba.shape[:2]
    fa = figura_rgba[..., 3] > 40
    mapx = np.full((H, W), -1, np.float32)
    mapy = np.full((H, W), -1, np.float32)
    for y in range(y0, y1 + 1):
        xs = np.where(m[y] > 0)[0]
        if len(xs) < 2:
            continue
        fy = int((y - y0) / max(1, y1 - y0) * (fh - 1))
        fxs = np.where(fa[fy])[0]
        if len(fxs) < 2:
            fxs = np.array([0, fw - 1])
        a, b = xs.min(), xs.max()
        fa0, fb0 = fxs.min(), fxs.max()
        t = (np.arange(a, b + 1) - a) / max(1, b - a)
        mapx[y, a:b + 1] = fa0 + t * (fb0 - fa0)
        mapy[y, a:b + 1] = fy
    out = cv2.remap(figura_rgba, mapx, mapy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    alfa = (m > 0).astype(np.float32) * (out[..., 3].astype(np.float32) / 255)
    out[..., 3] = (cv2.GaussianBlur(alfa, (0, 0), 1.0) * 255).astype(np.uint8)
    return out


def compor(fundo_bgr, vestida_rgba):
    a = vestida_rgba[..., 3:4].astype(np.float32) / 255
    return (vestida_rgba[..., :3].astype(np.float32) * a + fundo_bgr.astype(np.float32) * (1 - a)).astype(np.uint8)
