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


# ------------------------------------------------------------------ 25/11: recorte de foto de estúdio e sem pedestal
def _fundo_de_estudio(img):
    """fundo liso (estúdio branco/cinza): mediana da borda e quanto ela varia. None se a borda não é lisa."""
    h, w = img.shape[:2]
    b = max(2, min(h, w) // 40)
    borda = np.concatenate([img[:b].reshape(-1, 3), img[-b:].reshape(-1, 3), img[:, :b].reshape(-1, 3), img[:, -b:].reshape(-1, 3)]).astype(np.float32)
    lab = cv2.cvtColor(borda.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    med = np.median(lab, axis=0)
    dist = np.linalg.norm(lab - med, axis=1)
    if np.percentile(dist, 80) > 14:
        return None
    return med


def tirar_pedestal(fr):
    """corta a base (pedestal de manequim) e o que estiver abaixo dela. Sinal medido em 5 fotos (25/11): a caixa do
    pedestal deixa 2 ou 3 BORDAS HORIZONTAIS LONGAS (fundo, frente e trás do tampo) no 12 % de baixo da figura, cada
    uma atravessando quase toda a largura. Corta na borda mais alta desse grupo. Sem esse grupo, não mexe."""
    a = fr[..., 3] > 40
    h, w = a.shape
    if h < 60:
        return fr
    g = cv2.GaussianBlur(cv2.cvtColor(np.ascontiguousarray(fr[..., :3]), cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), 1.5)
    gy = np.abs(g[4:] - g[:-4])
    largs = {}
    for y in range(int(h * 0.8), h - 4):
        xs = np.nonzero(a[y])[0]
        if len(xs) > 3:
            largs[y] = (xs[0], xs[-1])
    if not largs:
        return fr
    lmax = max(d - e for e, d in largs.values())
    # 25/11: largura mínima 0,5 (o chapeleiro tem a cauda do vestido mais larga que o pedestal) e borda mais firme (0,5)
    bordas = [y for y, (e, d) in largs.items() if y >= h * 0.88 and (d - e) >= 0.5 * lmax and (gy[y, e:d + 1] > 12).mean() > 0.5]
    faixas = []
    for y in sorted(bordas):
        if faixas and y - faixas[-1][-1] <= 3:
            faixas[-1].append(y)
        else:
            faixas.append([y])
    if len(faixas) < 2:
        return fr
    topo = faixas[0][0]
    if h - topo < h * 0.03:
        return fr
    fr = fr[:topo]
    ys, xs = np.nonzero(fr[..., 3] > 40)
    if len(ys):
        fr = fr[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return fr


def recortar_estudio(img):
    """foto de estúdio (fundo liso): figura inteira com cabeça e chapéu (o GrabCut de retângulo cortava o topo),
    sem o pedestal. Fundo não liso: cai no recortar_figura de sempre."""
    med = _fundo_de_estudio(img)
    if med is None:
        return tirar_pedestal(recortar_figura(img))
    h, w = img.shape[:2]
    e = 640 / max(h, w)
    p = cv2.resize(img, (max(8, int(w * e)), max(8, int(h * e))), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(p, cv2.COLOR_BGR2LAB).astype(np.float32)
    dist = np.linalg.norm(lab - med, axis=2)
    ph, pw = dist.shape
    gc = np.full(dist.shape, cv2.GC_BGD, np.uint8)
    gc[int(ph * 0.01):int(ph * 0.995), int(pw * 0.03):int(pw * 0.97)] = cv2.GC_PR_FGD
    gc[(dist < 5) & (gc == cv2.GC_PR_FGD)] = cv2.GC_PR_BGD
    try:
        bg, fg = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
        cv2.grabCut(p, gc, None, bg, fg, 5, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        pass
    m = np.where((gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    n, rot, st, _ = cv2.connectedComponentsWithStats(m)
    if n > 1:
        k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        m = (rot == k).astype(np.uint8) * 255
    cont, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    m = cv2.drawContours(np.zeros_like(m), cont, -1, 255, -1)
    m = cv2.GaussianBlur(cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR), (0, 0), max(1.0, w / 500))
    fr = np.dstack([img, m])
    ys, xs = np.nonzero(m > 40)
    if len(ys) < 50:
        return tirar_pedestal(recortar_figura(img))
    return tirar_pedestal(fr[ys.min():ys.max() + 1, xs.min():xs.max() + 1])


# ------------------------------------------------------------------ 25/11: rosto da foto de identidade no manequim sem rosto
def rosto_da_foto(img):
    """rosto de um retrato (foto de identidade, ex.: @image7): maior mancha de pele na parte de cima/meio, sem o pescoço.
    Sem modelo (o OpenCV daqui não tem detector de rosto). Devolve BGRA com borda esfumada, ou None."""
    h, w = img.shape[:2]
    ycc = cv2.cvtColor(img, cv2.COLOR_BGR2YCrCb)
    pele = cv2.inRange(ycc, (40, 135, 85), (250, 180, 135))
    pele = cv2.morphologyEx(pele, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    pele[int(h * 0.8):] = 0
    n, rot, st, cent = cv2.connectedComponentsWithStats(pele)
    if n < 2:
        return None
    k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA] * (1.2 - np.abs(cent[1:, 0] / w - 0.5))))
    x, y, bw, bh = st[k, :4]
    if bw < w * 0.12:
        return None
    # do topo da pele até ~1,3 larguras para baixo (o pescoço fica de fora)
    alt = int(min(bh, bw * 1.3))
    cx, cy = x + bw / 2, y + alt / 2
    face = img[max(0, y):y + alt, max(0, x):x + bw]
    m = np.zeros(face.shape[:2], np.uint8)
    cv2.ellipse(m, (face.shape[1] // 2, int(face.shape[0] * 0.5)), (int(face.shape[1] * 0.4), int(face.shape[0] * 0.42)), 0, 0, 360, 255, -1)
    m = cv2.GaussianBlur(m, (0, 0), max(2.0, face.shape[1] / 12))          # sem borda dura no queixo nem na testa
    fh_, fw_ = m.shape
    jan = np.outer(np.clip(np.minimum(np.arange(fh_), np.arange(fh_)[::-1]) / (fh_ * 0.12), 0, 1),
                   np.clip(np.minimum(np.arange(fw_), np.arange(fw_)[::-1]) / (fw_ * 0.12), 0, 1))
    m = (m * jan).astype(np.uint8)                                          # chega a zero antes da beira do recorte
    return np.dstack([face, m])


def cabeca_sem_rosto(fr):
    """onde fica a cabeça da figura BGRA e se ela é LISA (manequim sem rosto). Devolve (cx, cy, largura, altura) ou None."""
    a = fr[..., 3] > 40
    h, w = a.shape
    topo = int(np.argmax(a.any(axis=1)))
    larg = []
    for y in range(topo, min(h, topo + int(h * 0.12))):
        xs = np.nonzero(a[y])[0]
        larg.append((y, xs[0], xs[-1]) if len(xs) else (y, 0, -1))
    if not larg:
        return None
    # a cabeça acaba no pescoço: a linha mais estreita entre 5 % e 11 % da altura
    meio = [l for l in larg if topo + h * 0.05 <= l[0] <= topo + h * 0.11 and l[2] > l[1]]
    if not meio:
        return None
    pesc = min(meio, key=lambda l: l[2] - l[1])
    cab = [l for l in larg if l[0] < pesc[0] and l[2] > l[1]]
    if len(cab) < 4:
        return None
    lw = np.median([l[2] - l[1] for l in cab[len(cab) // 3:]])
    cx = np.median([(l[1] + l[2]) / 2 for l in cab[len(cab) // 3:]])
    y0, y1 = cab[0][0], pesc[0]
    ya, yb = int(y0 + (y1 - y0) * 0.3), int(y0 + (y1 - y0) * 0.9)          # só o meio do rosto (sem cabelo nem borda)
    reg = cv2.cvtColor(np.ascontiguousarray(fr[ya:yb, int(max(0, cx - lw * 0.22)):int(cx + lw * 0.22), :3]), cv2.COLOR_BGR2GRAY)
    if reg.size == 0:
        return None
    detalhe = cv2.Laplacian(cv2.GaussianBlur(reg, (3, 3), 0), cv2.CV_32F).var()
    lisa = detalhe < 40 * max(1.0, (reg.shape[1] / 60.0) ** -1)
    return {'cx': float(cx), 'cy': float(y0 + (y1 - y0) * 0.64), 'larg': float(lw), 'alt': float(y1 - y0), 'lisa': bool(lisa), 'detalhe': float(detalhe)}


def vestir_rosto(fr, rosto):
    """cola o rosto (BGRA de rosto_da_foto) na cabeça lisa do manequim. Se a cabeça já tem rosto, não mexe."""
    if rosto is None:
        return fr
    c = cabeca_sem_rosto(fr)
    if not c or not c['lisa']:
        return fr
    fw = max(4, int(c['larg'] * 0.8))
    fh = max(4, int(fw * rosto.shape[0] / rosto.shape[1]))
    r = cv2.resize(rosto, (fw, fh), interpolation=cv2.INTER_AREA)
    x0, y0 = int(c['cx'] - fw / 2), int(c['cy'] - fh / 2)
    out = fr.copy()
    H, W = out.shape[:2]
    a0, b0, a1, b1 = max(0, x0), max(0, y0), min(W, x0 + fw), min(H, y0 + fh)
    if a1 <= a0 or b1 <= b0:
        return fr
    rr = r[b0 - y0:b1 - y0, a0 - x0:a1 - x0]
    al = (rr[..., 3:4].astype(np.float32) / 255) * (out[b0:b1, a0:a1, 3:4].astype(np.float32) / 255)
    out[b0:b1, a0:a1, :3] = (rr[..., :3] * al + out[b0:b1, a0:a1, :3] * (1 - al)).astype(np.uint8)
    return out
