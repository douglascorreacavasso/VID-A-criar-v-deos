# -*- coding: utf-8 -*-
"""Animar 3D: de UMA imagem, um vídeo criativo com os objetos se mexendo em profundidade (Claude, 18/11/2026,
pedido do doug: "criar vídeos a partir de cada uma das imagens, de forma criativa, mantendo o estilo, aplicando
movimentação nos objetos de forma tridimensional, dando profundidade").

Sem modelo: o estilo fica porque todo pixel vem da própria imagem.
1) objetos(): ilustração (poucas cores) -> cores agrupadas + componentes ligados = cada forma é um objeto;
   foto -> superpixels (SLIC) agrupados por profundidade aparente = camadas.
2) profundidade aparente (0 perto, 1 longe), por regras: o fundo encosta na borda e é grande; perto = mais nítido,
   mais saturado, mais baixo na tela, mais no centro, menor (nas ilustrações).
3) o buraco que cada objeto deixa no fundo é preenchido (inpaint), para o objeto poder sair do lugar.
4) roteiros 3D: cada objeto vira uma "carta" que gira em perspectiva (homografia), voa de longe, flutua, com sombra;
   a câmera anda e as camadas se deslocam pela profundidade (paralaxe).
"""
import math

import cv2
import numpy as np

ROTEIROS = ['montagem', 'giro3d', 'flutuar', 'orbita', 'onda', 'explosao']
NOMES = {'montagem': 'os objetos chegam voando do fundo e se montam', 'giro3d': 'cada objeto gira em 3D, um depois do outro',
         'flutuar': 'objetos flutuam e inclinam em profundidade, com sombra', 'orbita': 'a câmera gira em volta e as camadas se separam',
         'onda': 'uma onda passa e levanta os objetos para frente', 'explosao': 'os objetos se afastam em profundidade e voltam'}


def suave(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ leitura
def ler(caminho):
    dados = np.fromfile(caminho, dtype=np.uint8)
    img = cv2.imdecode(dados, cv2.IMREAD_COLOR) if dados.size else None
    if img is None:
        try:
            from PIL import Image
            img = cv2.cvtColor(np.array(Image.open(caminho).convert('RGB')), cv2.COLOR_RGB2BGR)
        except Exception as ex:
            raise ValueError(f'não consegui ler a imagem ({type(ex).__name__})')
    return img


def _caber(img, lado):
    h, w = img.shape[:2]
    e = lado / max(h, w)
    return cv2.resize(img, (max(16, int(w * e)) // 2 * 2, max(16, int(h * e)) // 2 * 2), interpolation=cv2.INTER_AREA if e < 1 else cv2.INTER_CUBIC)


# ------------------------------------------------------------------ objetos e profundidade
def _e_ilustracao(img):
    p = cv2.resize(img, (160, 160), interpolation=cv2.INTER_AREA)
    q = (p // 32).reshape(-1, 3)
    _, cont = np.unique(q, axis=0, return_counts=True)
    cont = np.sort(cont)[::-1]
    return cont[:16].sum() / cont.sum() > 0.80


def _rotulos_ilustracao(img, k=14):
    h, w = img.shape[:2]
    lab = cv2.cvtColor(cv2.bilateralFilter(img, 7, 40, 7), cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    cv2.setRNGSeed(3)
    _, rot, _ = cv2.kmeans(lab, k, None, crit, 2, cv2.KMEANS_PP_CENTERS)
    rot = rot.reshape(h, w)
    rot = cv2.medianBlur(rot.astype(np.uint8), 5)
    objetos = []
    for c in range(k):
        m = (rot == c).astype(np.uint8)
        n, cc, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
        for i in range(1, n):
            if st[i, cv2.CC_STAT_AREA] >= h * w * 0.0025:
                o = (cc == i)
                # traço fino (contorno preto, linha) não é objeto: fica com a forma vizinha, senão voa um "arame" sozinho
                espessura = cv2.distanceTransform(o.astype(np.uint8), cv2.DIST_L2, 3).max()
                if espessura >= max(3.0, min(h, w) * 0.008):
                    objetos.append(o)
    return objetos


def _rotulos_foto(img, n_camadas=6):
    h, w = img.shape[:2]
    try:
        slic = cv2.ximgproc.createSuperpixelSLIC(cv2.cvtColor(img, cv2.COLOR_BGR2LAB), cv2.ximgproc.SLICO, max(12, int(math.sqrt(h * w / 260))))
        slic.iterate(8)
        sp = slic.getLabels()
    except Exception:
        sp = (np.arange(h)[:, None] // 24) * 1000 + (np.arange(w)[None, :] // 24)
    ids = np.unique(sp)
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    nit = np.abs(cv2.Laplacian(g, cv2.CV_32F, ksize=3))
    sat = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)[..., 1].astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    feats = []
    for i in ids:
        m = sp == i
        ys, xs = yy[m], xx[m]
        borda = float((ys.min() == 0) or (xs.min() == 0) or (ys.max() == h - 1) or (xs.max() == w - 1))
        centro = math.hypot(xs.mean() / w - 0.5, ys.mean() / h - 0.5)
        feats.append((float(nit[m].mean()), float(sat[m].mean()), float(ys.mean() / h), centro, borda))
    f = np.array(feats)
    norm = lambda v: (v - v.min()) / (v.max() - v.min() + 1e-6)
    perto = 0.38 * norm(f[:, 0]) + 0.2 * norm(f[:, 1]) + 0.12 * f[:, 2] + 0.22 * (1 - norm(f[:, 3])) - 0.25 * f[:, 4]
    zmap = np.zeros((h, w), np.float32)
    for i, z in zip(ids, 1 - norm(perto)):
        zmap[sp == i] = z
    zmap = cv2.GaussianBlur(zmap, (0, 0), max(2, w / 80))
    cortes = np.quantile(zmap, np.linspace(0, 1, n_camadas + 1)[1:-1])
    nivel = np.digitize(zmap, cortes)
    return [(nivel == k) for k in range(n_camadas)], [float(np.median(zmap[nivel == k])) if (nivel == k).any() else 1.0 for k in range(n_camadas)]


def _sujeito_foto(img):
    """foto: o sujeito (GrabCut a partir do centro, sem modelo) é um objeto só; o resto é fundo."""
    h, w = img.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    ret = (int(w * 0.12), int(h * 0.08), int(w * 0.76), int(h * 0.88))
    try:
        bg, fg = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
        cv2.grabCut(img, mask, ret, bg, fg, 4, cv2.GC_INIT_WITH_RECT)
        m = (mask == 1) | (mask == 3)
    except cv2.error:
        m = np.zeros((h, w), bool)
    frac = m.mean()
    if frac < 0.04 or frac > 0.85:                 # separação ruim: camadas por profundidade aparente, poucas e grandes
        mascaras, zs = _rotulos_foto(img, 3)
        return mascaras, zs
    n, cc, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8))
    if n > 1:
        k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        m = cc == k
    return [m], [0.3]


def objetos(img, lado=512):
    """devolve (fundo_cheio BGR, lista de objetos {rgba, x0, y0, z, cx, cy, area}) e o modo ('ilustracao'/'foto')."""
    img = _caber(img, lado)
    h, w = img.shape[:2]
    modo = 'foto'
    if _e_ilustracao(img):
        modo = 'ilustracao'
        mascaras = _rotulos_ilustracao(img)
        pequenos = sum(1 for m in mascaras if m.mean() < 0.01)
        if not mascaras or (len(mascaras) > 22 and pequenos > 0.6 * len(mascaras)):
            # ilustração cheia de cacos (degradê, brilho, textura): animar o sujeito inteiro, como foto
            modo = 'foto'
    if modo == 'ilustracao':
        zs = []
        for m in mascaras:
            ys, xs = np.where(m)
            area = len(ys) / (h * w)
            borda = (ys.min() == 0) + (xs.min() == 0) + (ys.max() == h - 1) + (xs.max() == w - 1)
            zs.append(min(1.0, 0.25 + 0.9 * math.sqrt(area) + 0.18 * borda - 0.15 * (ys.mean() / h)))
    else:
        modo = 'foto'
        mascaras, zs = _sujeito_foto(img)
    ordem = np.argsort(zs)[::-1]                 # longe -> perto
    # o mais longe e grande vira o fundo; até 26 objetos à frente (os menores juntam no fundo)
    frente = [i for i in ordem if zs[i] < 0.92][::-1]
    if modo == 'ilustracao':
        frente = sorted(frente, key=lambda i: -mascaras[i].sum())[:26]
    else:
        # foto: o sujeito (camada única, z 0,3) vai à frente; nas camadas por profundidade, todas menos a mais longe
        frente = list(range(len(mascaras))) if len(mascaras) == 1 else [i for i in ordem[1:]]
    ocupado = np.zeros((h, w), np.uint8)
    mascaras_frente = []
    objs = []
    for i in sorted(frente, key=lambda i: -zs[i]):
        m = mascaras[i].astype(np.uint8) * 255
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        if modo == 'ilustracao':
            m = cv2.dilate(m, np.ones((5, 5), np.uint8))       # leva junto o traço de contorno (senão fica fantasma no fundo)
        ys, xs = np.where(m > 0)
        if len(ys) < 30:
            continue
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        alfa = cv2.GaussianBlur(m, (0, 0), 0.8)[y0:y1, x0:x1]
        rgba = np.dstack([img[y0:y1, x0:x1], alfa])
        objs.append({'rgba': rgba, 'x0': int(x0), 'y0': int(y0), 'z': float(zs[i]), 'cx': float(xs.mean()), 'cy': float(ys.mean()),
                     'area': len(ys) / (h * w)})
        ocupado |= (m > 0).astype(np.uint8)
        mascaras_frente.append(m > 0)
    # fundo: tira os objetos e preenche (o objeto pode sair do lugar sem deixar buraco preto)
    furo = cv2.dilate(ocupado * 255, np.ones((5, 5), np.uint8))
    pequeno = cv2.resize(img, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    fp = cv2.inpaint(pequeno, cv2.resize(furo, (w // 2, h // 2), interpolation=cv2.INTER_NEAREST), 6, cv2.INPAINT_TELEA)
    fundo = img.copy()
    fb = cv2.resize(fp, (w, h), interpolation=cv2.INTER_CUBIC)
    fundo[furo > 0] = fb[furo > 0]
    if modo == 'ilustracao':
        # 18/11 (buraco branco no 001): cada buraco vira a cor que está EM VOLTA daquele objeto (anel fora dele e fora dos
        # outros objetos), chapada como o estilo; antes usava a cor da borda da imagem inteira
        k_in, k_out = np.ones((7, 7), np.uint8), np.ones((19, 19), np.uint8)
        for m in mascaras_frente:
            m8 = m.astype(np.uint8)
            anel = (cv2.dilate(m8, k_out) > 0) & (cv2.dilate(m8, k_in) == 0) & (ocupado == 0)
            if anel.sum() < 20:
                anel = (cv2.dilate(m8, k_out) > 0) & (cv2.dilate(m8, k_in) == 0)
            if anel.sum() < 5:
                continue
            cor = np.median(img[anel], axis=0).astype(np.uint8)
            alvo_m = cv2.dilate(m8, np.ones((5, 5), np.uint8)) > 0
            fundo[alvo_m] = cor
    return fundo, objs, modo


# ------------------------------------------------------------------ 3D de cada objeto
def _homografia(o, ang_y, ang_x, escala, dx, dy, foco):
    """objeto como carta: gira em volta do próprio centro (ang_y: esquerda-direita, ang_x: cima-baixo) e projeta."""
    hh, ww = o['rgba'].shape[:2]
    cx, cy = ww / 2, hh / 2
    src = np.float32([[0, 0], [ww, 0], [ww, hh], [0, hh]])
    pts = []
    ca, sa, cb, sb = math.cos(ang_y), math.sin(ang_y), math.cos(ang_x), math.sin(ang_x)
    for x, y in src:
        X, Y, Z = (x - cx) * escala, (y - cy) * escala, 0.0
        X, Z = X * ca + Z * sa, -X * sa + Z * ca
        Y, Z = Y * cb - Z * sb, Y * sb + Z * cb
        k = foco / (foco + Z)
        pts.append([o['x0'] + cx + dx + X * k, o['y0'] + cy + dy + Y * k])
    return cv2.getPerspectiveTransform(src, np.float32(pts))


def _caixa(H, ww, hh, w, h, folga):
    c = cv2.perspectiveTransform(np.float32([[[0, 0]], [[ww, 0]], [[ww, hh]], [[0, hh]]]), H).reshape(-1, 2)
    x0, y0 = max(0, int(c[:, 0].min()) - folga), max(0, int(c[:, 1].min()) - folga)
    x1, y1 = min(w, int(c[:, 0].max()) + folga + 1), min(h, int(c[:, 1].max()) + folga + 1)
    return x0, y0, x1, y1


def _por(canvas, o, H, sombra=0.0, sombra_desl=(0, 0)):
    h, w = canvas.shape[:2]
    hh, ww = o['rgba'].shape[:2]
    if sombra > 0.01:
        Hs = np.array([[1, 0, sombra_desl[0]], [0, 1, sombra_desl[1]], [0, 0, 1]], np.float64) @ H
        sig = 4 + 10 * sombra
        x0, y0, x1, y1 = _caixa(Hs, ww, hh, w, h, int(3 * sig))
        if x1 > x0 and y1 > y0:
            T = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]], np.float64)
            a = cv2.warpPerspective(o['rgba'][..., 3], T @ Hs, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR)
            a = cv2.GaussianBlur(a, (0, 0), sig).astype(np.float32)[..., None] / 255 * 0.45 * sombra
            reg = canvas[y0:y1, x0:x1]
            canvas[y0:y1, x0:x1] = (reg.astype(np.float32) * (1 - a)).astype(np.uint8)
    x0, y0, x1, y1 = _caixa(H, ww, hh, w, h, 2)
    if x1 <= x0 or y1 <= y0:
        return
    T = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]], np.float64)
    src = cv2.copyMakeBorder(o['rgba'], 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))   # borda transparente: sem fio
    Hb = T @ H @ np.array([[1, 0, -1], [0, 1, -1], [0, 0, 1]], np.float64)
    wq = cv2.warpPerspective(src, Hb, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    a = wq[..., 3:4].astype(np.float32) / 255
    reg = canvas[y0:y1, x0:x1]
    canvas[y0:y1, x0:x1] = (wq[..., :3].astype(np.float32) * a + reg.astype(np.float32) * (1 - a)).astype(np.uint8)


def quadro(fundo, objs, roteiro, t, semente=0):
    """t de 0 a 1. Câmera: paralaxe pela profundidade; objetos: o movimento do roteiro."""
    h, w = fundo.shape[:2]
    foco = max(h, w) * 1.6
    cam_a = 2 * math.pi * t
    cam_dx, cam_dy = math.sin(cam_a) * w * 0.035, math.cos(cam_a) * h * 0.02
    zoom = 1.0 + 0.05 * math.sin(math.pi * t)
    if roteiro == 'orbita':
        cam_dx, cam_dy, zoom = math.sin(cam_a) * w * 0.07, math.sin(2 * cam_a) * h * 0.03, 1.06 + 0.04 * math.sin(math.pi * t)
    # fundo anda pouco (é o mais longe)
    Mf = cv2.getRotationMatrix2D((w / 2, h / 2), 0, zoom)
    Mf[0, 2] += cam_dx * 0.25
    Mf[1, 2] += cam_dy * 0.25
    can = cv2.warpAffine(fundo, Mf, (w, h), borderMode=cv2.BORDER_REFLECT)
    n = max(1, len(objs))
    rng = np.random.default_rng(semente)
    for i, o in enumerate(objs):
        perto = 1 - o['z']
        ay = ax = 0.0
        esc, dx, dy = 1.0, 0.0, 0.0
        fase = rng.uniform(0, 2 * math.pi)
        if roteiro == 'montagem':
            ini = 0.05 + 0.45 * i / n
            p = suave((t - ini) / 0.3)
            esc = 0.15 + 0.85 * p
            ang = (o['cx'] / w - 0.5) * 2.2 + 0.6
            dx = (1 - p) * math.cos(ang + fase) * w * 0.6
            dy = (1 - p) * math.sin(ang + fase) * h * 0.6
            ay = (1 - p) * 2.4
            ax = (1 - p) * 0.8
        elif roteiro == 'giro3d':
            ini = 0.08 + 0.7 * i / n
            p = suave((t - ini) / 0.22)
            ay = 2 * math.pi * p
            esc = 1 + 0.12 * math.sin(math.pi * p)
        elif roteiro == 'flutuar':
            dy = math.sin(2 * math.pi * t * 2 + fase) * h * 0.025 * (0.4 + perto)
            ay = math.sin(2 * math.pi * t + fase) * 0.35
            ax = math.cos(2 * math.pi * t + fase) * 0.22
            esc = 1 + 0.04 * perto
        elif roteiro == 'onda':
            frente = -0.2 + 1.4 * t
            d = abs(o['cx'] / w - frente)
            p = math.exp(-(d / 0.12) ** 2)
            esc = 1 + 0.22 * p
            ax = -0.5 * p
            dy = -h * 0.04 * p
        elif roteiro == 'explosao':
            p = math.sin(math.pi * suave(t)) ** 2
            vx, vy = o['cx'] - w / 2, o['cy'] - h / 2
            dx, dy = vx * 0.45 * p, vy * 0.45 * p
            esc = 1 + 0.35 * p * perto
            ay = 0.9 * p * (1 if vx > 0 else -1)
        # paralaxe da câmera: quanto mais perto, mais anda
        dx += cam_dx * (0.4 + 1.6 * perto)
        dy += cam_dy * (0.4 + 1.6 * perto)
        H = _homografia(o, ay, ax, esc * zoom, dx + (o['cx'] - w / 2) * (zoom - 1), dy + (o['cy'] - h / 2) * (zoom - 1), foco)
        sombra = min(1.0, 0.3 + abs(esc - 1) * 2 + abs(ay) * 0.2 + abs(dy) / h * 4) if roteiro != 'giro3d' else 0.35
        _por(can, o, H, sombra, (w * 0.012 * (1 + perto), h * 0.018 * (1 + perto)))
    return can


def escolher_roteiro(modo, objs, indice, ja_usados=()):
    """criativo, mas com critério: poucos objetos grandes giram; muitos se montam; fotos ganham câmera e flutuação."""
    maior = max((o['area'] for o in objs), default=0)
    if modo == 'foto':
        opcoes = ['orbita', 'flutuar', 'giro3d']
    elif maior > 0.2 and len(objs) > 6:
        # rosto ou figura feita de peças sobrepostas: mexer pouco cada peça (senão aparece o que não existe atrás)
        opcoes = ['flutuar', 'onda', 'orbita']
    elif len(objs) <= 6:
        opcoes = ['giro3d', 'montagem', 'flutuar', 'explosao']
    else:
        opcoes = ['montagem', 'onda', 'explosao', 'giro3d', 'flutuar']
    for k in range(len(opcoes)):                 # não repetir o roteiro da imagem anterior
        r = opcoes[(indice + k) % len(opcoes)]
        if not ja_usados or r != ja_usados[-1]:
            return r
    return opcoes[0]


def video(caminho_img, saida, roteiro=None, segundos=6.0, fps=24, lado=640, indice=0, ja_usados=(), usar_gpu=True):
    import subprocess
    import os
    img = ler(caminho_img)
    fundo, objs, modo = objetos(img, lado)
    roteiro = roteiro or escolher_roteiro(modo, objs, indice, ja_usados)
    h, w = fundo.shape[:2]
    n = int(segundos * fps)
    cod = ['-c:v', 'h264_nvenc', '-cq', '22'] if usar_gpu else ['-c:v', 'libx264', '-crf', '20', '-preset', 'veryfast']
    os.makedirs(os.path.dirname(os.path.abspath(saida)), exist_ok=True)

    def rodar(cod):
        p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{w}x{h}', '-r', str(fps), '-i', '-',
                              *cod, '-pix_fmt', 'yuv420p', '-movflags', '+faststart', saida], stdin=subprocess.PIPE, stderr=subprocess.PIPE,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            for k in range(n):
                p.stdin.write(quadro(fundo, objs, roteiro, k / (n - 1), indice).tobytes())
            p.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        return p.wait(timeout=300) == 0

    ok = rodar(cod)
    if not ok and usar_gpu:
        ok = rodar(['-c:v', 'libx264', '-crf', '20', '-preset', 'veryfast'])
        usar_gpu = False
    if not ok:
        raise RuntimeError('o ffmpeg falhou')
    return {'roteiro': roteiro, 'modo': modo, 'objetos': len(objs), 'largura': w, 'altura': h, 'segundos': segundos, 'placa': usar_gpu}
